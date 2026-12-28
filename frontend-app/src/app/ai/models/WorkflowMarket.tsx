"use client";

import {useCallback,useEffect,useLayoutEffect,useRef,useState} from "react";
import Link from "next/link";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";
import {formatAcp} from "./formatAcp";
import {workflowMarket} from "./workflowMarketCopy";
import {paid} from "./paid";
import {matchesSubmittedOrder,matchesSubmittedSubscription,findSubmittedSubscription,type SubmittedSubscription} from "./checkoutRecovery";
import {restoreRecipeSubmission,persistRecipeSubmission,clearRecipeSubmission,type RecipeSubmission} from "./recipeRecovery";
import {matchesRecipeQuote,validRecipeTerms,validRecipeTotal,type RecipeOfferTerm} from "./recipeTerms";

type Rating={rating:number|null;paid:number;refunded:number};
type Item={input_label?:string;reserve_active?:boolean;backup_model?:string;id:string;publication:string;title:string;author:Rating;author_eur:string;providers:(Rating&{model:string})[];mode:string;steps:number;available:boolean;total_acp:string};
type Tail={node_id:string;backup_id?:string;charge_acp:string};
type Step={offer_id:string;fallback_id:string|null;instruction:string};
type Schedule={pause_reason?:string;id:string;recipe_id:string;status:string;remaining:number;used_acp:string;cap_acp:string;next_at:string};
type Own={id:string;title:string|null;published:boolean;price_eur:string};
type NetworkIncome={paid_orders:number;refunded_orders:number;turnover_acp:string;payout_acp:string;fee_acp:string};
type Sales={paid:number;repeat:number;buyers:number;earned:string;last_30d:string;internal:number;recipes:{title:string;paid:number;repeat:number;earned:string}[]};
type Income={sales?:Sales;total_acp:string;lines:{role:string;acp:string;payments:number}[]};
const button="rounded-xl border border-[var(--border)] px-3 py-2 text-sm disabled:opacity-50";
const panel="min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4";
const field="max-w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2";
const rating=(x:Rating)=>x.rating==null?"—":x.rating+"% ("+x.paid+"/"+(x.paid+x.refunded)+")";
const root="/ai-models/";
const post=(path:string,data:unknown)=>apiFetch(root+path,{method:"POST",body:JSON.stringify(data)});

