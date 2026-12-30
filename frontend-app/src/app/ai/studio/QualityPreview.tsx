"use client";
import { useState } from "react";
import { MeasurementComparison } from "./MeasurementComparison";
import { emptyObservation } from "./observedMeasurements";
import { localEvaluationReport } from "./localEvaluationReport";
import { downloadWorkflowJson } from "@/lib/workflowOps";
import type { Language } from "@/locales/translations";
import { previewDraftQuality, compareQualityPreviews, QUALITY_PREVIEW_MAX_BYTES, type DraftQualityCase, type QualityPreview as Preview } from "./qualityCases";

const copy = {
  en: { title:"Local criteria preview", note:"Paste a sample result (text or the exact serialized JSON). This checks literal substrings without regard to case against the current draft. It does not execute a model, verify facts, or create a server quality passport. The sample stays in this editor only and is not saved or sent.", sample:"Sample result for local check", clear:"Clear sample", empty:"Paste a nonblank sample to check.", none:"Add required-text tests first.", invalid:"Complete or remove invalid test groups first.", large:"Sample or test phrase exceeds 64 KB; no preview calculated.", passed:"All phrases found", failed:"Missing phrases", found:"Found", missing:"Missing", groups:"Groups matched" },
  ru: { title:"Локальная проверка критериев", note:"Вставьте пример результата (текст или точный JSON). Проверяются буквальные фразы текущего черновика без учёта регистра. Модель не запускается, факты не проверяются, серверный паспорт качества не создаётся. Пример остаётся только в редакторе и не сохраняется и не отправляется.", sample:"Пример результата для локальной проверки", clear:"Очистить пример", empty:"Вставьте непустой пример.", none:"Сначала добавьте текстовые проверки.", invalid:"Заполните или удалите некорректные группы.", large:"Пример или фраза превышает 64 КБ; проверка не выполнена.", passed:"Все фразы найдены", failed:"Есть отсутствующие фразы", found:"Найдено", missing:"Не найдено", groups:"Групп совпало" },
  uk: { title:"Локальна перевірка критеріїв", note:"Вставте приклад результату (текст або точний JSON). Перевіряються буквальні фрази поточної чернетки без урахування регістру. Модель не запускається, факти не перевіряються, серверний паспорт якості не створюється. Приклад залишається лише в редакторі, не зберігається й не надсилається.", sample:"Приклад результату для локальної перевірки", clear:"Очистити приклад", empty:"Вставте непорожній приклад.", none:"Спочатку додайте текстові перевірки.", invalid:"Заповніть або видаліть некоректні групи.", large:"Приклад або фраза перевищує 64 КБ; перевірку не виконано.", passed:"Усі фрази знайдено", failed:"Є відсутні фрази", found:"Знайдено", missing:"Не знайдено", groups:"Груп збіглося" },
  de: { title:"Lokale Kriterienvorschau", note:"Fügen Sie ein Beispielergebnis ein (Text oder exakt serialisiertes JSON). Wörtliche Teilstrings des aktuellen Entwurfs werden ohne Beachtung der Groß-/Kleinschreibung geprüft. Kein Modellaufruf, keine Faktenprüfung und kein serverseitiger Qualitätspass. Das Beispiel bleibt im Editor und wird weder gespeichert noch gesendet.", sample:"Beispielergebnis zur lokalen Prüfung", clear:"Beispiel löschen", empty:"Fügen Sie ein nichtleeres Beispiel ein.", none:"Fügen Sie zuerst Textprüfungen hinzu.", invalid:"Vervollständigen oder entfernen Sie ungültige Gruppen.", large:"Beispiel oder Phrase überschreitet 64 KB; keine Vorschau.", passed:"Alle Phrasen gefunden", failed:"Fehlende Phrasen", found:"Gefunden", missing:"Fehlt", groups:"Passende Gruppen" },
  "zh-Hant": { title:"本機條件預覽", note:"貼上結果範例（文字或精確序列化的 JSON）。對照目前草稿中的片語進行不區分大小寫的原文查找。不執行模型、不驗證事實，也不建立伺服器品質護照。範例僅留在編輯器中，不會儲存或傳送。", sample:"本機檢查的結果範例", clear:"清除範例", empty:"請貼上非空白範例。", none:"請先新增文字檢查。", invalid:"請完成或移除無效群組。", large:"範例或片語超過 64 KB；未計算預覽。", passed:"找到所有片語", failed:"有缺少的片語", found:"已找到", missing:"未找到", groups:"符合的群組" },
} satisfies Record<Language, Record<string,string>>;

