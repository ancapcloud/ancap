"use client";
import type { Language } from "@/locales/translations";
import { updateDraftQualityCase, validDraftQualityCases, type DraftQualityCase } from "./qualityCases";

const copy = {
  en: { title: "Required-text test groups", note: "Each phrase is literal (commas and spaces are preserved). All phrases in a group must occur in the serialized result, ignoring case. These checks do not prove accuracy.", group: "Test group", name: "Group name", phrase: "Required phrase", add: "Add test group", addPhrase: "Add phrase", remove: "Remove test group", removePhrase: "Remove phrase", invalid: "Give every group a name and at least one nonblank phrase, or remove that group before saving or downloading the draft." },
  ru: { title: "Группы текстовых проверок", note: "Каждая фраза проверяется буквально (запятые и пробелы сохраняются). Все фразы группы должны встречаться в JSON результата без учёта регистра. Это не доказывает достоверность.", group: "Группа", name: "Название группы", phrase: "Обязательная фраза", add: "Добавить группу проверок", addPhrase: "Добавить фразу", remove: "Удалить группу", removePhrase: "Удалить фразу", invalid: "Укажите название и хотя бы одну непустую фразу в каждой группе или удалите группу перед сохранением или скачиванием черновика." },
  uk: { title: "Групи текстових перевірок", note: "Кожна фраза перевіряється буквально (коми й пробіли зберігаються). У JSON результату мають бути всі фрази групи без урахування регістру. Це не доводить достовірність.", group: "Група", name: "Назва групи", phrase: "Обов’язкова фраза", add: "Додати групу перевірок", addPhrase: "Додати фразу", remove: "Видалити групу", removePhrase: "Видалити фразу", invalid: "Вкажіть назву й хоча б одну непорожню фразу в кожній групі або видаліть групу перед збереженням чи завантаженням чернетки." },
  de: { title: "Textprüfgruppen", note: "Jede Phrase wird wörtlich geprüft (Kommas und Leerzeichen bleiben erhalten). Alle Phrasen müssen im Ergebnis-JSON ohne Beachtung der Groß-/Kleinschreibung vorkommen. Das belegt keine Richtigkeit.", group: "Prüfgruppe", name: "Gruppenname", phrase: "Erforderliche Phrase", add: "Prüfgruppe hinzufügen", addPhrase: "Phrase hinzufügen", remove: "Prüfgruppe entfernen", removePhrase: "Phrase entfernen", invalid: "Geben Sie jeder Gruppe einen Namen und mindestens eine nichtleere Phrase oder entfernen Sie die Gruppe vor dem Speichern oder Herunterladen." },
  "zh-Hant": { title: "必要文字測試群組", note: "每個片語按原文比對（保留逗號與空格）。結果 JSON 必須包含群組中的所有片語（不區分大小寫）。這並不能證明內容正確。", group: "測試群組", name: "群組名稱", phrase: "必要片語", add: "新增測試群組", addPhrase: "新增片語", remove: "移除群組", removePhrase: "移除片語", invalid: "儲存或下載草稿前，請為每個群組命名並至少填入一個非空白片語，或移除該群組。" },
} satisfies Record<Language, Record<string, string>>;

const control = "rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2 text-sm disabled:opacity-40";
export function QualityCaseEditor({ lang, cases, onChange, disabled }: { lang: Language; cases: DraftQualityCase[]; onChange: (cases: DraftQualityCase[]) => void; disabled: boolean }) {
  const c = copy[lang];
  return <fieldset className="space-y-3 rounded-xl border border-[var(--border)] p-3" id="studio-quality-cases">
    <legend className="px-1 text-sm font-medium">{c.title}</legend>
    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.note}</p>
    {cases.map((group, i) => <fieldset key={i} className="space-y-2 rounded-xl border border-[var(--border)] p-3">
      <legend className="px-1 text-xs">{c.group} {i + 1}</legend>
      <label className="block text-xs">{c.name} {i + 1}
        <input aria-label={`${c.name} ${i + 1}`} className={`${control} mt-1 block w-full`} value={group.name} maxLength={120} disabled={disabled}
          onChange={e => onChange(updateDraftQualityCase(cases, i, {name:e.target.value}))}/>
      </label>
      {group.required_text.map((phrase, j) => <div key={j} className="flex flex-col gap-2 sm:flex-row sm:items-start">
        <label className="w-full min-w-0 flex-1 text-xs">{c.phrase} {i + 1}.{j + 1}
          <textarea aria-label={`${c.phrase} ${i + 1}.${j + 1}`} className={`${control} mt-1 block w-full`} rows={2} value={phrase} maxLength={Math.max(200, phrase.length)} disabled={disabled}
            onChange={e => onChange(updateDraftQualityCase(cases, i, {required_text:group.required_text.map((p,k) => k === j ? e.target.value : p)}))}/>
        </label>
        <button type="button" className={`${control} sm:mt-5`} disabled={disabled} aria-label={`${c.removePhrase} ${i + 1}.${j + 1}`}
          onClick={() => onChange(updateDraftQualityCase(cases, i, {required_text:group.required_text.filter((_,k) => k !== j)}))}>{c.removePhrase}</button>
      </div>)}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={control} disabled={disabled || group.required_text.length >= 10} aria-label={`${c.addPhrase} ${i + 1}`} onClick={() => onChange(updateDraftQualityCase(cases,i,{required_text:[...group.required_text,""]}))}>{c.addPhrase}</button>
        <button type="button" className={control} disabled={disabled} aria-label={`${c.remove} ${i + 1}`} onClick={() => onChange(cases.filter((_,k) => k !== i))}>{c.remove}</button>
      </div>
    </fieldset>)}
    <button type="button" className={control} disabled={disabled || cases.length >= 10} onClick={() => onChange([...cases,{name:"",required_text:[""]}])}>{c.add}</button>
    {!validDraftQualityCases(cases) && <p role="status" className="text-xs text-amber-500">{c.invalid}</p>}
  </fieldset>;
}