export function WorkflowMarket({ownerId,revision,changed}:{ownerId:string|null;revision:number;changed:()=>void}){
  const signed=!!ownerId;
  const {lang}=useLanguage();
  const t=workflowMarket[lang];
  const c=paid[lang];
  const reasons=t.reasons;
  const active=useRef(false);
  useLayoutEffect(()=>{active.current=true;return()=>{active.current=false;}},[]);
  const [offset,page]=useState(0);
  const [items,setItems]=useState<Item[]|null>(null);
  const [own,setOwn]=useState<Own[]>([]);
  const allStatuses={en:"All statuses",ru:"Все статусы",uk:"Усі статуси",de:"Alle Status","zh-Hant":"所有狀態"}[lang];
  const [statusFilter,setStatusFilter]=useState("");
  const [subs,setSubs]=useState<Schedule[]>([]);
  const [network,setNetwork]=useState<NetworkIncome|null>(null);
  const [income,setIncome]=useState<Income|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const [quoteFailed,setQuoteFailed]=useState(false);
  const [pendingQuote,setPendingQuote]=useState<string|null>(null);
  const [pendingSubscription,setPendingSubscription]=useState<SubmittedSubscription|null>(null);
  const [recoveryReady,setRecoveryReady]=useState(false);
  const [recoveryBlocked,setRecoveryBlocked]=useState(false);
  const restoreRecovery=useCallback(()=>{
    if(!ownerId){setRecoveryReady(false);return false;}
    const r=restoreRecipeSubmission(ownerId);
    const submission=r.status==="pending"?r.submission:null;
    setPendingQuote(submission?.kind==="order"?submission.quoteId:null);
    setPendingSubscription(submission?.kind==="subscription"?submission.subscription:null);
    setRecoveryBlocked(r.status==="blocked");setRecoveryReady(true);
    return r.status==="empty";
  },[ownerId]);
  useLayoutEffect(()=>{restoreRecovery();},[restoreRecovery]);
  function remember(submission:RecipeSubmission){
    if(!ownerId||!persistRecipeSubmission(ownerId,submission)){
      if(restoreRecovery())setRecoveryBlocked(true);
      return false;
    }
    if(submission.kind==="order")setPendingQuote(submission.quoteId);
    else setPendingSubscription(submission.subscription);
    return true;
  }
  const [input,setInput]=useState("");
  const [detail,show]=useState<{pair:boolean;models:string[];id:string;publication:string|null;steps:Step[];terms:RecipeOfferTerm[];total:string|null}|null>(null);
  const [tail,setTail]=useState<Tail|null>(null);
  const [runs,setRuns]=useState(2);
  const [interval,setIntervalHours]=useState(24);
  useEffect(()=>{
    const controller=new AbortController();
    const get=(path:string)=>apiFetch(root+path,{cache:"no-store",signal:controller.signal});
    const fail=()=>{if(!controller.signal.aborted){setError(true);setItems(current=>current??[])}};
    setError(false);
    setItems(null);
    get("market?limit=7&offset="+offset).then(rows=>{if(!controller.signal.aborted)setItems(Array.isArray(rows)?rows:[])}).catch(fail);
    get("network-income").then(data=>{if(!controller.signal.aborted&&data?.turnover_acp!=null)setNetwork(data)}).catch(()=>{});
    if(!signed){setIncome(null);setOwn([]);setSubs([]);show(null);setInput("");}
    // Refresh schedules independently: a slow previous read must not overwrite
    // a newer status (including a cancellation or an automatic pause).
    let schedulesRead=0;
    function refreshSchedules(){
      const read=++schedulesRead;
      get("subscriptions").then(rows=>{
        if(controller.signal.aborted||read!==schedulesRead)return;
        if(!Array.isArray(rows))throw Error();
        setSubs(rows);
      }).catch(()=>{if(read===schedulesRead)fail()});
    }
    if(signed)refreshSchedules();
    if(signed)Promise.all([get("my-recipes"),get("earnings")]).then(([recipes,wallet])=>{
      if(controller.signal.aborted)return;
      if(Array.isArray(recipes))setOwn(recipes);
      if(Array.isArray(wallet?.lines))setIncome(wallet);
    }).catch(fail);
    const timer=window.setInterval(()=>{
      if(document.hidden)return;
      get("market?limit=7&offset="+offset).then(rows=>{if(!controller.signal.aborted)setItems(Array.isArray(rows)?rows:[])}).catch(fail);
      if(signed){
        refreshSchedules();
        get("earnings").then(wallet=>{if(!controller.signal.aborted&&Array.isArray(wallet?.lines))setIncome(wallet)}).catch(fail);
      }
    },60000);
    return ()=>{window.clearInterval(timer);controller.abort()};
  },[offset,signed,revision]);
  async function act(work:()=>Promise<unknown>,refresh=true){
    if(busy)return;
    setBusy(true);setError(false);
    try{await work();if(refresh){show(null);setInput("");changed()}}catch{setError(true)}finally{setBusy(false)}
  }
  function preview(id:string,publication:string|null){
    void act(async()=>{
      const data=await apiFetch(root+"recipes/"+id,{cache:"no-store"});
      if(!Array.isArray(data.steps))throw Error();
      const terms=validRecipeTerms(data.steps,data.offer_terms)?data.offer_terms:[];
      setInput("");setTail(null);show({id,publication,steps:data.steps,pair:!!data.automatic_pair,models:data.route_models||[],terms,total:validRecipeTotal(data.total_acp)?data.total_acp:null});
    },false);
  }
  function instructions(steps:Step[]){
    return <ol className="grid gap-2 text-sm">{steps.map((s,i)=><li className="break-all" key={i}>{i+1}. {s.instruction}<br/>{s.offer_id}{s.fallback_id&&" / "+s.fallback_id}</li>)}</ol>
  }
  async function checkSubmission(){
    if(busy||!pendingQuote)return;
    setBusy(true);
    try{
      const order=await apiFetch(root+"orders/"+encodeURIComponent(pendingQuote),{cache:"no-store"});
      if(!active.current)return;
      if(!ownerId||!matchesSubmittedOrder(order,pendingQuote)||!clearRecipeSubmission(ownerId,{kind:"order",quoteId:pendingQuote}))throw Error();
      setPendingQuote(null);show(null);setInput("");setTail(null);changed();
      document.getElementById("orders")?.scrollIntoView();
    }catch{ /* Keep the lock until the exact order is found. */ }
    finally{if(active.current)setBusy(false);}
  }
  async function checkSubscription(){
    if(busy||!pendingSubscription)return;
    setBusy(true);
    try{
      const data=await apiFetch(root+"subscriptions",{cache:"no-store"});
      if(!active.current)return;
      if(!ownerId||!findSubmittedSubscription(data,pendingSubscription)||!clearRecipeSubmission(ownerId,{kind:"subscription",subscription:pendingSubscription}))throw Error();
      setPendingSubscription(null);show(null);setInput("");setTail(null);changed();
      const schedules=document.getElementById("workflow-market-schedules") as HTMLDetailsElement|null;
      if(schedules){schedules.open=true;schedules.scrollIntoView();}
    }catch{ /* Absence or a failed read is not proof of no schedule. */ }
    finally{if(active.current)setBusy(false);}
  }
  function purchase(item:Item,steps:Step[],automatic:boolean){
    if(!ownerId||busy||!recoveryReady||recoveryBlocked||pendingQuote||pendingSubscription||!restoreRecovery())return;
    const terms=detail?.terms;
    if(!detail||detail.id!==item.id||detail.publication!==item.publication||!validRecipeTotal(detail.total)||!validRecipeTerms(steps,terms)){
      setQuoteFailed(true);return;
    }
    const perRun=(Number(detail.total)+Number(tail?.charge_acp||0)).toFixed(2);
    const compute=tail?{node_id:tail.node_id,backup_id:tail.backup_id,charge_acp:tail.charge_acp,operation:"stats",consent_public:true}:undefined;
    const limit=(Number(perRun)*runs).toFixed(2);
    const question=automatic?
      t.noRenewal+interval+" h · "+runs+" × "+perRun+" ACP = "+limit+" ACP":
      t.reserve+perRun+" ACP";
    const route=automatic&&detail?.pair?t.backupRoute:detail?.models.length ? " · "+detail.models.join(t.onFailure):"";
    if(!window.confirm(question+route+(compute?t.computeConsent:"")+t.reviewNote))return;
    setQuoteFailed(false);
    void act(async()=>{
      if(automatic){
        const submitted={id:crypto.randomUUID(),recipeId:item.id,intervalHours:interval,perRun,capAcp:limit};
        const receipt:RecipeSubmission={kind:"subscription",subscription:submitted};
        if(!active.current||!remember(receipt))return;
        try{
          const result=await post("recipes/"+item.id+"/subscriptions",{request_id:submitted.id,publication:item.publication,interval_hours:interval,runs,per_run:perRun,cap_acp:limit,inspected_offer_terms:terms,compute,confirm_external_review_48h:true});
          if(!active.current)return;
          if(!matchesSubmittedSubscription(result,submitted)||!clearRecipeSubmission(ownerId,receipt))throw Error();
          setPendingSubscription(null);
        }catch{
          if(active.current)setPendingSubscription(submitted);
          changed();
          return;
        }
      }else{
        let attemptedQuote:string|null=null;
        try{
          const q=await post("quotes",{request_id:crypto.randomUUID(),offer_ids:steps.map(s=>s.offer_id)});
          // The free quote may finish after the Public-only recipe form was discarded.
          if(!active.current)return;
          if(typeof q.id!=="string"||!q.id||q.status!=="current"||!terms||!matchesRecipeQuote(terms,q.offer_terms))throw Error();
          const quoteId:string=q.id;
          const receipt:RecipeSubmission={kind:"order",quoteId};
          if(!remember(receipt))return;
          attemptedQuote=quoteId;
          const order=await post("quotes/"+encodeURIComponent(quoteId)+"/workflow",{steps,mode:item.mode,recipe_id:item.id,...(item.input_label?{input_text:input.trim()}:{}),confirmed_acp:perRun,compute,confirm_external_review_48h:true});
          if(!active.current)return;
          if(!matchesSubmittedOrder(order,quoteId)||!clearRecipeSubmission(ownerId,receipt))throw Error();
          setPendingQuote(null);
        }catch{
          if(active.current){if(attemptedQuote)setPendingQuote(attemptedQuote);else setQuoteFailed(true);}
          if(attemptedQuote)changed();
          return;
        }
      }
      if(active.current){show(null);setInput("");setTail(null);}
      changed();
    },false);
  }
  return <section className="mt-6 grid gap-4">
    <details className={panel}>
      <summary className="cursor-pointer font-semibold">
        {t.templateTitle}
      </summary>
      <p className="mt-2 text-sm text-[var(--text-muted)]">
        {t.templateLead}
      </p>
      <label className="mt-3 grid gap-2 text-sm">
        {t.templateCopy}
        <textarea readOnly rows={3} className={field+" w-full"} value={t.templateBody} />
      </label>
    </details>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">{t.title}</h2>
      <button className={button} disabled={busy} onClick={changed}>{t.refresh}</button>
    </div>
    {network&&<div className={panel+" text-sm"}><h3 className="font-semibold">{t.settlement}</h3>
      <p>{t.turnover} {formatAcp(network.turnover_acp)} ACP · {t.payouts} {formatAcp(network.payout_acp)} ACP · {t.fees} {formatAcp(network.fee_acp)} ACP</p>
      <p>{t.paid} {network.paid_orders} · {t.refunds} {network.refunded_orders}</p></div>}
    {error&&<p role="alert">{t.error}</p>}
    {signed&&recoveryBlocked&&<p role="alert">{t.recoveryBlocked}</p>}
    {quoteFailed&&<p role="alert">{c.quoteFailed}</p>}
    {pendingQuote&&<div role="alert" className={panel+" grid gap-2"}>
      <p>{c.submissionUncertain} <span className="break-all">{pendingQuote}</span></p>
      <button className={button} disabled={busy} onClick={()=>void checkSubmission()}>{c.checkSubmission}</button>
      <a href="#orders">{c.open}</a>
    </div>}
    {pendingSubscription&&<div role="alert" className={panel+" grid gap-2"}>
      <p>{t.subscriptionUncertain} <span className="break-all">{pendingSubscription.id}</span></p>
      <button className={button} disabled={busy} onClick={()=>void checkSubscription()}>{t.checkSubscription}</button>
    </div>}
    {items===null&&!error&&<p role="status" className="text-sm">{t.loading}</p>}
    {items&&items.length>0&&<p className="text-sm">{t.ratings}</p>}
    {items&&items.length>0&&<p className="text-sm text-[var(--text-muted)]">{t.publishedAs}</p>}
    {items&&!items.length&&<p className="text-sm">{t.empty}</p>}
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {(items||[]).slice(0,6).map(item=><div key={item.id} className={panel+" grid content-start gap-3 text-sm"}>
        <h3 className="break-words text-lg font-semibold">{item.title}</h3>
        {item.input_label&&<p className="text-[var(--text-muted)]">{item.input_label}</p>}
        {item.reserve_active?<p className="font-medium text-amber-500">{t.backupActive}</p>:item.backup_model?<p className="font-medium text-emerald-500">{t.fallback} · {item.backup_model}</p>:null}
        <p>{item.mode} · {item.steps} {t.steps}</p>
        <p>{t.author} · {rating(item.author)} · €{item.author_eur}</p>
        {item.providers.map((p,i)=><p key={i}>{i+1}. {p.model} · {rating(p)}</p>)}
        <p className="text-lg font-semibold">{item.available?"€"+(Number(item.total_acp)/100).toFixed(2)+" · "+formatAcp(item.total_acp)+" ACP":t.unavailable}</p>
        {signed?<button className={button} disabled={busy} onClick={()=>preview(item.id,item.publication)}>{t.inspect}</button>
          :<Link className={button+" inline-block text-center"} href="/login?next=%2Fai%2Fmodels%23recipes">{t.signIn}</Link>}
        {detail?.id===item.id&&detail.publication===item.publication&&<>
          {instructions(detail.steps)}
          {!!detail.models.length&&<p>{detail.models.join(t.onFailure)}</p>}
          {detail.terms.length>0&&detail.total!==null&&<div className="grid gap-1">
            <p className="font-medium">{t.inspectedTerms} · {formatAcp(detail.total)} ACP</p>
            {detail.terms.map((term,i)=><p key={i}>{i+1}. {term.model} · €{term.price_eur}</p>)}
          </div>}
          {item.available&&!own.some(o=>o.id===item.id)&&<>
            {item.input_label&&<label className="grid gap-2">
              {t.sourceText}
              <textarea rows={5} maxLength={1200} className={field+" w-full"} value={input} onChange={event=>setInput(event.target.value)} />
              <span className="text-right text-xs">{input.length} / 1200</span>
            </label>}
            <button disabled={busy} className={button} onClick={()=>void act(async()=>{
              const offer=await apiFetch("/compute/match?bundle=true&operation=stats&max_eur=10",{cache:"no-store"});
              if(!offer?.node_id)throw Error();
              setTail(offer);
            },false)}>{t.addCompute}</button>
            {tail&&<p className="break-all">Compute + {formatAcp(tail.charge_acp)} ACP · {tail.node_id}{tail.backup_id&&" / "+tail.backup_id} <button className={button} onClick={()=>setTail(null)}>{t.remove}</button></p>}
            {tail&&<p>{t.computePublic}</p>}
            <button disabled={busy||!recoveryReady||recoveryBlocked||!!pendingQuote||!!pendingSubscription||!validRecipeTerms(detail.steps,detail.terms)||!validRecipeTotal(detail.total)||!!item.input_label&&!input.trim()} className={button} onClick={()=>purchase(item,detail.steps,false)}>{t.runOnce}</button>
            {!item.input_label&&<>
            <label>{t.interval} <select className={field} disabled={busy} value={interval} onChange={e=>setIntervalHours(Number(e.target.value))}><option value={1}>{t.hourly}</option><option value={24}>{t.daily}</option><option value={168}>{t.weekly}</option></select></label>
            <p>{t.scheduleNote}</p>
            <label>{t.runs} <input className={field+" w-20"} type="number" min={1} max={30} value={runs} onChange={e=>setRuns(Number(e.target.value))}/></label>
            <button className={button} disabled={busy||!recoveryReady||recoveryBlocked||!!pendingQuote||!!pendingSubscription||!validRecipeTerms(detail.steps,detail.terms)||!validRecipeTotal(detail.total)||!Number.isInteger(runs)||runs<1||runs>30} onClick={()=>purchase(item,detail.steps,true)}>{t.subscribe} {validRecipeTotal(detail.total)?((Number(detail.total)+Number(tail?.charge_acp||0))*runs).toFixed(2):"—"} ACP</button>
          </>}
            </>}
        </>}
      </div>)}
    </div>
    {items&&(offset>0||items.length>6)&&<div><button className={button} disabled={!offset||busy} onClick={()=>page(offset-6)}>←</button><button className={button} disabled={items.length<7||busy} onClick={()=>page(offset+6)}>→</button></div>}
    {signed&&income?.sales&&<SalesPanel data={income.sales} lang={lang} />}
    {signed&&<details id="workflow-market-schedules" className={panel}>
      <summary className="cursor-pointer font-semibold">{t.mine}</summary>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <div className="grid content-start gap-3">
          {own.map(row=><div className="grid gap-2" key={row.id}>
            <p className="break-all">{row.title||row.id} · €{row.price_eur}</p>
            <button disabled={busy} className={button} onClick={()=>preview(row.id,null)}>{t.review}</button>
            {detail?.id===row.id&&!detail.publication&&<>
              {instructions(detail.steps)}
              <button className={button} disabled={busy} onClick={()=>{
                const title=row.published?null:window.prompt(t.titlePrompt,row.title||"");
                if(!row.published&&!title)return;
                void act(()=>post("recipes/"+row.id+"/publication",{public:!row.published,title}));
              }}>{row.published?t.unpublish:t.publish}</button>
            </>}
          </div>)}
        </div>
        <div className="grid content-start gap-3">
          <select className={field} aria-label={allStatuses} value={statusFilter} onChange={event=>setStatusFilter(event.target.value)}>
            <option value="">{allStatuses} ({subs.length})</option>
            {Object.entries(t.scheduleStatus).map(([key,label])=><option key={key} value={key}>{label} ({subs.filter(s=>s.status===key).length})</option>)}
          </select>
          {subs.filter(s=>!statusFilter||s.status===statusFilter).map(s=><div className="break-all" key={s.id}>
            <p>{s.recipe_id} · {t.scheduleStatus[s.status as keyof typeof t.scheduleStatus]||s.status}</p>
            <p>{t.scheduleBudget} · {formatAcp(s.used_acp)} / {formatAcp(s.cap_acp)} ACP</p>
            <p>{t.scheduleBudgetNote}</p>
            <p>{t.remaining} {s.remaining}</p>
            {s.pause_reason&&s.status==="paused"&&<p>{reasons[s.pause_reason as keyof typeof reasons]||s.pause_reason}</p>}
            {s.status==="active"&&<><p>{new Date(s.next_at).toLocaleString(lang)}</p>
            <button className={button} disabled={busy} onClick={()=>void act(()=>apiFetch(root+"subscriptions/"+s.id,{method:"DELETE"}))}>{t.cancel}</button></>}
          </div>)}
        </div>
        {income&&<div><h3 className="text-lg font-semibold">{t.received} · {formatAcp(income.total_acp)} ACP</h3>
          {income.lines.map(x=><p key={x.role}>{x.role} · {Number(x.acp).toFixed(2)} ACP · × {x.payments}</p>)}
        </div>}
      </div>
    </details>}
  </section>;
}


