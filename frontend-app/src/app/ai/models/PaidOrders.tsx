"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";
import { paid } from "./paid";
import { workflowText } from "./workflowText";
import { Attachment } from "./ComputeTools";
import { WorkflowStepReceipt } from "./WorkflowStepReceipt";
import { readStepReceipts } from "./workflowStepReceipt";
import { orderId } from "./orderLink";
import { decisionRead, decisionReply, reviewTerms, sameDecisionOrder, advanceObserved, type DecisionState, type ClosedReview } from "./orderDecision";

const button = "rounded-xl border border-[var(--border)] px-4 py-2 text-sm font-semibold hover:border-emerald-500 disabled:opacity-50";
const primary = "rounded-xl bg-emerald-400 px-4 py-2 font-semibold text-slate-950 disabled:opacity-50";
const field = "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3";
type Order = {
  bundle?:{recipe_id:string|null;operation:string|null;node_id:string|null;attempts:number;ai_acp:string;author_acp:string;compute_acp:string;fee_acp:string|null};
  executed_offers?: string[];
  step_receipts?:unknown;
  mode?:string;
  quote_id: string;
  status: "reserved" | "review" | "disputed" | "paid" | "refunded";
  charge_acp: string;
  model: string;
  answer: string | null;
  due_at: string | null;
  created_at: string;
};

function post(path: string, body: object) {
  return apiFetch(path, { method: "POST", body: JSON.stringify(body) });
}

export function Ask({ id, model, price, amount, done }: { id: string; model: string; price: string; amount: string; done: () => void }) {
  const { lang } = useLanguage();
  const t = paid[lang];
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [quoteFailed, setQuoteFailed] = useState(false);
  const [complete, setComplete] = useState(false);
  const [compute,attach]=useState("");
  const [prompt, setPrompt] = useState("");
  const [consentKey, setConsentKey] = useState<string | null>(null);
  // A discarded draft must not resume when its free quote returns.
  const active = useRef(false);
  useLayoutEffect(() => { active.current=true; return () => {active.current=false;}; }, []);
  // Approval belongs to these exact inputs and displayed offer terms.
  const currentKey = JSON.stringify([id, model, price, amount, prompt, compute]);
  const confirmed = consentKey === currentKey;
  useEffect(() => { setConsentKey(null); }, [id, model, price, amount]);

  if (complete) return <a className="underline" href="#orders">{t.open}</a>;
  return <details className="mt-4">
    <summary className="cursor-pointer font-semibold">{t.ask}</summary>
    <form className="mt-3 grid gap-3 text-sm" onSubmit={async event => {
      event.preventDefault();
      if (busy || failed || !confirmed || !prompt.trim()) return;
      const submittedPrompt = prompt.trim();
      setBusy(true);
      setQuoteFailed(false);
      let executionStarted = false;
      try {
        const quote = await post("/ai-models/quotes", { request_id: crypto.randomUUID(), offer_ids: [id] });
        if (!active.current) return;
        const term = Array.isArray(quote.offer_terms) && quote.offer_terms.length === 1 ? quote.offer_terms[0] : null;
        if (quote.status !== "current" || Number(quote.estimate.charge_acp) !== Number(amount) ||
          !term || term.id !== id || term.model !== model || Number(term.price_eur) !== Number(price)) throw Error();
        executionStarted = true;
        await post("/ai-models/quotes/" + quote.id + "/execute", {
          offer_id: id, confirmed_acp: amount, prompt: submittedPrompt, confirm_external_review_48h: true,
          compute_order_id:compute || undefined,
        });
        if (!active.current) return;
        setComplete(true);
        document.getElementById("orders")?.scrollIntoView();
      } catch {
        if (active.current) {
          setConsentKey(null);
          if (executionStarted) setFailed(true);
          else setQuoteFailed(true);
        }
      } finally {
        if (active.current) setBusy(false);
        if (executionStarted) done();
      }
    }}>
      <label>{t.question}<textarea className={field} name="prompt" required maxLength={2000} disabled={busy} value={prompt} onChange={event => { setPrompt(event.target.value); setConsentKey(null); }}/></label>
      <Attachment id={compute} change={value => { attach(value); setConsentKey(null); }} disabled={busy}/>
      <label><input type="checkbox" required disabled={busy} checked={confirmed} onChange={event => setConsentKey(event.target.checked ? currentKey : null)}/> {t.confirm}</label>
      <button className={primary} disabled={busy || failed || !confirmed || !prompt.trim()}>{busy ? aiMarket[lang].loading : t.reserve + " " + amount + " ACP"}</button>
      {quoteFailed && <p role="alert">{t.quoteFailed}</p>}
      {failed && <a role="alert" href="#orders">{aiMarket[lang].error} {t.retry}</a>}
    </form>
  </details>;
}

