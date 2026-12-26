"use client";

import {trackEvent} from "@/lib/analytics";
import Link from "next/link";
import {intent} from "./intent";
import {useState} from "react";
import {apiFetch} from "@/lib/api";

type Quote={price_eur:string;charge_acp:string;latency_ms:number;device:string;completed:number;refunded:number;free_ram_mb:number};

export function Offer({name,count,price,ru}:{name:string;count:number;price:string;ru:boolean}){
  const [policy,setPolicy]=useState("balanced");
  const [limit,setLimit]=useState(String(price));
  const [quote,setQuote]=useState<Quote|null>(null);
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  function reset(){
    setMessage("");
    setQuote(null);
  }
  async function match(){
    if(busy)return;
    reset();
    setBusy(true);
    const local=name.startsWith("local:");
    const params=new URLSearchParams({max_eur:limit,policy,operation:local?"local":name});
    if(local)params.set("model",name.slice(6));
    try{
      const data=await apiFetch("/compute/match?"+params.toString(),{cache:"no-store"});
      if(data){setQuote(data);trackEvent("network_quote_ready");}
      else setMessage(ru?"Нет подходящих узлов":"No matching nodes");
    }catch{setMessage(ru?"Не удалось получить предложение":"Quote unavailable");}
    finally{setBusy(false);}
  }
  const selection=intent(name,limit,policy);
  const field="rounded-lg border border-[var(--border)] bg-[var(--card)] p-2";
  return <section className="space-y-2 rounded-xl border border-[var(--border)] p-4">
    <h3 className="break-all">{name} · {count} · {ru?"от":"from"} €{price}</h3>
    <div className="flex flex-wrap items-center gap-2">
      <label>{ru?"Лимит €":"Limit €"} <input className={field+" w-24"} type="number" step="0.01" min="0.01" max="10"
        value={limit} disabled={busy} onChange={e=>{reset();setLimit(e.target.value);}}/></label>
      <select aria-label={ru?"Подбор":"Matching policy"} className={field} disabled={busy} value={policy}
        onChange={e=>{reset();setPolicy(e.target.value);}}>
        <option value="balanced">{ru?"Баланс":"Balanced"}</option>
        <option value="price">{ru?"Цена":"Price"}</option>
        <option value="reliability">{ru?"Надёжность":"Reliability"}</option>
      </select>
      <button className={field} disabled={busy||!(Number(limit)>0&&Number(limit)<=10)} onClick={()=>void match()}>
        {busy?"…":ru?"Подобрать без покупки":"Get quote only"}
      </button>
    </div>
    <p role="status">{message}{quote&&<>
      €{quote.price_eur} · {quote.charge_acp} ACP · {quote.device} · {quote.latency_ms} ms · {quote.free_ram_mb} MB ·
      {ru?" Выполнено ":" Completed "}{quote.completed} · {ru?"Возвраты ":"Refunds "}{quote.refunded}
    </>}</p>
    {quote && selection && <Link className="inline-block rounded-xl bg-emerald-400 px-4 py-2 font-semibold text-slate-950"
      onClick={()=>trackEvent("network_checkout_open")}
      href={"/ai/models?"+new URLSearchParams(selection).toString()+"#compute-order"}>
      {ru?"Перейти к заказу и проверить цену":"Continue to order and recheck price"}
    </Link>}
  </section>;
}