const comparisonCopy = {
  en: {
    open:"Compare with revised result", close:"Close comparison", title:"Before / after criteria comparison",
    note:"The sample above is the original. Paste a revised result below. Both use the same current text checks; matches do not establish factual accuracy, model performance, or cost.",
    revised:"Revised result for local check", clear:"Clear revised sample", unavailable:"Both samples must be nonblank and within the input limits, with valid text checks.",
    before:"Before", after:"After", groups:"Groups", phrases:"Phrases", newlyPassing:"Newly passing", newlyFailing:"Newly failing", stillPassing:"Still passing", stillFailing:"Still failing",
    gained:"Gained", lost:"Lost", stillFound:"Still found", stillMissing:"Still missing",
  },
  ru: {
    open:"Сравнить с изменённым результатом", close:"Закрыть сравнение", title:"Сравнение критериев до и после",
    note:"Пример выше — исходный. Вставьте изменённый результат ниже. Для обоих применяются одинаковые текущие текстовые проверки; совпадения не доказывают достоверность, производительность модели или стоимость.",
    revised:"Изменённый результат для локальной проверки", clear:"Очистить изменённый пример", unavailable:"Для сравнения нужны два непустых примера в пределах лимита и корректные текстовые проверки.",
    before:"До", after:"После", groups:"Группы", phrases:"Фразы", newlyPassing:"Начали проходить", newlyFailing:"Перестали проходить", stillPassing:"По-прежнему проходят", stillFailing:"По-прежнему не проходят",
    gained:"Добавилась", lost:"Пропала", stillFound:"По-прежнему найдена", stillMissing:"По-прежнему отсутствует",
  },
  uk: {
    open:"Порівняти зі зміненим результатом", close:"Закрити порівняння", title:"Порівняння критеріїв до і після",
    note:"Приклад вище — початковий. Вставте змінений результат нижче. Для обох діють однакові поточні текстові перевірки; збіги не підтверджують достовірність, продуктивність моделі чи вартість.",
    revised:"Змінений результат для локальної перевірки", clear:"Очистити змінений приклад", unavailable:"Для порівняння потрібні два непорожні приклади в межах ліміту та коректні текстові перевірки.",
    before:"До", after:"Після", groups:"Групи", phrases:"Фрази", newlyPassing:"Почали проходити", newlyFailing:"Перестали проходити", stillPassing:"Досі проходять", stillFailing:"Досі не проходять",
    gained:"Додалася", lost:"Зникла", stillFound:"Досі знайдена", stillMissing:"Досі відсутня",
  },
  de: {
    open:"Mit überarbeitetem Ergebnis vergleichen", close:"Vergleich schließen", title:"Kriterienvergleich vorher / nachher",
    note:"Das obere Beispiel ist das Original. Fügen Sie unten ein überarbeitetes Ergebnis ein. Beide nutzen dieselben aktuellen Textprüfungen; Treffer belegen weder Faktenrichtigkeit noch Modellleistung oder Kosten.",
    revised:"Überarbeitetes Ergebnis zur lokalen Prüfung", clear:"Überarbeitetes Beispiel löschen", unavailable:"Für den Vergleich sind zwei nichtleere Beispiele innerhalb der Eingabegrenzen und gültige Textprüfungen nötig.",
    before:"Vorher", after:"Nachher", groups:"Gruppen", phrases:"Phrasen", newlyPassing:"Neu bestanden", newlyFailing:"Neu nicht bestanden", stillPassing:"Weiterhin bestanden", stillFailing:"Weiterhin nicht bestanden",
    gained:"Hinzugekommen", lost:"Verloren", stillFound:"Weiterhin gefunden", stillMissing:"Weiterhin fehlend",
  },
  "zh-Hant": {
    open:"與修改後的結果比較", close:"關閉比較", title:"修改前後的條件比較",
    note:"上方是原始範例。請在下方貼上修改後的結果。兩者使用相同的目前文字檢查；符合片語不代表事實正確、模型效能或成本。",
    revised:"修改後的本機檢查結果範例", clear:"清除修改後的範例", unavailable:"比較需要兩個非空白且未超出限制的範例，以及有效的文字檢查。",
    before:"修改前", after:"修改後", groups:"群組", phrases:"片語", newlyPassing:"新通過", newlyFailing:"新未通過", stillPassing:"仍通過", stillFailing:"仍未通過",
    gained:"新增符合", lost:"不再符合", stillFound:"仍找到", stillMissing:"仍缺少",
  },
} satisfies Record<Language, Record<string,string>>;

