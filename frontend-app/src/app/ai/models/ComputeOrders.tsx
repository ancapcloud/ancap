"use client";

import {useEffect,useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";
import {aiMarket} from "@/locales/aiMarket";
import {paid} from "./paid";
import {Operation,Reliability,useTools,kinds,type Rating} from "./ComputeTools";

export const computeLabels = {
  en:["Public word count","Max EUR","Find node","No eligible nodes","I agree to send public text to the selected node. Up to 32 distinct words. Verified counts are paid automatically.","Offer one job","Withdraw offer","Earned","Benchmark","Public samples have no payout. Resource metrics are self-reported.","Price in EUR · fee 5%"],
  ru:["Подсчёт слов","Лимит в EUR","Подобрать узел","Нет подходящих узлов","Согласен передать открытый текст выбранному узлу. До 32 разных слов. Проверенный результат оплачивается автоматически.","Принять одно задание","Снять предложение","Заработано","Проверка скорости","Тестовые задания без выплат. Показатели передаёт сам узел.","Цена в EUR · комиссия 5%"],
  uk:["Підрахунок слів","Ліміт у EUR","Знайти вузол","Немає доступних вузлів","Погоджуюся передати відкритий текст вибраному вузлу. До 32 різних слів. Перевірений результат оплачується автоматично.","Прийняти одне завдання","Зняти пропозицію","Зароблено","Перевірка швидкості","Тестові завдання без виплат. Дані надає вузол.","Ціна в EUR · комісія 5%"],
  de:["Wörter zählen","Max. EUR","Knoten finden","Kein geeigneter Knoten","Öffentlichen Text an den gewählten Knoten senden. Bis 32 verschiedene Wörter. Geprüfte Ergebnisse automatisch bezahlen.","Einen Auftrag anbieten","Angebot zurückziehen","Verdient","Leistungstest","Keine Vergütung für Tests. Messwerte vom Knoten gemeldet.","Preis in EUR · Gebühr 5 %"],
  "zh-Hant":["詞頻統計","歐元上限","尋找節點","無適用節點","同意將公開文字傳送給所選節點。最多 32 個不同的詞。驗證後自動付款。","接受一項工作","撤銷報價","已賺取","效能測試","測試作業不付款。指標由節點自行回報。","歐元價格 · 手續費 5%"],
};
type Match=Rating & {node_id:string;price_eur:string;charge_acp:string;latency_ms:number};
type Order={id:string;status:string;operation?:string;counts:Record<string,number>|null};
const field="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
export function ComputeOrders(){
  const {lang}=useLanguage();
  const t=computeLabels[lang],p=paid[lang];
  const tools=useTools();
  const [operation,choose]=useState("count");
  const [history,setHistory]=useState<{enabled:boolean;items:Order[]}>({enabled:false,items:[]});
  const [match,setMatch]=useState<Match|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [revision,reload]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    async function refresh(){
      try{
        const data=await apiFetch("/compute/orders",{cache:"no-store",signal:controller.signal});
        if (!controller.signal.aborted && Array.isArray(data?.items))setHistory(data);
      } catch { if(!controller.signal.aborted)setMessage(aiMarket[lang].error); }
    }
    void refresh();
    const timer=window.setInterval(refresh,10000);
    return ()=>{controller.abort();window.clearInterval(timer);};
  },[lang,revision]);
  if(!history.enabled && !history.items.length && !message)return null;
  return <section className="mt-4 grid gap-3 rounded-xl bg-[var(--card)] p-4">
    <h3 className="font-semibold">{operation==="count"?t[0]:tools[kinds.indexOf(operation)]}</h3>
    {history.enabled && <form className="flex flex-wrap items-end gap-3" onSubmit={async e=>{
      e.preventDefault();
      const max=new FormData(e.currentTarget).get("max");
      const policy=new FormData(e.currentTarget).get("policy");
      setBusy(true);setMessage("");setMatch(null);
      try{
        const next=await apiFetch("/compute/match?max_eur="+encodeURIComponent(String(max))+"&operation="+operation+"&policy="+policy,{cache:"no-store"});
        if(next)setMatch(next);else setMessage(t[3]);
      }catch{setMessage(aiMarket[lang].error);}
      finally{setBusy(false);}
    }}>
      <Operation disabled={busy} onChange={value=>{choose(value);setMatch(null);}}/>
      <label>{tools[14]} <select name="policy" disabled={busy} className={field} onChange={()=>setMatch(null)}>
        {["balanced","price","reliability"].map((value,i)=><option key={value} value={value}>{tools[i+3]}</option>)}
      </select></label>
      <label>{t[1]} <input className={field} type="number" disabled={busy} min="0.01" max="10" step="0.01" defaultValue="0.10" name="max" required onChange={()=>setMatch(null)}/></label>
      <button disabled={busy} className={field}>{t[2]}</button>
    </form>}
    {history.enabled && match && <form className="grid gap-3" onSubmit={async e=>{
      e.preventDefault();
      if(busy)return;
      const text=String(new FormData(e.currentTarget).get("text"));
      setBusy(true);setMessage("");
      try{
        await apiFetch("/compute/orders",{method:"POST",body:JSON.stringify({request_id:crypto.randomUUID(),operation,node_id:match.node_id,public_text:text,consent_public:true,confirmed_acp:match.charge_acp})});
      }catch{setMessage(aiMarket[lang].error+" "+p.retry);}
      finally{setBusy(false);setMatch(null);reload(n=>n+1);}
    }}>
      <p className="break-all">{match.node_id} · {match.latency_ms} ms · €{match.price_eur}</p>
      <Reliability node={match}/>
      <textarea className={field} name="text" required maxLength={2000} aria-label={operation==="count"?t[0]:tools[kinds.indexOf(operation)]} disabled={busy}/>
      <label><input type="checkbox" required disabled={busy}/> {operation==="count"?t[4]:tools[15]}</label>
      <button className="rounded-xl bg-emerald-400 p-2 font-semibold text-slate-950" disabled={busy}>{p.reserve} {match.charge_acp} ACP</button>
    </form>}
    {message && <p role="status">{message}</p>}
    {history.items.map(row=><details key={row.id}><summary className="cursor-pointer break-all">{row.status==="paid"?p.paid:row.status==="refunded"?p.refunded:p.reserved} · {row.id}</summary>
      <p>{tools[kinds.indexOf(row.operation || "count")]}</p>
      {row.counts && <div className="mt-2 grid gap-1">{Object.entries(row.counts).map(([word,n])=><div className="break-all" key={word}>{word} · {n}</div>)}</div>}
    </details>)}
  </section>;
}
