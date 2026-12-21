import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";

type Offer = { id: string; model: string; price_eur: string; status?: string; connection_id?: string; paid_available?: boolean };
type Choices = { own: Offer[]; external: Offer[]; failed: boolean };

type Estimate = {
  requests: number;
  price_eur: string;
  charge_acp: string;
  fee_acp: string;
  provider_acp: string;
  racp_equivalent: string;
};

const estimateLabels = {
  en: "Estimate external model fees only · no charge",
  ru: "Рассчитать только стоимость сторонних моделей · без списания",
  uk: "Розрахувати лише вартість сторонніх моделей · без списання",
  de: "Nur externe Modellkosten schätzen · ohne Abbuchung",
  "zh-Hant": "僅估算外部模型費用，不扣款",
};

export function DraftCost({ choices, ids, rows }: { choices: Choices | null; ids: string[]; rows: number }) {
  if (!choices || choices.failed || ids.some(id => id &&
    !choices.own.some(o => o.id === id) && !choices.external.some(o => o.id === id))) return null;
  const external = ids.filter(id => choices.external.some(o => o.id === id));
  if (!external.length) return null;
  const body = JSON.stringify({ offer_ids: external, rows });
  return <EstimatePanel key={body} body={body} />;
}

function EstimatePanel({ body }: { body: string }) {
  const { lang } = useLanguage();
  const c = aiMarket[lang];
  const [quote, setQuote] = useState<Estimate | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function estimate() {
    setBusy(true);
    setQuote(null);
    setError(false);
    try {
      setQuote(await apiFetch("/ai-models/estimate", { method: "POST", body }));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return <div className="mt-4 rounded-xl border border-[var(--border)] p-4 text-sm">
    <button type="button" className="font-semibold underline underline-offset-4" disabled={busy} onClick={estimate}>
      {busy ? c.loading : estimateLabels[lang]}
    </button>
    {error && <p role="alert">{c.error}</p>}
    {quote && <div role="status" className="mt-3 space-y-1 tabular-nums">
      <p>{copy[lang][2]} · {quote.requests} × AI · €{quote.price_eur} · {quote.charge_acp} ACP</p>
      <p>{c.equiv} · {quote.racp_equivalent} rACP</p>
      <p>{c.fee} · {quote.fee_acp} ACP</p>
      <p>{c.share} · {quote.provider_acp} ACP</p>
    </div>}
  </div>;
}

const copy = {
  en: ["Step model", "Use workflow setting", "Draft only", "Your key is used for this step. Provider charges and normal workflow fees apply. The offer price is not added.", "Price per request for comparison only. External offers cannot be published or run in a workflow.", "Unavailable — check the offer or change selection"],
  ru: ["Модель шага", "Как в настройках сценария", "Только черновик", "Шаг использует ваш ключ. Действуют тарифы провайдера и сценария. Цена предложения не прибавляется.", "Цена за запрос для сравнения. С чужой моделью сценарий можно сохранить, но нельзя опубликовать или запустить.", "Недоступно — проверьте предложение или смените модель"],
  uk: ["Модель кроку", "Як у сценарії", "Лише чернетка", "Крок використовує ваш ключ. Діють тарифи постачальника та сценарію без доплати за пропозицію.", "Ціна за запит для порівняння. Сценарій зі сторонньою моделлю не можна опублікувати або запустити.", "Недоступно — перевірте пропозицію або змініть модель"],
  de: ["Modell für Schritt", "Workflow-Einstellung", "Nur Entwurf", "Dieser Schritt verwendet Ihren Schlüssel. Anbieter- und Workflow-Gebühren gelten ohne zusätzlichen Angebotspreis.", "Preis pro Anfrage zum Vergleich. Workflows mit fremden Modellen können weder veröffentlicht noch ausgeführt werden.", "Nicht verfügbar – Angebot überprüfen oder Auswahl ändern"],
  "zh-Hant": ["步驟模型", "使用工作流程設定", "僅供草稿", "此步驟使用您的金鑰。供應商和工作流程照常收費，不另計方案費用。", "每次請求的價格僅供比較。使用外部方案的工作流程無法發布或執行。", "無法使用，請檢查方案或更改選擇"],
};

export function useStepOffers(active: boolean, owner?: string) {
  const [choices, setChoices] = useState<Choices | null>(null);
  useEffect(() => {
    setChoices(null);
    if (!active || !owner) return;
    let cancelled = false;
    async function load() {
      const [mine, catalog] = await Promise.allSettled([
        apiFetch("/ai-providers"), apiFetch("/ai-models?limit=100"),
      ]);
      if (cancelled) return;
      const own: Offer[] = mine.status === "fulfilled" && Array.isArray(mine.value) ? mine.value : [];
      const external: Offer[] = catalog.status === "fulfilled" && Array.isArray(catalog.value) ? catalog.value : [];
      setChoices({
        own: own.filter(item => item.status === "published" || item.status === "verified"),
        external: external.filter(item => !own.some(o => o.id === item.id)),
        failed: mine.status === "rejected" || catalog.status === "rejected",
      });
    }
    void load();
    return () => { cancelled = true; };
  }, [active, owner]);
  return choices;
}

export function StepModel({ choices, connections, index, value, disabled, update }: {
  choices: Choices | null;
  connections: {id:string; name:string}[];
  index: number;
  value: string;
  disabled: boolean;
  update: (id: string) => void;
}) {
  const { lang } = useLanguage();
  const [title, inherit, draft, ownHint, externalHint, missing] = copy[lang];
  const c = aiMarket[lang];
  const own = choices?.own.find(item => item.id === value);
  const external = choices?.external.find(item => item.id === value);
  return <div className="w-full min-w-0">
    <label className="block text-sm">{title} {index + 1}
      <select className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2"
        value={value} disabled={disabled || !choices} onChange={event => update(event.target.value)}>
        <option value="">{inherit}</option>
        {value && !own && !external && <option value={value} disabled>{choices ? missing : c.loading}</option>}
        {!!choices?.own.length && <optgroup label={c.mine}>
          {choices.own.map(item => <option key={item.id} value={item.id}>
            {item.model} · {connections.find(conn => conn.id === item.connection_id)?.name}
          </option>)}
        </optgroup>}
        {!!choices?.external.length && <optgroup label={choices.external.some(o => o.paid_available) ? c.public : draft}>
          {choices.external.map(item => <option key={item.id} value={item.id}>
            {item.model} · €{item.price_eur} · {item.id.slice(0,8)} · {item.paid_available ? "Workflow" : draft}
          </option>)}
        </optgroup>}
      </select>
    </label>
    {choices?.failed && <p className="mt-2 text-sm">{c.error}</p>}
    {value && choices && <p role="status" className="mt-2 text-sm leading-6">
      {own ? ownHint : external?.paid_available ? studioHint[lang] : external ? externalHint : missing}
    </p>}
  </div>;
}

const studioHint = {
  en: "Choose paid models for 2–5 steps. Review the text before sending. Only the displayed instructions and previous answer are sent. No CSV, connectors or schedule. Max 500 characters per instruction.",
  ru: "Выберите платные модели для 2–5 шагов. Перед отправкой проверьте текст. Передаются только показанные инструкции и предыдущий ответ. Без CSV, подключений и расписания. До 500 символов на инструкцию.",
  uk: "Виберіть платні моделі для 2–5 кроків. Перевірте текст. Надсилаються лише показані інструкції та попередня відповідь. Без CSV, підключень і розкладу. До 500 символів.",
  de: "Für 2–5 Schritte bezahlte Modelle wählen. Nur angezeigte Anweisungen und vorige Antwort werden gesendet. Ohne CSV, Verbindungen und Zeitplan. Höchstens 500 Zeichen je Anweisung.",
  "zh-Hant": "請為 2–5 個步驟選擇付費模型。僅傳送顯示的指令和前一步的回答。不含 CSV、連線或排程。每條指令最多 500 字元。",
};
