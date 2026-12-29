"use client";
import { useState } from "react";
import type { Language } from "@/locales/translations";
import { previewDraftQuality, QUALITY_PREVIEW_MAX_BYTES, type DraftQualityCase } from "./qualityCases";

const copy = {
  en: { title:"Local criteria preview", note:"Paste a sample result (text or the exact serialized JSON). This checks literal substrings without regard to case against the current draft. It does not execute a model, verify facts, or create a server quality passport. The sample stays in this editor only and is not saved or sent.", sample:"Sample result for local check", clear:"Clear sample", empty:"Paste a nonblank sample to check.", none:"Add required-text tests first.", invalid:"Complete or remove invalid test groups first.", large:"Sample or test phrase exceeds 64 KB; no preview calculated.", passed:"All phrases found", failed:"Missing phrases", found:"Found", missing:"Missing", groups:"Groups matched" },
  ru: { title:"Локальная проверка критериев", note:"Вставьте пример результата (текст или точный JSON). Проверяются буквальные фразы текущего черновика без учёта регистра. Модель не запускается, факты не проверяются, серверный паспорт качества не создаётся. Пример остаётся только в редакторе и не сохраняется и не отправляется.", sample:"Пример результата для локальной проверки", clear:"Очистить пример", empty:"Вставьте непустой пример.", none:"Сначала добавьте текстовые проверки.", invalid:"Заполните или удалите некорректные группы.", large:"Пример или фраза превышает 64 КБ; проверка не выполнена.", passed:"Все фразы найдены", failed:"Есть отсутствующие фразы", found:"Найдено", missing:"Не найдено", groups:"Групп совпало" },
  uk: { title:"Локальна перевірка критеріїв", note:"Вставте приклад результату (текст або точний JSON). Перевіряються буквальні фрази поточної чернетки без урахування регістру. Модель не запускається, факти не перевіряються, серверний паспорт якості не створюється. Приклад залишається лише в редакторі, не зберігається й не надсилається.", sample:"Приклад результату для локальної перевірки", clear:"Очистити приклад", empty:"Вставте непорожній приклад.", none:"Спочатку додайте текстові перевірки.", invalid:"Заповніть або видаліть некоректні групи.", large:"Приклад або фраза перевищує 64 КБ; перевірку не виконано.", passed:"Усі фрази знайдено", failed:"Є відсутні фрази", found:"Знайдено", missing:"Не знайдено", groups:"Груп збіглося" },
  de: { title:"Lokale Kriterienvorschau", note:"Fügen Sie ein Beispielergebnis ein (Text oder exakt serialisiertes JSON). Wörtliche Teilstrings des aktuellen Entwurfs werden ohne Beachtung der Groß-/Kleinschreibung geprüft. Kein Modellaufruf, keine Faktenprüfung und kein serverseitiger Qualitätspass. Das Beispiel bleibt im Editor und wird weder gespeichert noch gesendet.", sample:"Beispielergebnis zur lokalen Prüfung", clear:"Beispiel löschen", empty:"Fügen Sie ein nichtleeres Beispiel ein.", none:"Fügen Sie zuerst Textprüfungen hinzu.", invalid:"Vervollständigen oder entfernen Sie ungültige Gruppen.", large:"Beispiel oder Phrase überschreitet 64 KB; keine Vorschau.", passed:"Alle Phrasen gefunden", failed:"Fehlende Phrasen", found:"Gefunden", missing:"Fehlt", groups:"Passende Gruppen" },
  "zh-Hant": { title:"本機條件預覽", note:"貼上結果範例（文字或精確序列化的 JSON）。對照目前草稿中的片語進行不區分大小寫的原文查找。不執行模型、不驗證事實，也不建立伺服器品質護照。範例僅留在編輯器中，不會儲存或傳送。", sample:"本機檢查的結果範例", clear:"清除範例", empty:"請貼上非空白範例。", none:"請先新增文字檢查。", invalid:"請完成或移除無效群組。", large:"範例或片語超過 64 KB；未計算預覽。", passed:"找到所有片語", failed:"有缺少的片語", found:"已找到", missing:"未找到", groups:"符合的群組" },
} satisfies Record<Language, Record<string,string>>;

export function QualityPreview({lang,cases}: {lang:Language;cases:DraftQualityCase[]}) {
  const c=copy[lang];
  const [sample,setSample]=useState("");
  const [rejected,setRejected]=useState(false);
  const result=rejected ? {status:"too_large" as const} : previewDraftQuality(cases,sample);
  return <section id="studio-quality-preview" className="space-y-3 rounded-xl border border-[var(--border)] p-3">
    <h3 className="text-sm font-medium">{c.title}</h3>
    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.note}</p>
    <label className="block text-xs">{c.sample}
      <textarea className="mt-1 block w-full min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2 text-sm" rows={4} value={sample}
        onChange={e=>{
          const next=e.target.value;
          if(next.length>QUALITY_PREVIEW_MAX_BYTES || new TextEncoder().encode(next).length>QUALITY_PREVIEW_MAX_BYTES){
            setSample(""); setRejected(true);
          }else{setSample(next);setRejected(false);}
        }}/>
    </label>
    <button type="button" className="rounded-xl border border-[var(--border)] px-3 py-2 text-xs" onClick={()=>{setSample("");setRejected(false);}}>{c.clear}</button>
    <div role="status" className="text-sm">
      {result.status==="checked" ? <>
        <p className="font-medium">{c.groups}: {result.groups.filter(g=>g.passed).length}/{result.groups.length}</p>
        <ol className="mt-2 space-y-2">{result.groups.map((g,i)=><li key={i} className="rounded-lg border border-[var(--border)] p-2">
          <p className="break-all font-medium">{g.name} · {g.passed?c.passed:c.failed}</p>
          <ul className="mt-1 space-y-1 text-xs">{g.phrases.map((p,j)=><li className="break-all" key={j}>{p.found?c.found:c.missing}: <span className="whitespace-pre-wrap">{p.text}</span></li>)}</ul>
        </li>)}</ol>
      </> : <p className="text-[var(--text-muted)]">{result.status==="too_large"?c.large:result.status==="invalid_checks"?c.invalid:result.status==="no_checks"?c.none:c.empty}</p>}
    </div>
  </section>;
}
