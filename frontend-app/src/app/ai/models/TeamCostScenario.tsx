"use client";
import { useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import type { Language } from "@/locales/translations";
import type { OfferSnapshot } from "./offerSnapshots";
import { displayHundredths, maxScenarioRuns, teamCost } from "./teamCost";

const copy = {
  en: { title: "Model team cost scenario · free", lead: "Estimate one request to each selected offer per run. Try repeating the whole team. No model is started.", runs: "Planned runs (1–100)", budget: "Optional budget (ACP)", one: "Per team run", total: "Planned total", calls: "Total requests", remaining: "Budget remaining", shortfall: "Budget shortfall", invalid: "Enter valid runs and budget. All selected snapshots must have valid positive prices.", note: "Adds the selected historical EUR and ACP amounts separately. Excludes recipe, Compute, additional requests and price changes. Not a current quote, capacity check, reservation or proof of model quality." },
  ru: { title: "Расчёт стоимости команды моделей · бесплатно", lead: "Один запрос к каждому выбранному предложению за запуск. Рассчитайте несколько повторов всей команды. Модели не запускаются.", runs: "Планируемые запуски (1–100)", budget: "Бюджет (ACP, необязательно)", one: "За запуск команды", total: "Плановая сумма", calls: "Всего запросов", remaining: "Остаток бюджета", shortfall: "Не хватает бюджета", invalid: "Введите допустимые число запусков и бюджет. Все снимки должны содержать корректные положительные цены.", note: "EUR и ACP суммируются отдельно по выбранным снимкам. Не учитываются шаблоны, Compute, дополнительные запросы и изменение цены. Это не актуальный расчёт заказа, проверка доступности, резерв или оценка качества." },
  uk: { title: "Розрахунок вартості команди моделей · безкоштовно", lead: "Один запит до кожної вибраної пропозиції за запуск. Розрахуйте кілька повторів команди. Моделі не запускаються.", runs: "Плановані запуски (1–100)", budget: "Бюджет (ACP, необов’язково)", one: "За запуск команди", total: "Планова сума", calls: "Усього запитів", remaining: "Залишок бюджету", shortfall: "Бракує бюджету", invalid: "Введіть допустиму кількість запусків і бюджет. Усі знімки повинні містити коректні додатні ціни.", note: "EUR і ACP підсумовуються окремо за вибраними знімками. Не враховуються шаблони, Compute, додаткові запити та зміни ціни. Це не актуальна ціна замовлення, перевірка доступності, резерв або оцінка якості." },
  de: { title: "Kostenplanung für Modellteams · kostenlos", lead: "Eine Anfrage pro ausgewähltem Angebot je Lauf. Planen Sie mehrere Wiederholungen des Teams. Kein Modell wird gestartet.", runs: "Geplante Läufe (1–100)", budget: "Optionales Budget (ACP)", one: "Pro Teamlauf", total: "Geplante Gesamtkosten", calls: "Anfragen insgesamt", remaining: "Restbudget", shortfall: "Fehlendes Budget", invalid: "Gültige Laufzahl und Budget eingeben. Alle ausgewählten Momentaufnahmen müssen gültige positive Preise enthalten.", note: "Historische EUR- und ACP-Beträge werden getrennt addiert. Ohne Rezept-, Compute-, Zusatzanfragen- oder Preisänderungskosten. Keine aktuelle Kalkulation, Kapazitätsprüfung, Reservierung oder Qualitätsbewertung." },
  "zh-Hant": { title: "模型團隊費用試算 · 免費", lead: "每輪向各選取方案發出一次請求，試算團隊多輪費用。不會啟動模型。", runs: "預計輪數（1–100）", budget: "選填預算（ACP）", one: "每輪團隊費用", total: "預計總額", calls: "請求總數", remaining: "剩餘預算", shortfall: "預算不足", invalid: "請輸入有效輪數及預算。所有快照必須包含有效正數價格。", note: "分別加總所選歷史 EUR 及 ACP 金額。不包含範本、運算、額外請求或價格變更。並非即時報價、容量檢查、預留或品質證明。" },
} satisfies Record<Language, Record<string,string>>;

export function TeamCostScenario({ selected }: { selected: readonly OfferSnapshot[] }) {
  const { lang } = useLanguage();
  const t = copy[lang];
  const [runs, setRuns] = useState("1");
  const [budget, setBudget] = useState("");
  const result = teamCost(selected, runs, budget);
  const field = "mt-1 w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2";
  const amount = (eur:number,acp:number) => `€${displayHundredths(eur)} · ${displayHundredths(acp)} ACP`;
  return <section aria-label={t.title} className="mt-4 rounded-xl border border-[var(--border)] p-3" id="team-cost-scenario">
    <h4 className="font-semibold">{t.title}</h4>
    <p className="mt-2 text-sm text-[var(--text-muted)]">{t.lead}</p>
    <div className="my-3 grid gap-2 sm:grid-cols-2 text-sm">
      <label>{t.runs}<input type="text" inputMode="numeric" maxLength={String(maxScenarioRuns).length} className={field} value={runs} onChange={e=>setRuns(e.target.value)}/></label>
      <label>{t.budget}<input type="text" inputMode="decimal" maxLength={16} className={field} value={budget} onChange={e=>setBudget(e.target.value)}/></label>
    </div>
    {result ? <dl aria-live="polite" className="grid gap-2 text-sm break-words">
      <div><dt>{t.one}</dt><dd className="font-semibold tabular-nums">{amount(result.eurPerRun,result.acpPerRun)}</dd></div>
      <div><dt>{t.total}</dt><dd className="font-semibold tabular-nums" data-testid="team-cost-total">{amount(result.eurTotal,result.acpTotal)}</dd></div>
      <div><dt>{t.calls}</dt><dd>{result.calls}</dd></div>
      {result.budgetDifference!==null && <div><dt>{result.budgetDifference>=0 ? t.remaining : t.shortfall}</dt><dd data-testid="team-budget-difference">{displayHundredths(Math.abs(result.budgetDifference))} ACP</dd></div>}
    </dl> : <p role="status" className="text-sm">{t.invalid}</p>}
    <p className="mt-3 text-xs leading-5 text-[var(--text-muted)]">{t.note}</p>
  </section>;
}
