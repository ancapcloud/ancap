"use client";

import { useLanguage } from "@/components/LanguageProvider";

export type DataScope = "public" | "private" | "local";

const copy = {
  en: {
    title: "Data handling for marketplace orders",
    public: "Public — external processing allowed",
    private: "Private — restricted processing required",
    local: "Local — processing only on my device",
    hint: "Use Public only for non-confidential data. Selected providers and fallback providers may receive your inputs. Changing this setting discards unsubmitted order drafts, not orders already submitted. Catalog and order history still connect to ANCAP. This controls only marketplace order forms on this page, not the site assistant, other pages, API or MCP calls.",
    blocked: "External ordering blocked. Private and Local model execution are not available here yet. You can compare already generated answers locally in your browser without calling a model.",
    unavailable: "External ordering blocked",
  },
  ru: {
    title: "Обработка данных заказов маркетплейса",
    public: "Public — разрешена внешняя обработка",
    private: "Private — требуется ограниченная обработка",
    local: "Local — обработка только на моём устройстве",
    hint: "Используйте Public только для неконфиденциальных данных. Выбранные и резервные поставщики могут получить ваши данные. Смена режима удаляет неотправленные черновики, но не отменяет отправленные заказы. Каталог и история заказов по-прежнему подключаются к ANCAP. Настройка ограничивает только формы заказов на этой странице, а не ассистента сайта, другие страницы, API или MCP.",
    blocked: "Внешние заказы заблокированы. Исполнение моделей в режимах Private и Local здесь пока недоступно. Можно бесплатно сравнить готовые ответы локально в браузере без вызова модели.",
    unavailable: "Внешний заказ заблокирован",
  },
  uk: {
    title: "Обробка даних замовлень маркетплейсу",
    public: "Public — дозволено зовнішню обробку",
    private: "Private — потрібна обмежена обробка",
    local: "Local — обробка лише на моєму пристрої",
    hint: "Використовуйте Public лише для неконфіденційних даних. Вибрані та резервні постачальники можуть отримувати ваші дані. Зміна режиму видаляє ненадіслані чернетки, але не скасовує надіслані замовлення. Каталог та історія замовлень і надалі підключаються до ANCAP. Налаштування обмежує лише форми замовлень на цій сторінці, а не асистента сайту, інші сторінки, API чи MCP.",
    blocked: "Зовнішні замовлення заблоковано. Виконання моделей у режимах Private і Local тут поки недоступне. Можна безкоштовно порівняти готові відповіді локально в браузері без виклику моделі.",
    unavailable: "Зовнішнє замовлення заблоковано",
  },
  de: {
    title: "Datenverarbeitung für Marketplace-Aufträge",
    public: "Public — externe Verarbeitung erlaubt",
    private: "Private — eingeschränkte Verarbeitung erforderlich",
    local: "Local — Verarbeitung nur auf meinem Gerät",
    hint: "Public nur für nicht vertrauliche Daten verwenden. Ausgewählte Anbieter und Ersatzanbieter können Ihre Eingaben erhalten. Ein Wechsel verwirft nicht abgesendete Entwürfe, storniert aber keine bereits erteilten Aufträge. Katalog und Auftragsverlauf verbinden sich weiterhin mit ANCAP. Diese Einstellung gilt nur für Auftragsformulare auf dieser Seite, nicht für den Website-Assistenten, andere Seiten, API- oder MCP-Aufrufe.",
    blocked: "Externe Aufträge sind gesperrt. Die Modellausführung in Private und Local ist hier noch nicht verfügbar. Bereits erzeugte Antworten lassen sich kostenlos lokal im Browser vergleichen, ohne ein Modell aufzurufen.",
    unavailable: "Externer Auftrag gesperrt",
  },
  "zh-Hant": {
    title: "市集訂單的資料處理",
    public: "Public — 允許外部處理",
    private: "Private — 需要受限處理",
    local: "Local — 僅在我的裝置上處理",
    hint: "Public 只適用於非機密資料。所選供應商及備援供應商可能會收到您的輸入。更改模式會捨棄尚未送出的訂單草稿，但不會取消已提交的訂單。目錄與訂單記錄仍會連接至 ANCAP。此設定僅限此頁面的市集訂單表單，不適用於網站助理、其他頁面、API 或 MCP 呼叫。",
    blocked: "外部訂單已封鎖。此處尚不支援 Private 和 Local 模型執行。您可以在瀏覽器中免費比較已產生的答案，而不呼叫模型。",
    unavailable: "外部訂單已封鎖",
  },
} as const;

export function useScopeText() { return copy[useLanguage().lang]; }

export function DataScopeControl({ value, change }: { value: DataScope; change: (value: DataScope) => void }) {
  const t = useScopeText();
  return <section className="mt-6 grid gap-2 rounded-2xl border border-[var(--border)] p-4 text-sm" id="model-data-scope">
    <label className="grid gap-2 font-semibold">{t.title}
      <select className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2" value={value}
        onChange={event => {
          const next = event.target.value;
          if (next === "public" || next === "private" || next === "local") change(next);
        }}>
        <option value="public">{t.public}</option>
        <option value="private">{t.private}</option>
        <option value="local">{t.local}</option>
      </select>
    </label>
    <p>{t.hint}</p>
    {value !== "public" && <p role="status" className="font-semibold">{t.blocked}</p>}
  </section>;
}
