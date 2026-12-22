"use client";

import { useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { compareClaims, maxAnswerLength, type Comparison } from "./claimComparison";

const fieldClass = "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
const buttonClass = "rounded-xl border border-[var(--border)] px-3 py-2 font-semibold disabled:opacity-50";
const splitIds = (text: string) => text.split(",").map(value => value.trim());

export function LocalComparison() {
  const { lang } = useLanguage();
  const ru = lang === "ru";
  const [fields, setFields] = useState("");
  const [sources, setSources] = useState("");
  const [answers, setAnswers] = useState(["", ""]);
  const [result, setResult] = useState<Comparison | null>(null);
  const describeError = (code: string) => {
    const labels: Record<string, [string, string]> = {
      configuration: ["Укажите уникальные поля (1–20) и известные ID источников (1–50).", "Enter unique fields (1–20) and known source IDs (1–50)."],
      "answer-count": ["Нужны 2–5 ответов.", "Enter 2–5 answers."],
      "invalid-json": ["Ответ не является строгим JSON.", "Answer is not strict JSON."],
      "invalid-schema": ["Неверная структура или значение.", "Invalid claim structure or value."],
      "duplicate-key": ["Повтор ключа в объекте JSON.", "Duplicate JSON object key."],
      "unknown-field": ["Неизвестное поле.", "Unexpected field."],
      "duplicate-field": ["Повтор поля.", "Duplicate field."],
      "missing-field": ["Не все обязательные поля указаны.", "Required field missing."],
      "invalid-sources": ["Неизвестные, повторные или недопустимые источники.", "Unknown, duplicate or invalid sources."],
      "too-long": ["Ответ слишком длинный.", "Answer too long."],
    };
    return labels[code]?.[ru ? 0 : 1] ?? code;
  };
  return <details id="local-claim-comparison" className="my-5 min-w-0 rounded-2xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer text-lg font-semibold">{ru ? "Локальная сверка ответов · бесплатно" : "Local answer comparison · free"}</summary>
    <div className="mt-4 grid min-w-0 gap-3 text-sm">
      <p>{ru ? "Вставьте структурированные ответы 2–5 моделей вручную. Этот инструмент сравнивает значения и ID источников в браузере; он не запускает модели, не отправляет введённые данные и не создаёт заказ." : "Paste structured answers from 2–5 models manually. This tool compares values and source IDs in the browser; it does not call models, transmit the entered data or create an order."}</p>
      <p>{ru ? "Совпадение не доказывает истинность. Проверяйте содержание и источники самостоятельно. При ошибке структуры результат не выдаётся." : "Agreement does not establish truth. Verify the values and actual sources yourself. A malformed answer blocks the comparison."}</p>
      <label>{ru ? "Обязательные поля через запятую" : "Required fields (comma-separated)"}
        <input autoComplete="off" maxLength={1300} className={fieldClass} value={fields} placeholder="price_eur, delivery_date" onChange={event => { setFields(event.target.value); setResult(null); }}/>
      </label>
      <label>{ru ? "Известные ID источников через запятую" : "Known source IDs (comma-separated)"}
        <input autoComplete="off" maxLength={3300} className={fieldClass} value={sources} placeholder="A, B" onChange={event => { setSources(event.target.value); setResult(null); }}/>
      </label>
      <p>{ru ? "Поля и ID: латинские буквы, цифры, точка, дефис или подчёркивание. Пример ответа:" : "Fields and IDs: Latin letters, digits, dot, hyphen or underscore. Example answer:"}</p>
      <pre className="whitespace-pre-wrap break-all rounded-xl bg-[var(--bg)] p-2">{'[{"field":"price_eur","value":"12","sources":["B"]},{"field":"delivery_date","value":null,"sources":[]}]'}</pre>
      {answers.map((answer, i) => <label key={i} className="min-w-0">{ru ? "Ответ" : "Answer"} {i + 1} (JSON)
        <textarea autoComplete="off" spellCheck={false} rows={4} maxLength={maxAnswerLength} className={fieldClass + " font-mono"} value={answer} onChange={event => {
          setAnswers(current => current.map((value, j) => i === j ? event.target.value : value)); setResult(null);
        }}/>
      </label>)}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass} disabled={answers.length === 5} onClick={() => { setAnswers(previous => [...previous, ""]); setResult(null); }}>{ru ? "Добавить ответ" : "Add answer"}</button>
        <button type="button" className={buttonClass} disabled={answers.length === 2} onClick={() => { setAnswers(previous => previous.slice(0, -1)); setResult(null); }}>{ru ? "Удалить последний" : "Remove last"}</button>
        <button type="button" className={buttonClass} onClick={() => { setFields(""); setSources(""); setAnswers(["", ""]); setResult(null); }}>{ru ? "Очистить" : "Clear"}</button>
        <button type="button" className="rounded-xl bg-emerald-400 px-3 py-2 font-semibold text-slate-950" onClick={() => setResult(compareClaims(splitIds(fields), splitIds(sources), answers))}>{ru ? "Проверить локально" : "Check locally"}</button>
      </div>
      {result?.ok === false && <p role="alert">{result.answer !== undefined && (ru ? "Ответ " : "Answer ") + result.answer + ": "}{describeError(result.code)}</p>}
      {result?.ok && <div role="status" className="grid gap-3">
        {result.rows.map(row => <section key={row.field} className="min-w-0 rounded-xl border border-[var(--border)] p-3">
          <h3 className="break-all font-semibold">{row.field} · {row.status === "agreement" ? (ru ? "Совпадают (не проверено)" : "Agreement (unverified)") : row.status === "unknown" ? (ru ? "У всех неизвестно" : "All unknown") : (ru ? "Расхождение — требуется проверка" : "Conflict — needs review")}</h3>
          <ul className="mt-1 grid gap-1">{row.answers.map((claim, i) => <li key={i} className="whitespace-pre-wrap break-all">{i + 1}. {claim.value === null ? (ru ? "Неизвестно" : "Unknown") : claim.value} · {ru ? "ID источников" : "Source IDs"}: {claim.sources.join(", ") || "—"}</li>)}</ul>
        </section>)}
      </div>}
    </div>
  </details>;
}