const reportCopy = {
  en:{download:"Download local evaluation summary",note:"Downloads aggregate group and phrase counts and your normalized time/cost observations with units and differences. No samples, criteria text or IDs. Review the numbers before sharing. Not a verified model benchmark, server receipt or proof of savings."},
  ru:{download:"Скачать локальный отчёт сравнения",note:"В файл войдут суммарные числа групп и фраз, введённые вами время и стоимость с единицами и разницей. Без примеров, текста критериев и идентификаторов. Проверьте числа перед передачей. Это не подтверждённый тест модели, серверная квитанция или доказательство экономии."},
  uk:{download:"Завантажити локальний звіт порівняння",note:"Файл містить підсумкові числа груп і фраз, введені вами час і вартість з одиницями та різницею. Без зразків, тексту критеріїв та ідентифікаторів. Перевірте числа перед передаванням. Це не підтверджений тест моделі, серверна квитанція чи доказ економії."},
  de:{download:"Lokalen Bewertungsbericht herunterladen",note:"Enthält aggregierte Gruppen- und Phrasenzahlen sowie Ihre normalisierten Zeit- und Kostenangaben mit Einheiten und Differenzen. Keine Beispiele, Kriterientexte oder IDs. Zahlen vor der Weitergabe prüfen. Kein verifizierter Modellbenchmark, Serverbeleg oder Einsparnachweis."},
  "zh-Hant":{download:"下載本機評估摘要",note:"下載群組與片語的彙總數量，以及您輸入的正規化時間與成本、單位和差值。不含範例、條件文字或識別碼。分享前請檢查數值。不是經驗證的模型基準、伺服器收據或節省證明。"},
} satisfies Record<Language,Record<string,string>>;

function oversized(sample: string) {
  return sample.length > QUALITY_PREVIEW_MAX_BYTES || new TextEncoder().encode(sample).length > QUALITY_PREVIEW_MAX_BYTES;
}