function SalesPanel({data,lang}:{data:Sales;lang:keyof typeof workflowMarket}){
  const t=workflowMarket[lang];
  const money=(value:string)=>formatAcp(value)+" ACP";
  const cards=[
    [t.sales30,money(data.last_30d)],
    [t.paidRuns,data.paid],
    [t.buyers,data.buyers],
    [t.repeats,data.repeat+" · "+(data.paid?Math.round(100*data.repeat/data.paid):0)+"%"]
  ];
  return <section className={panel+" grid gap-4"}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-lg font-semibold">{t.sales}</h3>
      <span className="text-xs text-[var(--text-muted)]">{t.salesTick}</span>
    </div>
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {cards.map(([label,value])=><div key={label} className="rounded-xl bg-[var(--bg)] p-3">
        <dt className="text-xs text-[var(--text-muted)]">{label}</dt>
        <dd className="mt-1 break-words text-xl font-semibold tabular-nums">{value}</dd>
      </div>)}
    </dl>
    <p className="text-sm">{t.allTime} · {money(data.earned)}</p>
    {data.recipes.map((row,i)=><div className="flex flex-wrap justify-between gap-2 border-t border-[var(--border)] pt-3 text-sm" key={i}>
      <strong>{row.title}</strong><span>{row.paid} {t.salesWord} · {row.repeat} {t.repeatWord} · {money(row.earned)}</span>
    </div>)}
    <p className="text-xs text-[var(--text-muted)]">{t.repeatNote} · {data.internal}</p>
  </section>;
}
