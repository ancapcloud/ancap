"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";

export const NODE_TERMS_VERSION = "2026-12-24";

const CLAUSES = [
  "unified_system",
  "spare_capacity",
  "acp_completed_work",
  "checked_model_classes",
  "pause_and_ceiling",
  "reassembly_opted_in",
] as const;

type Clause = (typeof CLAUSES)[number];

const copy = {
  en: {
    title: "Node terms and recorded consent",
    lead: "A node joins only after you accept the User Agreement and node reward terms. Silence, installing the agent alone, and a computer merely being online are not consent.",
    terms: "Read the User Agreement and node reward terms",
    accept: "Record consent",
    withdraw: "Withdraw consent",
    recorded: "Consent recorded. You can register a node.",
    needed: "Record consent before registering a node.",
    clauses: {
      unified_system: "The node joins the unified ANCAP system.",
      spare_capacity: "ANCAP may use spare capacity of this node within my ceiling.",
      acp_completed_work: "ACP is paid only for completed useful work. Income is not guaranteed.",
      checked_model_classes: "Internet models need source, license, safety checks, and my consent for that model class.",
      pause_and_ceiling: "I can pause the node and set a ceiling.",
      reassembly_opted_in: "Reassembly uses only nodes whose owners still consented.",
    },
    modelDownload: "Optional: I allow ANCAP to download checked models to my nodes. Without this permission, no models are downloaded.",
    updateDownload: "Update model download permission",
    forbidden: "These terms do not authorize infection, hidden agents, or taking power without this consent.",
  },
  ru: {
    title: "Условия узла и записанное согласие",
    lead: "Узел вступает только после того, как вы примете пользовательское соглашение и условия вознаграждения узла. Молчание, одна установка агента и простое присутствие компьютера в сети согласием не считаются.",
    terms: "Прочитать пользовательское соглашение и условия вознаграждения узла",
    accept: "Записать согласие",
    withdraw: "Отозвать согласие",
    recorded: "Согласие записано. Можно зарегистрировать узел.",
    needed: "Перед регистрацией узла запишите согласие.",
    clauses: {
      unified_system: "Узел входит в единую систему ANCAP.",
      spare_capacity: "ANCAP может брать запасную мощность этого узла внутри моего потолка.",
      acp_completed_work: "ACP платится только за завершённую полезную работу. Доход не гарантирован.",
      checked_model_classes: "Модели из интернета требуют проверки источника, лицензии, безопасности и моего согласия на этот класс модели.",
      pause_and_ceiling: "Я могу поставить паузу и потолок.",
      reassembly_opted_in: "Сборка заново использует только узлы, чьи владельцы всё ещё согласились.",
    },
    modelDownload: "Необязательно: я разрешаю ANCAP скачивать проверенные модели на мои узлы. Без этого разрешения модели не скачиваются.",
    updateDownload: "Обновить разрешение на скачивание моделей",
    forbidden: "Эти условия не разрешают заражение, скрытых агентов и захват мощности без этого согласия.",
  },
  uk: {
    title: "Умови вузла та записана згода",
    lead: "Вузол вступає лише після того, як ви приймете угоду користувача та умови винагороди вузла. Мовчання, саме встановлення агента й проста присутність комп’ютера в мережі згодою не вважаються.",
    terms: "Прочитати угоду користувача та умови винагороди вузла",
    accept: "Записати згоду",
    withdraw: "Відкликати згоду",
    recorded: "Згоду записано. Можна зареєструвати вузол.",
    needed: "Перед реєстрацією вузла запишіть згоду.",
    clauses: {
      unified_system: "Вузол входить до єдиної системи ANCAP.",
      spare_capacity: "ANCAP може брати запасну потужність цього вузла в межах моєї стелі.",
      acp_completed_work: "ACP сплачується лише за завершену корисну роботу. Дохід не гарантовано.",
      checked_model_classes: "Моделі з інтернету потребують перевірки джерела, ліцензії, безпеки та моєї згоди на цей клас моделі.",
      pause_and_ceiling: "Я можу поставити паузу та стелю.",
      reassembly_opted_in: "Повторне збирання використовує лише вузли, власники яких досі погодилися.",
    },
    modelDownload: "Необов’язково: я дозволяю ANCAP завантажувати перевірені моделі на мої вузли. Без цього дозволу моделі не завантажуються.",
    updateDownload: "Оновити дозвіл на завантаження моделей",
    forbidden: "Ці умови не дозволяють зараження, прихованих агентів і захоплення потужності без цієї згоди.",
  },
  de: {
    title: "Knotenbedingungen und aufgezeichnete Zustimmung",
    lead: "Ein Knoten tritt erst bei, nachdem Sie die Nutzungsvereinbarung und die Vergütungsbedingungen für Knoten angenommen haben. Schweigen, die alleinige Installation des Agenten und ein Computer, der nur online ist, gelten nicht als Zustimmung.",
    terms: "Nutzungsvereinbarung und Vergütungsbedingungen für Knoten lesen",
    accept: "Zustimmung aufzeichnen",
    withdraw: "Zustimmung widerrufen",
    recorded: "Zustimmung aufgezeichnet. Sie können einen Knoten registrieren.",
    needed: "Zeichnen Sie die Zustimmung auf, bevor Sie einen Knoten registrieren.",
    clauses: {
      unified_system: "Der Knoten tritt dem einheitlichen ANCAP-System bei.",
      spare_capacity: "ANCAP darf freie Kapazität dieses Knotens innerhalb meiner Obergrenze nutzen.",
      acp_completed_work: "ACP wird nur für abgeschlossene nützliche Arbeit gezahlt. Einkommen ist nicht garantiert.",
      checked_model_classes: "Internetmodelle brauchen Quellen-, Lizenz- und Sicherheitsprüfung sowie meine Zustimmung zu dieser Modellklasse.",
      pause_and_ceiling: "Ich kann den Knoten pausieren und eine Obergrenze setzen.",
      reassembly_opted_in: "Der Neuaufbau nutzt nur Knoten, deren Eigentümer weiterhin zugestimmt haben.",
    },
    modelDownload: "Optional: Ich erlaube ANCAP, geprüfte Modelle auf meine Knoten herunterzuladen. Ohne diese Erlaubnis werden keine Modelle heruntergeladen.",
    updateDownload: "Erlaubnis zum Herunterladen von Modellen aktualisieren",
    forbidden: "Diese Bedingungen erlauben keine Infektion, keine versteckten Agenten und keine Übernahme von Leistung ohne diese Zustimmung.",
  },
  "zh-Hant": {
    title: "節點條款與已記錄同意",
    lead: "節點只有在您接受使用者協議與節點報酬條款後才能加入。沉默、僅安裝代理程式，以及電腦只是在線上，都不構成同意。",
    terms: "閱讀使用者協議與節點報酬條款",
    accept: "記錄同意",
    withdraw: "撤回同意",
    recorded: "同意已記錄。可以註冊節點。",
    needed: "註冊節點前請先記錄同意。",
    clauses: {
      unified_system: "節點加入統一的 ANCAP 系統。",
      spare_capacity: "ANCAP 可在我的上限內使用此節點的備用容量。",
      acp_completed_work: "ACP 僅支付已完成的有用工作。收入沒有保證。",
      checked_model_classes: "來自網路的模型需要來源、授權與安全檢查，以及我對該模型類別的同意。",
      pause_and_ceiling: "我可以暫停節點並設定上限。",
      reassembly_opted_in: "重新組裝只使用擁有者仍同意的節點。",
    },
    modelDownload: "選填：我允許 ANCAP 將已檢查的模型下載到我的節點。沒有此許可，不會下載任何模型。",
    updateDownload: "更新模型下載許可",
    forbidden: "這些條款不授權感染、隱藏代理程式，或在未經此同意下取用算力。",
  },
} as const;