export function QualityPreview({lang,cases}: {lang:Language;cases:DraftQualityCase[]}) {
  const c=copy[lang];
  const [sample,setSample]=useState("");
  const [rejected,setRejected]=useState(false);
  const labels=comparisonCopy[lang];
  const [comparing,setComparing]=useState(false);
  const [revised,setRevised]=useState("");
  const [revisedRejected,setRevisedRejected]=useState(false);
  const [beforeObservation,setBeforeObservation]=useState(emptyObservation);
  const [afterObservation,setAfterObservation]=useState(emptyObservation);
  const result:Preview=rejected ? {status:"too_large"} : previewDraftQuality(cases,sample);
  const after:Preview=revisedRejected ? {status:"too_large"} : previewDraftQuality(cases,revised);
  const comparison=comparing ? compareQualityPreviews(result,after) : {status:"unavailable" as const};
  const reason=(p:Preview)=>p.status==="too_large"?c.large:p.status==="invalid_checks"?c.invalid:p.status==="no_checks"?c.none:p.status==="empty"?c.empty:"";
  const groupLabels={gained:labels.newlyPassing,lost:labels.newlyFailing,stillFound:labels.stillPassing,stillMissing:labels.stillFailing};
  function clearRevised() { setRevised(""); setRevisedRejected(false); setAfterObservation(emptyObservation()); }
  return <section id="studio-quality-preview" className="space-y-3 rounded-xl border border-[var(--border)] p-3">
    <h3 className="text-sm font-medium">{c.title}</h3>
    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.note}</p>
    <label className="block text-xs">{c.sample}
      <textarea className="mt-1 block w-full min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2 text-sm" rows={4} value={sample}
        onChange={e=>{
          const next=e.target.value;
          setBeforeObservation(emptyObservation());
          if(oversized(next)){
            setSample(""); setRejected(true);
          }else{setSample(next);setRejected(false);}
        }}/>
    </label>
    <button type="button" className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs" onClick={()=>{setSample("");setRejected(false);setBeforeObservation(emptyObservation());}}>{c.clear}</button>
    <div role="status" className="text-sm">
      {result.status==="checked" ? <>
        <p className="font-medium">{c.groups}: {result.groups.filter(g=>g.passed).length}/{result.groups.length}</p>
        <ol className="mt-2 space-y-2">{result.groups.map((g,i)=><li key={i} className="rounded-lg border border-[var(--border)] p-2">
          <p className="break-all font-medium">{g.name} · {g.passed?c.passed:c.failed}</p>
          <ul className="mt-1 space-y-1 text-xs">{g.phrases.map((p,j)=><li className="break-all" key={j}>{p.found?c.found:c.missing}: <span className="whitespace-pre-wrap">{p.text}</span></li>)}</ul>
        </li>)}</ol>
      </> : <p className="text-[var(--text-muted)]">{reason(result)}</p>}
    </div>
    <button type="button" aria-expanded={comparing} aria-controls={comparing?"studio-quality-comparison":undefined}
      className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs"
      onClick={()=>{ if(comparing) {clearRevised();setBeforeObservation(emptyObservation());} setComparing(!comparing); }}>
      {comparing?labels.close:labels.open}
    </button>
    {comparing && <section id="studio-quality-comparison" aria-labelledby="studio-quality-comparison-title" className="space-y-3 rounded-xl border border-[var(--border)] p-3">
      <h4 id="studio-quality-comparison-title" className="text-sm font-medium">{labels.title}</h4>
      <p className="text-xs leading-6 text-[var(--text-muted)]">{labels.note}</p>
      <label className="block text-xs">{labels.revised}
        <textarea className="mt-1 block w-full min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2 text-sm" rows={4} value={revised}
          onChange={e=>{
            const next=e.target.value;
            setAfterObservation(emptyObservation());
            if(oversized(next)){setRevised("");setRevisedRejected(true);}
            else{setRevised(next);setRevisedRejected(false);}
          }}/>
      </label>
      <button type="button" className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs" onClick={clearRevised}>{labels.clear}</button>
      <div role="status" className="space-y-2 text-sm">
        {comparison.status==="checked" ? <>
          <p className="font-medium">{labels.groups}: {labels.before} {comparison.groupCounts.lost+comparison.groupCounts.stillFound}/{comparison.groups.length} · {labels.after} {comparison.groupCounts.gained+comparison.groupCounts.stillFound}/{comparison.groups.length}</p>
          <p className="text-xs">{labels.newlyPassing}: {comparison.groupCounts.gained} · {labels.newlyFailing}: {comparison.groupCounts.lost} · {labels.stillPassing}: {comparison.groupCounts.stillFound} · {labels.stillFailing}: {comparison.groupCounts.stillMissing}</p>
          <p className="text-xs">{labels.phrases}: {labels.gained}: {comparison.phraseCounts.gained} · {labels.lost}: {comparison.phraseCounts.lost} · {labels.stillFound}: {comparison.phraseCounts.stillFound} · {labels.stillMissing}: {comparison.phraseCounts.stillMissing}</p>
          <ol className="space-y-2">{comparison.groups.map((g,i)=><li key={i} className="rounded-lg border border-[var(--border)] p-2">
            <p className="break-all font-medium">{g.name} · {groupLabels[g.transition]}</p>
            <ul className="mt-1 space-y-1 text-xs">{g.phrases.map((phrase,j)=><li key={j} className="break-all">{labels[phrase.transition]}: <span className="whitespace-pre-wrap">{phrase.text}</span></li>)}</ul>
          </li>)}</ol>
        </> : <>
          <p className="text-[var(--text-muted)]">{labels.unavailable}</p>
          {result.status!=="checked" && <p className="text-xs">{labels.before}: {reason(result)}</p>}
          {after.status!=="checked" && <p className="text-xs">{labels.after}: {reason(after)}</p>}
        </>}
      </div>
      {comparison.status==="checked" && <>
        <MeasurementComparison lang={lang} before={beforeObservation} after={afterObservation} onBefore={setBeforeObservation} onAfter={setAfterObservation}/>
        <p className="text-xs leading-6 text-[var(--text-muted)]">{reportCopy[lang].note}</p>
        <button type="button" className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs" onClick={()=>{
          const report=localEvaluationReport(comparison,beforeObservation,afterObservation);
          if(report)downloadWorkflowJson("ancap-studio-local-evaluation-v1.json",report);
        }}>{reportCopy[lang].download}</button>
      </>}
    </section>}
  </section>;
}
