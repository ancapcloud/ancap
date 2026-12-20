"use client";

import { useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";
import { paid } from "./paid";
import { workflowText } from "./workflowText";
import { Attachment } from "./ComputeTools";

type Offer = { id: string; model: string; price_eur: string };
const field = "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
const blank = { offer_id: "", fallback_id: "", instruction: "" };

export function Workflow({ offers, done, preset }: { offers: Offer[]; done: () => void; preset?: (typeof blank)[] }) {
  const { lang } = useLanguage();
  const t = workflowText[lang];
  const c = paid[lang];
  const [steps, setSteps] = useState(preset ?? [blank, blank]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [compute,attach]=useState("");
  if (!offers.length) return null;
  const selected = steps.map(s => offers.find(o => o.id === s.offer_id));
  const amount = selected.reduce((sum,o) => sum + Math.round(Number(o?.price_eur || 0) * 100), 0);
  function change(next: typeof steps) {
    setSteps(next);
    setConfirmed(false);
    setError(false);
  }
  function option(o: Offer) {
    return <option key={o.id} value={o.id}>{o.model} · €{o.price_eur} · {o.id.slice(0,8)}</option>;
  }
  return <details className="my-5 rounded-2xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer text-lg font-semibold">{preset ? "Workflow · " + preset.length + " · " + amount + " ACP" : "Workflow · 2–5"}</summary>
    <form className="mt-4 grid gap-4 text-sm" onSubmit={async event => {
      event.preventDefault();
      if (busy || !confirmed || selected.some(o => !o)) return;
      setBusy(true);
      try {
        const quote = await apiFetch("/ai-models/quotes", { method:"POST", body:JSON.stringify({
          request_id:crypto.randomUUID(), offer_ids:steps.map(s => s.offer_id),
        }) });
        if (quote.status !== "current" || Number(quote.estimate.charge_acp) !== amount) throw Error();
        await apiFetch("/ai-models/quotes/" + quote.id + "/workflow", {method:"POST",body:JSON.stringify({
          steps:steps.map(s => ({ ...s, fallback_id:s.fallback_id || null })),
          confirmed_acp:quote.estimate.charge_acp, confirm_external_review_48h:true,
          compute_order_id:compute || undefined,
        })});
        change(preset ?? [blank, blank]);
        attach("");
        document.getElementById("orders")?.scrollIntoView();
      } catch {
        setError(true);
        setConfirmed(false);
      } finally {
        setBusy(false);
        done();
      }
    }}>
      {steps.map((s,i) => {
        const patch = (update: Partial<typeof blank>) => change(steps.map((item,k) => i === k ? {...item,...update} : item));
        const primary = selected[i];
        return <fieldset key={i} disabled={busy} className="grid min-w-0 gap-3 rounded-xl bg-[var(--bg)] p-3 sm:grid-cols-2">
          <label>{t.step} {i+1}
            <select className={field} disabled={!!preset} required value={s.offer_id} onChange={e => patch({offer_id:e.target.value,fallback_id:""})}>
              <option value="">{aiMarket[lang].choose}</option>
              {offers.map(option)}
            </select>
          </label>
          <label>{t.backup}
            <select className={field} value={s.fallback_id} onChange={e => patch({fallback_id:e.target.value})}>
              <option value="">{t.none}</option>
              {offers.filter(o => o.id !== s.offer_id && o.model === primary?.model && o.price_eur === primary.price_eur).map(option)}
            </select>
          </label>
          <label className="sm:col-span-2">{t.instruction} {i+1}
            <textarea required maxLength={500} className={field} value={s.instruction} onChange={e => patch({instruction:e.target.value})}/>
          </label>
        </fieldset>;
      })}
      {!preset && <div className="flex flex-wrap gap-4">
        {steps.length < 5 && <button type="button" disabled={busy} onClick={() => change([...steps,blank])}>+ {t.add}</button>}
        {steps.length > 2 && <button type="button" disabled={busy} onClick={() => change(steps.slice(0,-1))}>− {t.remove}</button>}
      </div>}
      <Attachment id={compute} change={id=>{attach(id);setConfirmed(false);}} disabled={busy}/>
      <label><input disabled={busy} required type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/> {t.share} {c.confirm}</label>
      <button disabled={busy || !confirmed || !selected.every(Boolean) || steps.some(s => s.instruction.length > 500 || !s.instruction.trim())} className="rounded-xl bg-emerald-400 p-3 font-semibold text-slate-950 disabled:opacity-50">
        {busy ? aiMarket[lang].loading : c.reserve + " €" + (amount/100).toFixed(2) + " · " + amount + " ACP"}
      </button>
      {error && <a role="alert" href="#orders">{aiMarket[lang].error} {c.retry}</a>}
    </form>
  </details>;
}
