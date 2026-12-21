"use client";

import {useEffect,useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";

type Rating={rating:number|null;paid:number;refunded:number};
type Item={id:string;publication:string;title:string;author:Rating;author_eur:string;providers:(Rating&{model:string})[];mode:string;steps:number;available:boolean;total_acp:string};
type Step={offer_id:string;fallback_id:string|null;instruction:string};
type Schedule={pause_reason?:string;id:string;recipe_id:string;status:string;remaining:number;used_acp:string;cap_acp:string;next_at:string};
type Own={id:string;title:string|null;published:boolean;price_eur:string};
type Income={total_acp:string;lines:{role:string;acp:string;payments:number}[]};
const button="rounded-xl border border-[var(--border)] px-3 py-2 text-sm disabled:opacity-50";
const panel="min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4";
const field="max-w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2";
const rating=(x:Rating)=>x.rating==null?"—":x.rating+"% ("+x.paid+"/"+(x.paid+x.refunded)+")";
const root="/ai-models/";
const post=(path:string,data:unknown)=>apiFetch(root+path,{method:"POST",body:JSON.stringify(data)});

export function WorkflowMarket({signed,revision,changed}:{signed:boolean;revision:number;changed:()=>void}){
  const {lang}=useLanguage();
  const ru=lang==="ru";
  const reasons:Record<string,string>=ru?{price:"Изменилась цена",balance:"Недостаточно ACP",provider:"Проверьте доступность и лимиты ИИ",unpublished:"Публикация снята",previous_order:"Спор или возврат"}:{price:"Price changed",balance:"Insufficient ACP",provider:"Check provider availability and limits",unpublished:"Publication withdrawn",previous_order:"Refund or dispute"};
  const [offset,page]=useState(0);
  const [items,setItems]=useState<Item[]>([]);
  const [own,setOwn]=useState<Own[]>([]);
  const [subs,setSubs]=useState<Schedule[]>([]);
  const [income,setIncome]=useState<Income|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const [detail,show]=useState<{id:string;publication:string|null;steps:Step[]}|null>(null);
  const [runs,setRuns]=useState(2);
  const [interval,setIntervalHours]=useState(24);
  useEffect(()=>{
    const controller=new AbortController();
    const get=(path:string)=>apiFetch(root+path,{cache:"no-store",signal:controller.signal});
    const fail=()=>{if(!controller.signal.aborted)setError(true)};
    setError(false);
    get("market?limit=7&offset="+offset).then(rows=>{if(!controller.signal.aborted&&Array.isArray(rows))setItems(rows)}).catch(fail);
    if(signed)Promise.all([get("my-recipes"),get("subscriptions"),get("earnings")]).then(([recipes,schedules,wallet])=>{
      if(controller.signal.aborted)return;
      if(Array.isArray(recipes))setOwn(recipes);
      if(Array.isArray(schedules))setSubs(schedules);
      if(Array.isArray(wallet?.lines))setIncome(wallet);
    }).catch(fail);
    return ()=>controller.abort();
  },[offset,signed,revision]);
  async function act(work:()=>Promise<unknown>,refresh=true){
    if(busy)return;
    setBusy(true);setError(false);
    try{await work();if(refresh){show(null);changed()}}catch{setError(true)}finally{setBusy(false)}
  }
  function preview(id:string,publication:string|null){
    void act(async()=>{
      const data=await apiFetch(root+"recipes/"+id,{cache:"no-store"});
      if(!Array.isArray(data.steps))throw Error();
      show({id,publication,steps:data.steps});
    },false);
  }
  function instructions(steps:Step[]){
    return <ol className="grid gap-2 text-sm">{steps.map((s,i)=><li className="break-all" key={i}>{i+1}. {s.instruction}<br/>{s.offer_id}{s.fallback_id&&" / "+s.fallback_id}</li>)}</ol>
  }
  function purchase(item:Item,steps:Step[],automatic:boolean){
    const limit=(Number(item.total_acp)*runs).toFixed(2);
    const question=automatic?
      (ru?"Подписка без продления. Первый запуск через ":"No renewal. First run in ")+interval+" h · "+runs+" × "+item.total_acp+" ACP = "+limit+" ACP":
      (ru?"Зарезервировать ":"Reserve ")+item.total_acp+" ACP";
    if(!window.confirm(question+(ru?" · Внешние поставщики получат инструкции и результаты по схеме Workflow. Автовыплата через 48 ч без спора.":" · External providers receive workflow inputs and outputs. Automatic payment after 48h without dispute.")))return;
    void act(async()=>{
      if(automatic){
        await post("recipes/"+item.id+"/subscriptions",{request_id:crypto.randomUUID(),publication:item.publication,interval_hours:interval,runs,per_run:item.total_acp,cap_acp:limit,confirm_external_review_48h:true});
      }else{
        const q=await post("quotes",{request_id:crypto.randomUUID(),offer_ids:steps.map(s=>s.offer_id)});
        if(q.status!=="current")throw Error();
        await post("quotes/"+q.id+"/workflow",{steps,mode:item.mode,recipe_id:item.id,confirmed_acp:item.total_acp,confirm_external_review_48h:true});
      }
    });
  }
  return <section className="mt-6 grid gap-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">{ru?"Платные Workflow":"Paid workflows"}</h2>
      <button className={button} disabled={busy} onClick={changed}>{ru?"Обновить витрину":"Refresh marketplace"}</button>
    </div>
    {error&&<p role="alert">{ru?"Не удалось обновить данные или подтвердить условия. Проверьте заказы перед повтором.":"Could not confirm terms or refresh data. Check orders before retrying."}</p>}
    {items.length>0&&<p className="text-sm">{ru?"Рейтинг показывает долю оплаченных заказов среди завершённых. В скобках указаны оплаченные и общее число заказов.":"Ratings show the share of settled orders that were paid, with paid and total counts."}</p>}
    {!items.length&&<p className="text-sm">{ru?"Нет опубликованных шаблонов":"No published recipes"}</p>}
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {items.slice(0,6).map(item=><div key={item.id} className={panel+" grid content-start gap-3 text-sm"}>
        <h3 className="break-words text-lg font-semibold">{item.title}</h3>
        <p>{item.mode} · {item.steps} {ru?"шагов":"steps"}</p>
        <p>{ru?"Автор":"Author"} · {rating(item.author)} · €{item.author_eur}</p>
        {item.providers.map((p,i)=><p key={i}>{i+1}. {p.model} · {rating(p)}</p>)}
        <p className="text-lg font-semibold">{item.available?"€"+(Number(item.total_acp)/100).toFixed(2)+" · "+item.total_acp+" ACP":ru?"Временно недоступно":"Unavailable"}</p>
        {signed&&<button className={button} disabled={busy} onClick={()=>preview(item.id,item.publication)}>{ru?"Посмотреть шаги":"Inspect steps"}</button>}
        {detail?.publication===item.publication&&detail&&<>
          {instructions(detail.steps)}
          {item.available&&!own.some(o=>o.id===item.id)&&<>
            <button disabled={busy} className={button} onClick={()=>purchase(item,detail.steps,false)}>{ru?"Разовый запуск":"Run once"}</button>
            <label>{ru?"Период":"Interval"} <select className={field} disabled={busy} value={interval} onChange={e=>setIntervalHours(Number(e.target.value))}><option value={1}>{ru?"Каждый час":"Hourly"}</option><option value={24}>{ru?"Ежедневно":"Daily"}</option><option value={168}>{ru?"Еженедельно":"Weekly"}</option></select></label>
            <p>{ru?"Предложения ИИ действуют 24 ч. Без продления поставщиком подписка приостановится. Предыдущий заказ должен быть оплачен.":"AI offers expire after 24h. Schedules pause without provider renewal and wait for previous settlement."}</p>
            <label>{ru?"Запусков":"Runs"} <input className={field+" w-20"} type="number" min={1} max={30} value={runs} onChange={e=>setRuns(Number(e.target.value))}/></label>
            <button className={button} disabled={busy||!Number.isInteger(runs)||runs<1||runs>30} onClick={()=>purchase(item,detail.steps,true)}>{ru?"Подписаться, лимит":"Subscribe, cap"} {(Number(item.total_acp)*runs).toFixed(2)} ACP</button>
          </>}
        </>}
      </div>)}
    </div>
    {(offset>0||items.length>6)&&<div><button className={button} disabled={!offset||busy} onClick={()=>page(offset-6)}>←</button><button className={button} disabled={items.length<7||busy} onClick={()=>page(offset+6)}>→</button></div>}
    {signed&&<details className={panel}>
      <summary className="cursor-pointer font-semibold">{ru?"Мои публикации, подписки и доходы":"My publications, subscriptions and earnings"}</summary>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <div className="grid content-start gap-3">
          {own.map(row=><div className="grid gap-2" key={row.id}>
            <p className="break-all">{row.title||row.id} · €{row.price_eur}</p>
            <button disabled={busy} className={button} onClick={()=>preview(row.id,null)}>{ru?"Проверить инструкции":"Review instructions"}</button>
            {detail?.id===row.id&&!detail.publication&&<>
              {instructions(detail.steps)}
              <button className={button} disabled={busy} onClick={()=>{
                const title=row.published?null:window.prompt(ru?"Название для всех. Инструкции будут доступны вошедшим пользователям.":"Public title. Signed-in users can read instructions.",row.title||"");
                if(!row.published&&!title)return;
                void act(()=>post("recipes/"+row.id+"/publication",{public:!row.published,title}));
              }}>{row.published?(ru?"Снять с витрины":"Unpublish"):(ru?"В каталог":"List publicly")}</button>
            </>}
          </div>)}
        </div>
        <div className="grid content-start gap-3">
          {subs.map(s=><div className="break-all" key={s.id}>
            <p>{s.recipe_id} · {s.status} · {s.used_acp}/{s.cap_acp} ACP</p>
            {s.pause_reason&&s.status==="paused"&&<p>{reasons[s.pause_reason]}</p>}
            {s.status==="active"&&<><p>{new Date(s.next_at).toLocaleString(lang)} · {ru?"Осталось":"Remaining"} {s.remaining}</p>
            <button className={button} disabled={busy} onClick={()=>void act(()=>apiFetch(root+"subscriptions/"+s.id,{method:"DELETE"}))}>{ru?"Отменить подписку":"Cancel subscription"}</button></>}
          </div>)}
        </div>
        {income&&<div><h3 className="text-lg font-semibold">{ru?"Получено":"Received"} · {Number(income.total_acp).toFixed(2)} ACP</h3>
          {income.lines.map(x=><p key={x.role}>{x.role} · {Number(x.acp).toFixed(2)} ACP · × {x.payments}</p>)}
        </div>}
      </div>
    </details>}
  </section>;
}
