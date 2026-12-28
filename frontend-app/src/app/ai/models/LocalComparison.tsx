"use client";

import { useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import type { Language } from "@/locales/translations";
import { compareClaims, claimPrompt, claimComparisonReport, comparisonCounts, maxAnswerLength, type Comparison } from "./claimComparison";

import { downloadWorkflowJson } from "@/lib/workflowOps";

const fieldClass = "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
const buttonClass = "rounded-xl border border-[var(--border)] px-3 py-2 font-semibold disabled:opacity-50";
const splitIds = (text: string) => text.split(",").map(value => value.trim());

const copy = {
  en: {
    title: "Local answer comparison · free",
    lead: "Paste structured answers from 2–5 models manually. This tool compares values and source IDs in the browser; it does not call models, transmit the entered data or create an order.",
    note: "Agreement does not establish truth. Verify the values and actual sources yourself. A malformed answer blocks the comparison.",
    fields: "Required fields (comma-separated)",
    sources: "Known source IDs (comma-separated)",
    rules: "Fields and IDs: Latin letters, digits, dot, hyphen or underscore. Example answer:",
    answer: "Answer",
    add: "Add answer",
    remove: "Remove last",
    clear: "Clear",
    check: "Check locally",
    agreement: "Agreement (unverified)",
    unknownAll: "All unknown",
    conflict: "Conflict — needs review",
    unknown: "Unknown",
    sourceIds: "Source IDs",
    prompt: "Shared model prompt (English)",
    promptNote: "Use the same prompt, task and source material for every model. Only the response contract is generated here.",
    download: "Download comparison JSON",
    downloadNote: "The downloaded file contains the displayed values and source IDs. Review it before sharing.",
    errors: {
      configuration: "Enter unique fields (1–20) and known source IDs (1–50).",
      "answer-count": "Enter 2–5 answers.",
      "invalid-json": "Answer is not strict JSON.",
      "invalid-schema": "Invalid claim structure or value.",
      "duplicate-key": "Duplicate JSON object key.",
      "unknown-field": "Unexpected field.",
      "duplicate-field": "Duplicate field.",
      "missing-field": "Required field missing.",
      "invalid-sources": "Unknown, duplicate or invalid sources.",
      "too-long": "Answer too long.",
    },
  },
  ru: {
    title: "Локальная сверка ответов · бесплатно",
    lead: "Вставьте структурированные ответы 2–5 моделей вручную. Этот инструмент сравнивает значения и ID источников в браузере; он не запускает модели, не отправляет введённые данные и не создаёт заказ.",
    note: "Совпадение не доказывает истинность. Проверяйте содержание и источники самостоятельно. При ошибке структуры результат не выдаётся.",
    fields: "Обязательные поля через запятую",
    sources: "Известные ID источников через запятую",
    rules: "Поля и ID: латинские буквы, цифры, точка, дефис или подчёркивание. Пример ответа:",
    answer: "Ответ",
    add: "Добавить ответ",
    remove: "Удалить последний",
    clear: "Очистить",
    check: "Проверить локально",
    agreement: "Совпадают (не проверено)",
    unknownAll: "У всех неизвестно",
    conflict: "Расхождение — требуется проверка",
    unknown: "Неизвестно",
    sourceIds: "ID источников",
    prompt: "Единый запрос для моделей (английский)",
    promptNote: "Используйте для всех моделей одинаковый запрос, задачу и исходные материалы. Здесь формируется только формат ответа.",
    download: "Скачать отчёт сравнения JSON",
    downloadNote: "Файл содержит показанные значения и ID источников. Проверьте его перед отправкой другим.",
    errors: {
      configuration: "Укажите уникальные поля (1–20) и известные ID источников (1–50).",
      "answer-count": "Нужны 2–5 ответов.",
      "invalid-json": "Ответ не является строгим JSON.",
      "invalid-schema": "Неверная структура или значение.",
      "duplicate-key": "Повтор ключа в объекте JSON.",
      "unknown-field": "Неизвестное поле.",
      "duplicate-field": "Повтор поля.",
      "missing-field": "Не все обязательные поля указаны.",
      "invalid-sources": "Неизвестные, повторные или недопустимые источники.",
      "too-long": "Ответ слишком длинный.",
    },
  },
  uk: {
    title: "Локальна звірка відповідей · безкоштовно",
    lead: "Вставте структуровані відповіді 2–5 моделей вручну. Цей інструмент порівнює значення та ID джерел у браузері; він не запускає моделі, не надсилає введені дані і не створює замовлення.",
    note: "Збіг не доводить істинність. Перевіряйте зміст і джерела самостійно. Якщо структура помилкова, результат не показується.",
    fields: "Обов’язкові поля через кому",
    sources: "Відомі ID джерел через кому",
    rules: "Поля та ID: латинські літери, цифри, крапка, дефіс або підкреслення. Приклад відповіді:",
    answer: "Відповідь",
    add: "Додати відповідь",
    remove: "Видалити останню",
    clear: "Очистити",
    check: "Перевірити локально",
    agreement: "Збігаються (не перевірено)",
    unknownAll: "В усіх невідомо",
    conflict: "Розбіжність — потрібна перевірка",
    unknown: "Невідомо",
    sourceIds: "ID джерел",
    prompt: "Єдиний запит для моделей (англійською)",
    promptNote: "Використовуйте однаковий запит, завдання й матеріали для всіх моделей. Тут формується лише формат відповіді.",
    download: "Завантажити звіт порівняння JSON",
    downloadNote: "Файл містить показані значення та ID джерел. Перевірте його перед поширенням.",
    errors: {
      configuration: "Вкажіть унікальні поля (1–20) і відомі ID джерел (1–50).",
      "answer-count": "Потрібно 2–5 відповідей.",
      "invalid-json": "Відповідь не є строгим JSON.",
      "invalid-schema": "Неправильна структура або значення.",
      "duplicate-key": "Повтор ключа в об’єкті JSON.",
      "unknown-field": "Невідоме поле.",
      "duplicate-field": "Повтор поля.",
      "missing-field": "Не всі обов’язкові поля вказані.",
      "invalid-sources": "Невідомі, повторні або недопустимі джерела.",
      "too-long": "Відповідь занадто довга.",
    },
  },
  de: {
    title: "Lokaler Antwortvergleich · kostenlos",
    lead: "Fügen Sie strukturierte Antworten von 2–5 Modellen manuell ein. Dieses Werkzeug vergleicht Werte und Quellen-IDs im Browser; es ruft keine Modelle auf, sendet die Eingaben nicht und erstellt keinen Auftrag.",
    note: "Übereinstimmung beweist keine Wahrheit. Prüfen Sie Inhalt und Quellen selbst. Bei Strukturfehlern gibt es kein Ergebnis.",
    fields: "Pflichtfelder, kommagetrennt",
    sources: "Bekannte Quellen-IDs, kommagetrennt",
    rules: "Felder und IDs: lateinische Buchstaben, Ziffern, Punkt, Bindestrich oder Unterstrich. Beispielantwort:",
    answer: "Antwort",
    add: "Antwort hinzufügen",
    remove: "Letzte entfernen",
    clear: "Leeren",
    check: "Lokal prüfen",
    agreement: "Übereinstimmung (ungeprüft)",
    unknownAll: "Bei allen unbekannt",
    conflict: "Abweichung — Prüfung nötig",
    unknown: "Unbekannt",
    sourceIds: "Quellen-IDs",
    prompt: "Gemeinsamer Modellprompt (Englisch)",
    promptNote: "Nutzen Sie denselben Prompt, dieselbe Aufgabe und dieselben Quellen für jedes Modell. Hier wird nur das Antwortformat erstellt.",
    download: "Vergleich als JSON herunterladen",
    downloadNote: "Die Datei enthält die angezeigten Werte und Quellen-IDs. Prüfen Sie sie vor dem Teilen.",
    errors: {
      configuration: "Eindeutige Felder (1–20) und bekannte Quellen-IDs (1–50) angeben.",
      "answer-count": "2–5 Antworten eingeben.",
      "invalid-json": "Antwort ist kein striktes JSON.",
      "invalid-schema": "Ungültige Struktur oder Wert.",
      "duplicate-key": "Doppelter Schlüssel im JSON-Objekt.",
      "unknown-field": "Unerwartetes Feld.",
      "duplicate-field": "Doppeltes Feld.",
      "missing-field": "Pflichtfeld fehlt.",
      "invalid-sources": "Unbekannte, doppelte oder ungültige Quellen.",
      "too-long": "Antwort zu lang.",
    },
  },
  "zh-Hant": {
    title: "本機回答比對 · 免費",
    lead: "請手動貼上 2 至 5 個模型的結構化回答。此工具只在瀏覽器比對數值與來源 ID；不會呼叫模型、不會傳送輸入，也不會建立訂單。",
    note: "一致不代表正確。請自行核對內容與來源。格式錯誤時不會顯示結果。",
    fields: "必填欄位（以逗號分隔）",
    sources: "已知來源 ID（以逗號分隔）",
    rules: "欄位與 ID：拉丁字母、數字、句點、連字號或底線。回答範例：",
    answer: "回答",
    add: "新增回答",
    remove: "刪除最後一筆",
    clear: "清除",
    check: "本機檢查",
    agreement: "一致（未驗證）",
    unknownAll: "全部未知",
    conflict: "不一致 — 需要檢查",
    unknown: "未知",
    sourceIds: "來源 ID",
    prompt: "共用模型提示（英文）",
    promptNote: "對每個模型使用相同提示、任務與來源材料。這裡只產生回答格式。",
    download: "下載比對 JSON",
    downloadNote: "下載檔案包含畫面中的值與來源 ID。分享前請先檢查。",
    errors: {
      configuration: "請輸入不重複欄位（1–20）與已知來源 ID（1–50）。",
      "answer-count": "需要 2–5 則回答。",
      "invalid-json": "回答不是嚴格 JSON。",
      "invalid-schema": "結構或數值無效。",
      "duplicate-key": "JSON 物件有重複鍵。",
      "unknown-field": "出現未預期欄位。",
      "duplicate-field": "欄位重複。",
      "missing-field": "缺少必填欄位。",
      "invalid-sources": "來源未知、重複或無效。",
      "too-long": "回答過長。",
    },
  },
} as const satisfies Record<Language, unknown>;

export function LocalComparison() {
  const { lang } = useLanguage();
  const t = copy[lang];
  const [fields, setFields] = useState("");
  const [sources, setSources] = useState("");
  const [answers, setAnswers] = useState(["", ""]);
  const [result, setResult] = useState<Comparison | null>(null);
  const prompt = claimPrompt(splitIds(fields), splitIds(sources));
  const counts = result?.ok ? comparisonCounts(result.rows) : null;
  const describeError = (code: string) => t.errors[code as keyof typeof t.errors] ?? code;
  return <details id="local-claim-comparison" className="my-5 min-w-0 rounded-2xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer text-lg font-semibold">{t.title}</summary>
    <div className="mt-4 grid min-w-0 gap-3 text-sm">
      <p>{t.lead}</p>
      <p>{t.note}</p>
      <label>{t.fields}
        <input autoComplete="off" maxLength={1300} className={fieldClass} value={fields} placeholder="price_eur, delivery_date" onChange={event => { setFields(event.target.value); setResult(null); }}/>
      </label>
      <label>{t.sources}
        <input autoComplete="off" maxLength={3300} className={fieldClass} value={sources} placeholder="A, B" onChange={event => { setSources(event.target.value); setResult(null); }}/>
      </label>
      {prompt && <label className="min-w-0">{t.prompt}
        <textarea readOnly rows={7} className={fieldClass + " font-mono"} value={prompt}/>
        <span className="block text-[var(--text-muted)]">{t.promptNote}</span>
      </label>}
      <p>{t.rules}</p>
      <pre className="whitespace-pre-wrap break-all rounded-xl bg-[var(--bg)] p-2">{'[{"field":"price_eur","value":"12","sources":["B"]},{"field":"delivery_date","value":null,"sources":[]}]'}</pre>
      {answers.map((answer, i) => <label key={i} className="min-w-0">{t.answer} {i + 1} (JSON)
        <textarea autoComplete="off" spellCheck={false} rows={4} maxLength={maxAnswerLength} className={fieldClass + " font-mono"} value={answer} onChange={event => {
          setAnswers(current => current.map((value, j) => i === j ? event.target.value : value)); setResult(null);
        }}/>
      </label>)}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass} disabled={answers.length === 5} onClick={() => { setAnswers(previous => [...previous, ""]); setResult(null); }}>{t.add}</button>
        <button type="button" className={buttonClass} disabled={answers.length === 2} onClick={() => { setAnswers(previous => previous.slice(0, -1)); setResult(null); }}>{t.remove}</button>
        <button type="button" className={buttonClass} onClick={() => { setFields(""); setSources(""); setAnswers(["", ""]); setResult(null); }}>{t.clear}</button>
        <button type="button" className="rounded-xl bg-emerald-400 px-3 py-2 font-semibold text-slate-950" onClick={() => setResult(compareClaims(splitIds(fields), splitIds(sources), answers))}>{t.check}</button>
      </div>
      {result?.ok === false && <p role="alert">{result.answer !== undefined && t.answer + " " + result.answer + ": "}{describeError(result.code)}</p>}
      {result?.ok && counts && <div role="status" className="grid gap-3">
        <p>{t.agreement}: {counts.agreement} · {t.unknownAll}: {counts.unknown} · {t.conflict}: {counts.conflict}</p>
        <p>{t.downloadNote}</p>
        <button type="button" className={buttonClass} onClick={()=>{
          const report=claimComparisonReport(splitIds(fields),splitIds(sources),answers);
          if(report)downloadWorkflowJson("ancap-local-comparison-v1.json",report);
        }}>{t.download}</button>
        {result.rows.map(row => <section key={row.field} className="min-w-0 rounded-xl border border-[var(--border)] p-3">
          <h3 className="break-all font-semibold">{row.field} · {row.status === "agreement" ? t.agreement : row.status === "unknown" ? t.unknownAll : t.conflict}</h3>
          <ul className="mt-1 grid gap-1">{row.answers.map((claim, i) => <li key={i} className="whitespace-pre-wrap break-all">{i + 1}. {claim.value === null ? t.unknown : claim.value} · {t.sourceIds}: {claim.sources.join(", ") || "—"}</li>)}</ul>
        </section>)}
      </div>}
    </div>
  </details>;
}