const reviewCopy = {
  en:{pending:"Decision not confirmed. Check this exact order before proceeding.",stillReview:"The same order is still awaiting review. Only the original decision may be repeated explicitly.",checking:"Checking exact order…",sending:"Submitting decision…",check:"Check order status",repeatAccept:"Repeat the same acceptance",repeatDispute:"Repeat the same dispute",invalid:"Order information is invalid. Refresh before deciding.",recorded:"Current recorded status"},
  ru:{pending:"Решение не подтверждено. Проверьте именно этот заказ.",stillReview:"Этот заказ ещё на приёмке. Можно явно повторить только исходное решение.",checking:"Проверяем точный заказ…",sending:"Отправляем решение…",check:"Проверить статус заказа",repeatAccept:"Повторить ту же приёмку",repeatDispute:"Повторить тот же спор",invalid:"Данные заказа некорректны. Обновите список перед решением.",recorded:"Зафиксированный статус"},
  uk:{pending:"Рішення не підтверджено. Перевірте саме це замовлення.",stillReview:"Це замовлення ще на перевірці. Можна явно повторити лише початкове рішення.",checking:"Перевіряємо точне замовлення…",sending:"Надсилаємо рішення…",check:"Перевірити статус замовлення",repeatAccept:"Повторити те саме прийняття",repeatDispute:"Повторити той самий спір",invalid:"Дані замовлення некоректні. Оновіть список перед рішенням.",recorded:"Зафіксований статус"},
  de:{pending:"Entscheidung nicht bestätigt. Prüfen Sie diesen Auftrag.",stillReview:"Der Auftrag wartet noch auf Prüfung. Nur die ursprüngliche Entscheidung kann ausdrücklich wiederholt werden.",checking:"Auftrag wird geprüft…",sending:"Entscheidung wird gesendet…",check:"Auftragsstatus prüfen",repeatAccept:"Dieselbe Annahme wiederholen",repeatDispute:"Denselben Einspruch wiederholen",invalid:"Ungültige Auftragsdaten. Aktualisieren Sie die Liste vor der Entscheidung.",recorded:"Aktuell gespeicherter Status"},
  "zh-Hant":{pending:"決定尚未確認。請先查詢此訂單。",stillReview:"此訂單仍待驗收。只能明確重複原先的決定。",checking:"正在查詢指定訂單…",sending:"正在送出決定…",check:"查詢訂單狀態",repeatAccept:"重複相同的接受決定",repeatDispute:"重複相同的爭議",invalid:"訂單資料無效。請先重新整理清單。",recorded:"目前記錄的狀態"},
};

