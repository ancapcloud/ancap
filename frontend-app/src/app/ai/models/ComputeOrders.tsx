"use client";
import {trackEvent} from "@/lib/analytics";
import {intent} from "../../network/intent";
import {models} from "./ComputeTools";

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
type Match=Rating & {device?:string;cpu_threads?:number;free_ram_mb?:number;node_id:string;price_eur:string;charge_acp:string;latency_ms:number;model?:string|null};
type Order={charge_acp:string;answer?:string;device?:string;deadline:string;id:string;status:string;operation?:string;model?:string|null;counts:Record<string,number>|null};
const field="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
export function ComputeOrders(){
  const [preset,setPreset]=useState<ReturnType<typeof intent>>(null);
  useEffect(()=>{
    if(location.hash!=="#compute-order")return;
    const q=new URLSearchParams(location.search);
    const op=q.get("operation")||"";
    setPreset(intent(op==="local"?"local:"+ (q.get("model")||""):op,q.get("limit")||"",q.get("policy")||""));
  },[]);
  return <OrderPanel key={preset?"selected":"default"} preset={preset}/>;
}

function OrderPanel({preset}:{preset:ReturnType<typeof intent>}){
  const {lang}=useLanguage();
  const t=computeLabels[lang],p=paid[lang];
  const tools=useTools();
  const [operation,choose]=useState(preset?.operation??"count");
  const [model,setModel]=useState(preset?.model??"");
  const local=!!models[operation];
  const [sources,setSources]=useState<{quote_id:string;answer:string}[]>([]);
  const [source,setSource]=useState("");
  useEffect(()=>{
    if(!local)return;
    let active=true;
    apiFetch("/ai-models/orders",{cache:"no-store"}).then(rows=>{
      if(active)setSources(rows.filter((r:{status:string;answer?:string;executed_offers?:string[]})=>r.status==="paid"&&r.answer&&r.answer.length<=2000&&(r.executed_offers?.length||0)>=2));
    }).catch(()=>{if(active)setMessage(aiMarket[lang].error)});
    return ()=>{active=false};
  },[local,lang]);
  const [loaded,setLoaded]=useState(false);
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
        if (!controller.signal.aborted && Array.isArray(data?.items)){setHistory(data);setLoaded(true);}
      } catch { if(!controller.signal.aborted)setMessage(aiMarket[lang].error); }
    }
    void refresh();
    const timer=window.setInterval(refresh,10000);
    return ()=>{controller.abort();window.clearInterval(timer);};
  },[lang,revision]);
  useEffect(()=>{
    if(preset && history.enabled)document.getElementById("compute-order")?.scrollIntoView();
  },[preset,history.enabled]);
  if(!loaded && !message)return preset?<p role="status">{lang==="ru"?"Загрузка…":"Loading…"}</p>:null;
  if(!history.enabled && !history.items.length && !message)return preset?<p role="status">{lang==="ru"?"Оформление пока недоступно":"Checkout currently unavailable"}</p>:null;
  return <section id="compute-order" className="scroll-mt-24 mt-4 grid gap-3 rounded-xl bg-[var(--card)] p-4">
    <h3 className="font-semibold">{operation==="local"?(model||models.local):local?models[operation]:operation==="count"?t[0]:tools[kinds.indexOf(operation)]}</h3>
    {history.enabled && <form className="flex flex-wrap items-end gap-3" onSubmit={async e=>{
      e.preventDefault();
      const form=new FormData(e.currentTarget);
      const max=form.get("max");
      const wanted=String(form.get("model")||model).trim();
      const resources=new URLSearchParams({min_threads:String(form.get("threads")||1),min_ram_mb:String(form.get("ram")||0),gpu_only:String(form.has("gpu"))});
      const policy=new FormData(e.currentTarget).get("policy");
      if(operation==="local"&&!wanted){setMessage(lang==="ru"?"Укажите имя локальной модели":"Enter the local model name");return;}
      setBusy(true);setMessage("");setMatch(null);
      try{
        const next=await apiFetch("/compute/match?max_eur="+encodeURIComponent(String(max))+"&operation="+operation+"&policy="+policy+"&"+resources+(operation==="local"?"&model="+encodeURIComponent(wanted):""),{cache:"no-store"});
        if(next){setMatch(next);trackEvent("compute_quote_ready",{from_network:!!preset});}else setMessage(t[3]);
      }catch{setMessage(aiMarket[lang].error);}
      finally{setBusy(false);}
    }}>
      <Operation initial={preset?.operation} disabled={busy} local onChange={value=>{setSource("");choose(value);setMatch(null);}}/>
      {operation==="local"&&<label>{lang==="ru"?"Модель":"Model"} <input className={field} name="model" value={model} disabled={busy} maxLength={128} onChange={e=>{setModel(e.target.value);setMatch(null);}} required/></label>}
      <label>{tools[14]} <select defaultValue={preset?.policy} name="policy" disabled={busy} className={field} onChange={()=>setMatch(null)}>
        {["balanced","price","reliability"].map((value,i)=><option key={value} value={value}>{tools[i+3]}</option>)}
      </select></label>
      <label>{t[1]} <input className={field} type="number" disabled={busy} min="0.01" max="10" step="0.01" defaultValue={preset?.limit??"0.10"} name="max" required onChange={()=>setMatch(null)}/></label>
      <label>CPU ≥ <input name="threads" className={field+" w-24"} type="number" min={1} max={65536} defaultValue={1} disabled={busy} onChange={()=>setMatch(null)}/></label>
      <label>RAM ≥ <input name="ram" className={field+" w-28"} type="number" min={0} defaultValue={0} disabled={busy} onChange={()=>setMatch(null)}/> MiB</label>
      {local&&<label><input type="checkbox" name="gpu" disabled={busy} onChange={()=>setMatch(null)}/> {lang==="ru"?"Искать GPU":"Find GPU"}</label>}
      <button disabled={busy} className={field}>{t[2]}</button>
    </form>}
    {history.enabled && match && <form className="grid gap-3" onSubmit={async e=>{
      e.preventDefault();
      if(busy)return;
      const text=String(new FormData(e.currentTarget).get("text"));
      setBusy(true);setMessage("");
      try{
        await apiFetch("/compute/orders",{method:"POST",body:JSON.stringify({request_id:crypto.randomUUID(),operation,model:operation==="local"?match.model||model:undefined,workflow_id:local&&source?source:undefined,node_id:match.node_id,public_text:text,consent_public:true,confirmed_acp:match.charge_acp})});
        trackEvent("compute_order_created",{from_network:!!preset});
      }catch{setMessage(aiMarket[lang].error+" "+p.retry);}
      finally{setBusy(false);setMatch(null);reload(n=>n+1);}
    }}>
      <p className="break-all">{match.node_id} · {match.latency_ms} ms · €{match.price_eur}</p>
      {match.device&&<p>{match.device.toUpperCase()} · CPU × {match.cpu_threads} · {match.free_ram_mb} MiB</p>}
      <Reliability node={match}/>
      {local && <label>Workflow <select className={field} disabled={busy} value={source} onChange={e=>setSource(e.target.value)}>
        <option value="">{lang==="ru"?"Свой текст":"Custom text"}</option>
        {sources.map(s=><option key={s.quote_id} value={s.quote_id}>{s.quote_id}</option>)}
      </select></label>}
      <textarea key={source} readOnly={!!source} defaultValue={sources.find(s=>s.quote_id===source)?.answer} className={field} name="text" required maxLength={2000} aria-label={operation==="local"?(model||models.local):local?models[operation]:operation==="count"?t[0]:tools[kinds.indexOf(operation)]} disabled={busy}/>
      <label><input type="checkbox" required disabled={busy}/> {local?(lang==="ru"?"Передать этот публичный текст владельцу узла для краткого пересказа. Выплата после приёмки, возврат через 48 ч без приёмки.":"Send this public text to the node owner for summarization. Payment on acceptance, refund after 48h without acceptance."):operation==="count"?t[4]:tools[15]}</label>
      <button className="rounded-xl bg-emerald-400 p-2 font-semibold text-slate-950" disabled={busy}>{p.reserve} {match.charge_acp} ACP</button>
    </form>}
    {message && <p role="status">{message}</p>}
    {history.items.map(row=><details key={row.id}><summary className="cursor-pointer break-all">{row.status==="review"?p.review:row.status==="paid"?p.paid:row.status==="refunded"?p.refunded:p.reserved} · {row.id}</summary>
      <p>{row.operation==="local"?(row.model||models.local):models[row.operation||""]||tools[kinds.indexOf(row.operation || "count")]}</p>
      {row.answer && <p className="break-words">{row.device} · {row.answer}</p>}
      {row.status==="review" && <button className={field} disabled={busy} onClick={async()=>{
        setBusy(true);
        try{await apiFetch("/compute/orders/"+row.id+"/accept",{method:"POST"});reload(n=>n+1)}
        catch{setMessage(aiMarket[lang].error)}finally{setBusy(false)}
      }}>{p.accept} · {row.charge_acp} ACP · {new Date(row.deadline).toLocaleString(lang)}</button>}
      {row.counts && <div className="mt-2 grid gap-1">{Object.entries(row.counts).map(([word,n])=><div className="break-all" key={word}>{word} · {n}</div>)}</div>}
    </details>)}
  </section>;
}
