"use client";

import { useRef, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import type { Language } from "@/locales/translations";
import { maxReportBytes, readAcceptanceReport, type Candidate } from "./acceptanceReport";

const copy = {
  en: {title:"Offline benchmark report · free", lead:"Open a JSON report from the ANCAP offline acceptance CLI. The file stays in this browser; no model calls or orders.",
    warning:"Reported synthetic tests and operator-supplied observations are unverified, not live model performance or billing. No ranking. Candidate numbers follow the CLI argument order.",
    file:"Open local report JSON", error:"Unsupported or invalid report (maximum 256 KiB).", clear:"Clear report", candidate:"Candidate", passed:"Passed", failed:"Failed", missing:"Missing", unreadable:"Unreadable", time:"Median response time", cost:"Total recorded cost", subtotal:"Recorded subtotal", coverage:"Coverage", none:"Unknown", case:"Case", result:"Reported result", duration:"Recorded time", expense:"Recorded cost", matched:"Reported match", mismatch:"Hash mismatch", unbound:"No hash binding", ms:"ms"},
  ru: {title:"Офлайн-отчёт тестирования · бесплатно", lead:"Откройте JSON-отчёт локального теста ANCAP. Файл остаётся в браузере, без вызова моделей и создания заказов.",
    warning:"Синтетические тесты и записи оператора в отчёте не подтверждены. Это не реальная производительность или биллинг. Рейтинга нет. Номера кандидатов соответствуют порядку аргументов CLI.",
    file:"Открыть локальный JSON-отчёт", error:"Неподдерживаемый или неверный отчёт (не более 256 КиБ).", clear:"Очистить отчёт", candidate:"Кандидат", passed:"Пройдено", failed:"Не пройдено", missing:"Отсутствует", unreadable:"Не читается", time:"Медиана времени ответа", cost:"Общие записанные затраты", subtotal:"Известная часть затрат", coverage:"Покрытие", none:"Неизвестно", case:"Задача", result:"Результат из отчёта", duration:"Записанное время", expense:"Записанные затраты", matched:"Указано совпадение", mismatch:"Хеш не совпал", unbound:"Нет привязки хеша", ms:"мс"},
  uk: {title:"Офлайн-звіт тестування · безкоштовно", lead:"Відкрийте JSON-звіт локального тесту ANCAP. Файл залишається в браузері, без викликів моделей і замовлень.",
    warning:"Синтетичні тести й записи оператора не підтверджені. Це не реальна продуктивність або білінг. Рейтингу немає. Номери кандидатів відповідають порядку аргументів CLI.",
    file:"Відкрити локальний JSON-звіт", error:"Непідтримуваний або неправильний звіт (до 256 КіБ).", clear:"Очистити звіт", candidate:"Кандидат", passed:"Пройдено", failed:"Не пройдено", missing:"Відсутнє", unreadable:"Не читається", time:"Медіана часу відповіді", cost:"Загальні записані витрати", subtotal:"Відома частина витрат", coverage:"Покриття", none:"Невідомо", case:"Завдання", result:"Результат зі звіту", duration:"Записаний час", expense:"Записані витрати", matched:"Зазначено збіг", mismatch:"Хеш не збігся", unbound:"Немає прив’язки хешу", ms:"мс"},
  de: {title:"Offline-Testbericht · kostenlos", lead:"Öffnen Sie einen JSON-Bericht der lokalen ANCAP-CLI. Die Datei bleibt im Browser; keine Modellaufrufe oder Bestellungen.",
    warning:"Gemeldete synthetische Tests und manuelle Messwerte sind nicht verifiziert, keine Live-Leistung oder Abrechnung. Keine Rangliste. Kandidatennummern entsprechen der CLI-Reihenfolge.",
    file:"Lokalen JSON-Bericht öffnen", error:"Ungültiger oder nicht unterstützter Bericht (max. 256 KiB).", clear:"Bericht leeren", candidate:"Kandidat", passed:"Bestanden", failed:"Nicht bestanden", missing:"Fehlt", unreadable:"Unlesbar", time:"Median der Antwortzeit", cost:"Erfasste Gesamtkosten", subtotal:"Erfasste Teilkosten", coverage:"Abdeckung", none:"Unbekannt", case:"Aufgabe", result:"Gemeldetes Ergebnis", duration:"Erfasste Zeit", expense:"Erfasste Kosten", matched:"Gemeldete Übereinstimmung", mismatch:"Hash abweichend", unbound:"Keine Hash-Bindung", ms:"ms"},
  "zh-Hant": {title:"離線測試報告 · 免費", lead:"開啟 ANCAP 離線驗收 CLI 的 JSON 報告。檔案留在瀏覽器內，不呼叫模型或建立訂單。",
    warning:"報告中的合成測試和操作員紀錄未經驗證，並非即時效能或帳單。不提供排名。候選編號依 CLI 參數順序。",
    file:"開啟本機 JSON 報告", error:"不支援或無效的報告（最多 256 KiB）。", clear:"清除報告", candidate:"候選", passed:"通過", failed:"未通過", missing:"缺少", unreadable:"無法讀取", time:"回應時間中位數", cost:"紀錄總成本", subtotal:"已知成本小計", coverage:"覆蓋率", none:"未知", case:"案例", result:"報告結果", duration:"紀錄時間", expense:"紀錄成本", matched:"報告顯示相符", mismatch:"雜湊不符", unbound:"無雜湊綁定", ms:"毫秒"},
} satisfies Record<Language, Record<string,string>>;
const muted = "text-sm text-[var(--text-muted)]";
const button = "rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold";
export function AcceptanceReport() {
  const {lang} = useLanguage();
  const t = copy[lang];
  const [report, setReport] = useState<Candidate[]|null>(null);
  const [error,setError] = useState(false);
  const readId = useRef(0);
  const input = useRef<HTMLInputElement>(null);
  const clear = () => { ++readId.current; setReport(null); setError(false); if (input.current) input.current.value = ""; };
  async function open(file: File | undefined) {
    const id = ++readId.current;
    setReport(null);
    setError(false);
    if (!file) return;
    try {
      if (file.size > maxReportBytes) throw new Error("size");
      const next = readAcceptanceReport(new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()));
      if (id !== readId.current) return;
      if (!next) throw new Error("report");
      setReport(next);
    } catch { if (id === readId.current) setError(true); }
  }
  const time = (value: number | null) => value === null ? t.none : value.toLocaleString(lang) + " " + t.ms;
  const money = (value: number | null, currency: string | null) => value === null || currency === null
    ? t.none : (value/100).toLocaleString(lang,{minimumFractionDigits:2,maximumFractionDigits:2}) + " " + currency;
  return <details id="offline-acceptance-report" className="mt-6 rounded-2xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer font-semibold">{t.title}</summary>
    <p className={muted + " mt-2"}>{t.lead}</p>
    <p className={muted + " mt-2"}>{t.warning}</p>
    <div className="my-3 flex flex-wrap gap-3">
      <label className="min-w-0 text-sm">{t.file}<input ref={input} aria-label={t.file} type="file" accept=".json,application/json"
        className="block max-w-full" onChange={event => void open(event.target.files?.[0])}/></label>
      <button type="button" className={button} onClick={clear}>{t.clear}</button>
    </div>
    {error && <p role="alert">{t.error}</p>}
    {report && <div className="grid gap-3 lg:grid-cols-2">{report.map(c => <article data-testid="benchmark-candidate" className="min-w-0 rounded-xl border border-[var(--border)] p-3" key={c.index}>
      <h3 className="font-semibold">{t.candidate} {c.index}</h3>
      <dl className="my-2 grid grid-cols-2 gap-2 text-sm">
        {Object.entries(c.counts).map(([k,n]) => <div key={k}><dt className={muted}>{t[k as keyof typeof c.counts]}</dt><dd>{n}/8</dd></div>)}
        {c.observations && <>
          <div><dt className={muted}>{t.time} ({t.coverage} {c.observations.timed}/8)</dt><dd>{time(c.observations.median)}</dd></div>
          <div><dt className={muted}>{t.cost} ({t.coverage} {c.observations.costed}/8)</dt><dd>{money(c.observations.total,c.observations.currency)}</dd></div>
          {c.observations.total === null && c.observations.knownSubtotal !== null && <div><dt className={muted}>{t.subtotal}</dt><dd>{money(c.observations.knownSubtotal,c.observations.currency)}</dd></div>}
        </>}
      </dl>
      <ul className="space-y-2 text-sm">{c.rows.map(r => <li className="border-t border-[var(--border)] pt-2" key={r.caseId}>
        <div className="font-medium">{r.caseId}: {t[r.status]}</div>
        {r.observation && <div className={muted}>{t[r.observation.status]} · {t.duration}: {time(r.observation.duration)} · {t.expense}: {money(r.observation.cost,c.observations?.currency ?? null)}</div>}
      </li>)}</ul>
    </article>)}</div>}
  </details>;
}