export function PaidOrders({ revision }: { revision: number }) {
  const { lang } = useLanguage();
  const t = paid[lang];
  const c = aiMarket[lang];
  const [rows, setRows] = useState<Order[]>([]);
  const [refresh, reload] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState(false);
  const [invalidDecision, setInvalidDecision] = useState(false);
  const [decisions, setDecisions] = useState<Record<string, DecisionState>>({});
  // Synchronous per-order lock: two clicks before React commits cannot send
  // competing decisions. The parent keys this entire inbox by buyer id.
  const decisionRef = useRef<Record<string, DecisionState>>({});
  const active = useRef(false);
  useLayoutEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const copy = reviewCopy[lang];
  function save(state: DecisionState) {
    if (!active.current) return;
    decisionRef.current = {...decisionRef.current, [state.terms.id]:state};
    setDecisions(decisionRef.current);
  }
  useEffect(() => { setOffset(0); }, [revision]);
  useEffect(() => {
    if (!rows.some(row => row.status === "reserved")) return;
    const timer = window.setTimeout(() => reload(n => n + 1), 5000);
    return () => window.clearTimeout(timer);
  }, [rows]);
  useEffect(() => {
    const controller = new AbortController();
    apiFetch(`/ai-models/orders?offset=${offset}&limit=11`, { cache: "no-store", signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted || !Array.isArray(data) || !active.current) return;
        // A later matching list response can advance a confirmed dispute to a
        // terminal state, but no stale list can move it back to review.
        for (const row of data) {
          const id = orderId(row?.quote_id);
          const state = id && decisionRef.current[id];
          if (state) {
            const observed = advanceObserved(row, state);
            if (observed) save({...state, observed});
            else if (state.phase === "review" && decisionRead(row,state.terms) !== "review") {
              // The explicit retry permission belonged to the checked review.
              // A contradictory subsequent list requires a new exact check.
              save({...state, phase:"unknown"});
            }
          }
        }
        setRows(data);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [revision, refresh, offset]);

  function finish(state: DecisionState, observed: ClosedReview) {
    // Drop the original dispute text once the exact order is no longer under review.
    save({...state, reason: undefined, phase:"resolved", observed});
    if (active.current) reload(n => n + 1);
  }

  async function check(state: DecisionState) {
    if (!active.current) return;
    const current = decisionRef.current[state.terms.id];
    if (current !== state || state.phase === "resolved" || state.phase === "checking") return;
    const checking: DecisionState = {...state, phase:"checking"};
    save(checking);
    try {
      const result = await apiFetch("/ai-models/orders/" + state.terms.id, {cache:"no-store"});
      if (!active.current || decisionRef.current[state.terms.id] !== checking) return;
      const status = decisionRead(result, state.terms);
      if (status && status !== "review") finish(checking, status);
      else save({...checking, phase: status === "review" ? "review" : "unknown"});
    } catch {
      if (active.current && decisionRef.current[state.terms.id] === checking) save({...checking, phase:"unknown"});
    }
  }

  async function send(state: DecisionState) {
    if (!active.current) return;
    const current = decisionRef.current[state.terms.id];
    if (current && (current !== state || state.phase !== "review")) return;
    const sending: DecisionState = {...state, phase:"sending"};
    save(sending);
    try {
      const result = await post("/ai-models/orders/" + sending.terms.id + "/decision",
        {action:sending.action, reason:sending.reason});
      if (!active.current || decisionRef.current[state.terms.id] !== sending) return;
      const status = decisionReply(result, sending.terms, sending.action);
      if (status) { finish(sending, status); return; }
    } catch { /* The server may have recorded the decision despite a lost response. */ }
    if (active.current && decisionRef.current[state.terms.id] === sending) await check(sending);
  }

  function decide(row: Order, reason?: string) {
    if (!active.current) return;
    const terms = reviewTerms(row);
    if (!terms || (reason !== undefined && (!reason.trim() || Array.from(reason).length > 500))) {
      setInvalidDecision(true);
      return;
    }
    if (decisionRef.current[terms.id]) return;
    setInvalidDecision(false);
    void send({terms, action: reason === undefined ? "accept" : "dispute", reason, phase:"unknown"});
  }

  return <section id="orders" className="mt-8 scroll-mt-24 rounded-2xl border border-[var(--border)] p-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">{t.orders}</h2>
      <button className={button} onClick={() => { setError(false); setInvalidDecision(false); reload(n => n + 1); }}>{c.refresh}</button>
    </div>
    {error && <p role="alert">{c.error}</p>}
    {invalidDecision && <p role="alert">{copy.invalid}</p>}
    {Object.values(decisions).map(state => {
      if (state.phase === "resolved" && rows.slice(0,10).some(row=>sameDecisionOrder(row,state.terms))) return null;
      const pending = state.phase === "sending" || state.phase === "checking";
      return <div key={state.terms.id} className="mt-4 grid gap-2 rounded-xl border border-[var(--border)] p-3" aria-label={state.terms.id}>
        <p className="break-all text-xs">{state.terms.id}</p>
        <p role={pending ? "status" : "note"}>{state.phase === "resolved" && state.observed ? copy.recorded + ": " + t[state.observed] :
          state.phase === "sending" ? copy.sending : state.phase === "checking" ? copy.checking :
          state.phase === "review" ? copy.stillReview : copy.pending}</p>
        {state.phase !== "resolved" && <div className="flex flex-wrap gap-2">
          <button className={button} disabled={pending} onClick={()=>void check(state)}>{copy.check}</button>
          {state.phase === "review" && <button className={button} onClick={()=>void send(state)}>{state.action==="accept" ? copy.repeatAccept + " · " + state.terms.amount + " ACP" : copy.repeatDispute}</button>}
        </div>}
      </div>;
    })}
    <div aria-live="polite">
      {rows.slice(0,10).map(row => { const stepRows=readStepReceipts(row.step_receipts);
        const decision = decisions[orderId(row.quote_id) || ""];
        if (decision && !sameDecisionOrder(row,decision.terms)) return <p key={row.quote_id} role="alert">{copy.invalid}</p>;
        const status = decision?.observed ?? row.status;
        const valid = reviewTerms(row) !== null;
        const blocked = !!decision || !valid;
        return <div key={row.quote_id} className="mt-5 grid gap-3 border-t border-[var(--border)] pt-4">
        <p className="break-words font-semibold">{stepRows.length ? "Workflow" : row.model} · {row.charge_acp} ACP · {t[status]}</p>
        <p className="break-all text-xs text-[var(--text-muted)]">{new Date(row.created_at).toLocaleString(lang)} · {row.quote_id}</p>
        <WorkflowStepReceipt rows={stepRows} mode={row.mode} lang={lang}/>
        {!stepRows.length && !!row.executed_offers?.length && <p className="text-sm">{workflowText[lang].used} · {row.executed_offers.map(id => id.slice(0,8)).join(" → ")}</p>}
        {row.bundle&&<div className="break-all text-sm">
          <p>AI {row.bundle.ai_acp} + {lang==="ru"?"Автор":"Author"} {row.bundle.author_acp} + Compute {row.bundle.compute_acp} ACP</p>
          {row.bundle.recipe_id&&<p>Workflow · {row.bundle.recipe_id}</p>}
          {row.bundle.operation&&<p>{row.bundle.operation} · {row.bundle.node_id} · {lang==="ru"?"Попыток":"Attempts"} {row.bundle.attempts}</p>}
          {row.bundle.fee_acp&&<p>{lang==="ru"?"Комиссия включена":"Fee included"} · {row.bundle.fee_acp} ACP</p>}
        </div>}
        {row.answer && <p className="whitespace-pre-wrap break-words rounded-xl bg-[var(--card)] p-4">{row.answer}</p>}
        {status === "review" && row.due_at && <>
          {!valid && <p role="alert">{copy.invalid}</p>}
          <p>{t.deadline} {new Date(row.due_at).toLocaleString(lang)}</p>
          <div className="flex flex-wrap items-center gap-4">
            <button disabled={blocked} className={primary} onClick={() => decide(row)}>{t.accept} · {row.charge_acp} ACP</button>
            <details>
              <summary className="cursor-pointer">{t.dispute}</summary>
              <form className="mt-3 grid gap-2" onSubmit={event => {
                event.preventDefault();
                const reason = String(new FormData(event.currentTarget).get("reason")).trim();
                if (reason) decide(row, reason);
              }}>
                <label>{t.reason}<textarea className={field} name="reason" maxLength={500} required disabled={blocked}/></label>
                <button disabled={blocked} className={button}>{t.dispute}</button>
              </form>
            </details>
          </div>
        </>}
      </div>; })}
    </div>
    {offset > 0 && <button className={button} onClick={() => setOffset(offset-10)}>{c.prev}</button>}
    {rows.length > 10 && <button className={button} onClick={() => setOffset(offset+10)}>{c.next}</button>}
  </section>;
}