type ConsentState = { accepted?: boolean; model_download?: boolean };

export function NodeConsent({
  onAccepted,
}: {
  onAccepted?: (accepted: boolean) => void;
}) {
  const { lang } = useLanguage();
  const { isAuthenticated } = useAuth();
  const t = copy[lang];
  const [checked, setChecked] = useState<Record<Clause, boolean>>({
    unified_system: false,
    spare_capacity: false,
    acp_completed_work: false,
    checked_model_classes: false,
    pause_and_ceiling: false,
    reassembly_opted_in: false,
  });
  const [accepted, setAccepted] = useState(false);
  const [modelDownload, setModelDownload] = useState(false);
  const [savedModelDownload, setSavedModelDownload] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const onAcceptedRef = useRef(onAccepted);
  onAcceptedRef.current = onAccepted;
  const allChecked = CLAUSES.every((clause) => checked[clause]);

  useEffect(() => {
    if (!isAuthenticated) {
      setAccepted(false);
      onAcceptedRef.current?.(false);
      return;
    }
    const controller = new AbortController();
    apiFetch("/compute/node-consent", { cache: "no-store", signal: controller.signal })
      .then((payload: ConsentState) => {
        if (controller.signal.aborted) return;
        const next = payload?.accepted === true;
        setAccepted(next);
        const download = next && payload?.model_download === true;
        setModelDownload(download);
        setSavedModelDownload(download);
        if (next) {
          setChecked({
            unified_system: true,
            spare_capacity: true,
            acp_completed_work: true,
            checked_model_classes: true,
            pause_and_ceiling: true,
            reassembly_opted_in: true,
          });
        }
        onAcceptedRef.current?.(next);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setAccepted(false);
          onAcceptedRef.current?.(false);
        }
      });
    return () => controller.abort();
  }, [isAuthenticated]);

  async function record() {
    if (!allChecked || busy) return;
    setBusy(true);
    setError(false);
    try {
      const payload = await apiFetch("/compute/node-consent", {
        method: "POST",
        body: JSON.stringify({
          terms_version: NODE_TERMS_VERSION,
          unified_system: true,
          spare_capacity: true,
          acp_completed_work: true,
          checked_model_classes: true,
          pause_and_ceiling: true,
          reassembly_opted_in: true,
          model_download: modelDownload,
        }),
      });
      const next = payload?.accepted === true;
      setAccepted(next);
      const download = next && payload?.model_download === true;
      setModelDownload(download);
      setSavedModelDownload(download);
      onAccepted?.(next);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  async function withdraw() {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      await apiFetch("/compute/node-consent/withdraw", { method: "POST", body: "{}" });
      setAccepted(false);
      setModelDownload(false);
      setSavedModelDownload(false);
      setChecked({
        unified_system: false,
        spare_capacity: false,
        acp_completed_work: false,
        checked_model_classes: false,
        pause_and_ceiling: false,
        reassembly_opted_in: false,
      });
      onAccepted?.(false);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="my-4 grid gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4 text-sm">
      <h3 className="text-base font-semibold">{t.title}</h3>
      <p className="leading-6 text-[var(--text-muted)]">{t.lead}</p>
      <p>
        <Link className="font-semibold underline" href="/legal/terms">
          {t.terms}
        </Link>
      </p>
      <p className="text-[var(--text-muted)]">{t.forbidden}</p>
      {CLAUSES.map((clause) => (
        <label key={clause} className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1"
            checked={checked[clause]}
            onChange={(event) =>
              setChecked((current) => ({ ...current, [clause]: event.target.checked }))
            }
          />
          <span>{t.clauses[clause]}</span>
        </label>
      ))}
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          name="model_download"
          className="mt-1"
          checked={modelDownload}
          disabled={busy}
          onChange={(event) => setModelDownload(event.target.checked)}
        />
        <span>{t.modelDownload}</span>
      </label>
      <a className="block text-sm underline" href="/network">
        {lang==="ru"?"Сеть и модели · объём загрузки и место на диске зависят от версии весов":"Network and models · download and disk sizes vary by weight version"}
      </a>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50"
          disabled={
            !isAuthenticated ||
            !allChecked ||
            busy ||
            (accepted && modelDownload === savedModelDownload)
          }
          onClick={() => void record()}
        >
          {accepted ? t.updateDownload : t.accept}
        </button>
        {accepted ? (
          <button
            type="button"
            className="rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50"
            disabled={busy}
            onClick={() => void withdraw()}
          >
            {t.withdraw}
          </button>
        ) : null}
      </div>
      <p role="status">{accepted ? t.recorded : t.needed}</p>
      {error ? <p role="alert">{t.needed}</p> : null}
    </section>
  );
}
