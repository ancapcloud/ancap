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

export function PaidOrders({ revision }: { revision: number }) {
  const { lang } = useLanguage();
  const t = paid[lang];
  const c = aiMarket[lang];
  const [rows, setRows] = useState<Order[]>([]);
  const [refresh, reload] = useState(0);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => { setOffset(0); }, [revision]);
  useEffect(() => {
    if (!rows.some(row => row.status === "reserved")) return;
    const timer = window.setTimeout(() => reload(n => n + 1), 5000);
    return () => window.clearTimeout(timer);
  }, [rows]);
  useEffect(() => {
    const controller = new AbortController();
    apiFetch(`/ai-models/orders?offset=${offset}&limit=11`, { cache: "no-store", signal: controller.signal })
      .then(data => { if (!controller.signal.aborted && Array.isArray(data)) setRows(data); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [revision, refresh, offset]);

  async function decide(id: string, reason?: string) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      await post("/ai-models/orders/" + id + "/decision", { action: reason ? "dispute" : "accept", reason });
    } catch { setError(true); }
    finally { setBusy(false); reload(n => n + 1); }
  }

  return <section id="orders" className="mt-8 scroll-mt-24 rounded-2xl border border-[var(--border)] p-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">{t.orders}</h2>
      <button className={button} onClick={() => { setError(false); reload(n => n + 1); }}>{c.refresh}</button>
    </div>
    {error && <p role="alert">{c.error}</p>}
    <div aria-live="polite">
      {rows.slice(0,10).map(row => { const stepRows=readStepReceipts(row.step_receipts); return <div key={row.quote_id} className="mt-5 grid gap-3 border-t border-[var(--border)] pt-4">
        <p className="break-words font-semibold">{stepRows.length ? "Workflow" : row.model} · {row.charge_acp} ACP · {t[row.status]}</p>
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
        {row.status === "review" && row.due_at && <>
          <p>{t.deadline} {new Date(row.due_at).toLocaleString(lang)}</p>
          <div className="flex flex-wrap items-center gap-4">
            <button disabled={busy} className={primary} onClick={() => void decide(row.quote_id)}>{t.accept} · {row.charge_acp} ACP</button>
            <details>
              <summary className="cursor-pointer">{t.dispute}</summary>
              <form className="mt-3 grid gap-2" onSubmit={event => {
                event.preventDefault();
                const reason = String(new FormData(event.currentTarget).get("reason")).trim();
                if (reason) void decide(row.quote_id, reason);
              }}>
                <label>{t.reason}<textarea className={field} name="reason" maxLength={500} required/></label>
                <button disabled={busy} className={button}>{t.dispute}</button>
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
