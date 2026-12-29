"use client";

import { aiMarket } from "@/locales/aiMarket";
import { useLanguage } from "@/components/LanguageProvider";
import type { Language } from "@/locales/translations";
import { formatAcp } from "./formatAcp";
import { TeamCostScenario } from "./TeamCostScenario";
import { maxComparedOffers, type OfferSnapshot } from "./offerSnapshots";

export const offerComparisonCopy = {
  en: {
    title: "Compare offers · free", add: "Add to comparison", remove: "Remove from comparison",
    clear: "Clear comparison", lead: "Select up to five offers from any catalogue page. The selection is kept only until this page is reloaded or closed.",
    note: "These are snapshots taken when you selected each offer, not live prices, checkout quotes or quality scores. Re-select an offer after refreshing to update its snapshot. The latency comes from its last connection check.",
    selected: "Selected", latency: "Check latency", checked: "Last connection check", captured: "Snapshot taken",
    one: "Select a second offer to compare.", max: "Five offers selected. Remove one to add another.",
  },
  ru: {
    title: "Сравнение предложений · бесплатно", add: "Добавить к сравнению", remove: "Убрать из сравнения",
    clear: "Очистить сравнение", lead: "Выберите до пяти предложений с любых страниц каталога. Выбор сохраняется только до перезагрузки или закрытия страницы.",
    note: "Это снимки условий на момент выбора, а не актуальные цены, расчёты заказа или оценки качества. После обновления каталога выберите предложение заново, чтобы обновить снимок. Задержка измерена при последней проверке подключения.",
    selected: "Выбрано", latency: "Задержка проверки", checked: "Последняя проверка подключения", captured: "Время снимка",
    one: "Выберите второе предложение для сравнения.", max: "Выбрано пять предложений. Удалите одно, чтобы добавить другое.",
  },
  uk: {
    title: "Порівняння пропозицій · безкоштовно", add: "Додати до порівняння", remove: "Прибрати з порівняння",
    clear: "Очистити порівняння", lead: "Виберіть до п’яти пропозицій з будь-яких сторінок каталогу. Вибір зберігається лише до перезавантаження або закриття сторінки.",
    note: "Це знімки умов на момент вибору, а не актуальні ціни, розрахунки замовлення чи оцінки якості. Після оновлення каталогу виберіть пропозицію знову, щоб оновити знімок. Затримка виміряна під час останньої перевірки підключення.",
    selected: "Вибрано", latency: "Затримка перевірки", checked: "Остання перевірка підключення", captured: "Час знімка",
    one: "Виберіть другу пропозицію для порівняння.", max: "Вибрано п’ять пропозицій. Видаліть одну, щоб додати іншу.",
  },
  de: {
    title: "Angebote vergleichen · kostenlos", add: "Zum Vergleich hinzufügen", remove: "Aus Vergleich entfernen",
    clear: "Vergleich leeren", lead: "Wählen Sie bis zu fünf Angebote von beliebigen Katalogseiten. Die Auswahl bleibt nur bis zum Neuladen oder Schließen der Seite erhalten.",
    note: "Dies sind Momentaufnahmen bei der Auswahl, keine aktuellen Preise, Bestellkalkulationen oder Qualitätsbewertungen. Wählen Sie nach dem Aktualisieren ein Angebot erneut aus. Die Latenz stammt vom letzten Verbindungstest.",
    selected: "Ausgewählt", latency: "Testlatenz", checked: "Letzter Verbindungstest", captured: "Zeitpunkt der Auswahl",
    one: "Wählen Sie ein zweites Angebot zum Vergleich.", max: "Fünf Angebote ausgewählt. Entfernen Sie eines, um ein weiteres hinzuzufügen.",
  },
  "zh-Hant": {
    title: "比較方案 · 免費", add: "加入比較", remove: "移出比較",
    clear: "清除比較", lead: "可從任意目錄頁面選取最多五個方案。選取項目僅保留至重新載入或關閉此頁面。",
    note: "這些是選取時的快照，並非即時價格、訂單報價或品質評分。重新整理目錄後請重新選取以更新快照。延遲數據來自最近一次連線檢查。",
    selected: "已選取", latency: "檢查延遲", checked: "最近一次連線檢查", captured: "快照時間",
    one: "請選取第二個方案進行比較。", max: "已選取五個方案。移除一個即可新增另一個。",
  },
} satisfies Record<Language, Record<string, string>>;

const muted = "text-sm leading-6 text-[var(--text-muted)]";
const button = "rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold disabled:opacity-50";
const date = (value: string, lang: Language) =>
  Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString(lang) : "—";

export function OfferComparison({selected, remove, clear}: {
  selected: readonly OfferSnapshot[]; remove: (id: string) => void; clear: () => void;
}) {
  const {lang} = useLanguage();
  const c = aiMarket[lang];
  const t = offerComparisonCopy[lang];
  return <section id="offer-comparison" aria-labelledby="offer-comparison-title" className="mt-6 scroll-mt-24 rounded-2xl border border-[var(--border)] p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 id="offer-comparison-title" className="font-semibold">{t.title}</h3>
      <span role="status">{t.selected}: {selected.length}/{maxComparedOffers}</span>
      {selected.length > 0 && <button type="button" className={button} onClick={clear}>{t.clear}</button>}
    </div>
    <p className={muted + " mt-2"}>{t.lead}</p>
    {selected.length > 0 && <p className={muted + " mt-2"}>{t.note}</p>}
    {selected.length === 1 && <p className={muted}>{t.one}</p>}
    {selected.length === maxComparedOffers && <p className={muted}>{t.max}</p>}
    <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {selected.map((item, index) => <div data-testid="offer-snapshot" className="min-w-0 rounded-xl border border-[var(--border)] p-3" key={item.id}>
        <h4 className="break-all font-semibold">{index + 1}. {item.model}</h4>
        <dl className="mt-2 grid gap-2 text-sm">
          <div><dt className={muted}>{c.price}</dt><dd className="break-all tabular-nums">€{item.priceEur} · {formatAcp(item.chargeAcp)} ACP</dd></div>
          <div><dt className={muted}>{c.runtimeFilter}</dt><dd>{item.runtime === "local" ? c.runtimeLocal : c.runtimeHosted}</dd></div>
          <div><dt className={muted}>{t.latency}</dt><dd>{Number.isFinite(item.latencyMs) ? item.latencyMs + " " + c.ms : "—"}</dd></div>
          <div><dt className={muted}>{t.checked}</dt><dd>{date(item.lastCheck, lang)}</dd></div>
          <div><dt className={muted}>{t.captured}</dt><dd>{date(item.selectedAt, lang)}</dd></div>
        </dl>
        <button type="button" className={button + " mt-3"} onClick={() => remove(item.id)}>{t.remove}</button>
      </div>)}
    </div>
    {selected.length >= 2 && <TeamCostScenario selected={selected}/>}
  </section>;
}
