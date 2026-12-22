"use client";

import {useEffect,useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";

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

export function WorkflowMarket({signed,revision,changed}:{signed:boolean;revision:number;changed:()=>void}){
  const {lang}=useLanguage();
  const ru=lang==="ru";
  const reasons:Record<string,string>=ru?{compute:"Узел Compute недоступен или цена изменилась",price:"Изменилась цена",balance:"Недостаточно ACP",provider:"Проверьте доступность и лимиты ИИ",unpublished:"Публикация снята",previous_order:"Спор или возврат"}:{compute:"Compute node unavailable or price changed",price:"Price changed",balance:"Insufficient ACP",provider:"Check provider availability and limits",unpublished:"Publication withdrawn",previous_order:"Refund or dispute"};
  const [offset,page]=useState(0);
  const [items,setItems]=useState<Item[]>([]);
  const [own,setOwn]=useState<Own[]>([]);
  const [subs,setSubs]=useState<Schedule[]>([]);
  const [network,setNetwork]=useState<NetworkIncome|null>(null);
  const [income,setIncome]=useState<Income|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  const [input,setInput]=useState("");
  const [detail,show]=useState<{pair:boolean;models:string[];id:string;publication:string|null;steps:Step[]}|null>(null);
  const [tail,setTail]=useState<Tail|null>(null);
  const [runs,setRuns]=useState(2);
  const [interval,setIntervalHours]=useState(24);
  useEffect(()=>{
    const controller=new AbortController();
    const get=(path:string)=>apiFetch(root+path,{cache:"no-store",signal:controller.signal});
    const fail=()=>{if(!controller.signal.aborted)setError(true)};
    setError(false);
    get("market?limit=7&offset="+offset).then(rows=>{if(!controller.signal.aborted&&Array.isArray(rows))setItems(rows)}).catch(fail);
    get("network-income").then(data=>{if(!controller.signal.aborted&&data?.turnover_acp!=null)setNetwork(data)}).catch(()=>{});
    if(!signed){setIncome(null);setOwn([]);setSubs([]);show(null);setInput("");}
    if(signed)Promise.all([get("my-recipes"),get("subscriptions"),get("earnings")]).then(([recipes,schedules,wallet])=>{
      if(controller.signal.aborted)return;
      if(Array.isArray(recipes))setOwn(recipes);
      if(Array.isArray(schedules))setSubs(schedules);
      if(Array.isArray(wallet?.lines))setIncome(wallet);
    }).catch(fail);
    const timer=window.setInterval(()=>{
      if(document.hidden)return;
      get("market?limit=7&offset="+offset).then(rows=>{if(!controller.signal.aborted&&Array.isArray(rows))setItems(rows)}).catch(fail);
      if(signed)get("earnings").then(wallet=>{if(!controller.signal.aborted&&Array.isArray(wallet?.lines))setIncome(wallet)}).catch(fail);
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
      setInput("");setTail(null);show({id,publication,steps:data.steps,pair:!!data.automatic_pair,models:data.route_models||[]});
    },false);
  }
  function instructions(steps:Step[]){
    return <ol className="grid gap-2 text-sm">{steps.map((s,i)=><li className="break-all" key={i}>{i+1}. {s.instruction}<br/>{s.offer_id}{s.fallback_id&&" / "+s.fallback_id}</li>)}</ol>
  }
  function purchase(item:Item,steps:Step[],automatic:boolean){
    const perRun=(Number(item.total_acp)+Number(tail?.charge_acp||0)).toFixed(2);
    const compute=tail?{node_id:tail.node_id,backup_id:tail.backup_id,charge_acp:tail.charge_acp,operation:"stats",consent_public:true}:undefined;
    const limit=(Number(perRun)*runs).toFixed(2);
    const question=automatic?
      (ru?"Подписка без продления. Первый запуск через ":"No renewal. First run in ")+interval+" h · "+runs+" × "+perRun+" ACP = "+limit+" ACP":
      (ru?"Зарезервировать ":"Reserve ")+perRun+" ACP";
    const route=automatic&&detail?.pair?(ru?" · В каждом запуске доступны Qwen 2.5 3B и резерв 1.5B с той же ценой":" · Each run can use Qwen 2.5 3B or the 1.5B backup at the same price"):detail?.models.length ? " · "+detail.models.join(ru?" → при сбое ":" → on failure "):"";
    if(!window.confirm(question+route+(compute?(ru?" · Разрешаю передавать публичный итог каждого запуска выбранным узлам Compute.":" · I consent to sending each public final result to the selected Compute nodes."):"")+(ru?" · Внешние поставщики получат инструкции и результаты по схеме Workflow. Автовыплата через 48 ч без спора.":" · External providers receive workflow inputs and outputs. Automatic payment after 48h without dispute.")))return;
    void act(async()=>{
      if(automatic){
        await post("recipes/"+item.id+"/subscriptions",{request_id:crypto.randomUUID(),publication:item.publication,interval_hours:interval,runs,per_run:perRun,cap_acp:limit,compute,confirm_external_review_48h:true});
      }else{
        const q=await post("quotes",{request_id:crypto.randomUUID(),offer_ids:steps.map(s=>s.offer_id)});
        if(q.status!=="current")throw Error();
        await post("quotes/"+q.id+"/workflow",{steps,mode:item.mode,recipe_id:item.id,...(item.input_label?{input_text:input.trim()}:{}),confirmed_acp:perRun,compute,confirm_external_review_48h:true});
      }
    });
  }
  return <section className="mt-6 grid gap-4">
    <details className={panel}>
      <summary className="cursor-pointer font-semibold">
        {ru?"Ответ клиенту: дата доставки неизвестна":"Customer reply: delivery date unknown"}
      </summary>
      <p className="mt-2 text-sm text-[var(--text-muted)]">
        {ru?"Готовый шаблон без ИИ, отправки и списания ACP.":"Ready-to-copy template. No AI, messaging, or ACP charge."}
      </p>
      <label className="mt-3 grid gap-2 text-sm">
        {ru?"Скопируйте ответ":"Copy this reply"}
        <textarea readOnly rows={3} className={field+" w-full"} value={ru
          ?"Здравствуйте! Дата доставки пока не подтверждена. Подскажите, пожалуйста, город доставки."
          :"Hello! The delivery date hasn’t been confirmed yet. Could you please tell us the delivery city?"} />
      </label>
    </details>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">{ru?"Платные Workflow":"Paid workflows"}</h2>
      <button className={button} disabled={busy} onClick={changed}>{ru?"Обновить витрину":"Refresh marketplace"}</button>
    </div>
    {network&&<div className={panel+" text-sm"}><h3 className="font-semibold">{ru?"Расчёты сети Compute":"Compute network settlement"}</h3>
      <p>{ru?"Оборот":"Turnover"} {network.turnover_acp} ACP · {ru?"Выплаты":"Payouts"} {network.payout_acp} ACP · {ru?"Комиссия":"Fees"} {network.fee_acp} ACP</p>
      <p>{ru?"Оплачено":"Paid"} {network.paid_orders} · {ru?"Возвраты":"Refunds"} {network.refunded_orders}</p></div>}
    {error&&<p role="alert">{ru?"Не удалось обновить данные или подтвердить условия. Проверьте заказы перед повтором.":"Could not confirm terms or refresh data. Check orders before retrying."}</p>}
    {items.length>0&&<p className="text-sm">{ru?"Рейтинг показывает долю оплаченных заказов среди завершённых. В скобках указаны оплаченные и общее число заказов.":"Ratings show the share of settled orders that were paid, with paid and total counts."}</p>}
    {!items.length&&<p className="text-sm">{ru?"Нет опубликованных шаблонов":"No published recipes"}</p>}
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {items.slice(0,6).map(item=><div key={item.id} className={panel+" grid content-start gap-3 text-sm"}>
        <h3 className="break-words text-lg font-semibold">{item.title}</h3>
        {item.input_label&&<p className="text-[var(--text-muted)]">{ru?item.input_label:"Bring your own text · up to 1,200 characters"}</p>}
        {item.reserve_active?<p className="font-medium text-amber-500">{ru?"Работает резерв · сервер ANCAP":"Server backup active"}</p>:item.backup_model?<p className="font-medium text-emerald-500">{ru?"Резерв":"Fallback"} · {item.backup_model}</p>:null}
        <p>{item.mode} · {item.steps} {ru?"шагов":"steps"}</p>
        <p>{ru?"Автор":"Author"} · {rating(item.author)} · €{item.author_eur}</p>
        {item.providers.map((p,i)=><p key={i}>{i+1}. {p.model} · {rating(p)}</p>)}
        <p className="text-lg font-semibold">{item.available?"€"+(Number(item.total_acp)/100).toFixed(2)+" · "+item.total_acp+" ACP":ru?"Временно недоступно":"Unavailable"}</p>
        {signed&&<button className={button} disabled={busy} onClick={()=>preview(item.id,item.publication)}>{ru?"Посмотреть шаги":"Inspect steps"}</button>}
        {detail?.publication===item.publication&&detail&&<>
          {instructions(detail.steps)}
          {!!detail.models.length&&<p>{detail.models.join(ru?" → при сбое ":" → on failure ")}</p>}
          {item.available&&!own.some(o=>o.id===item.id)&&<>
            {item.input_label&&<label className="grid gap-2">
              {ru?"Исходный текст без личных и секретных данных":"Source text without private or secret data"}
              <textarea rows={5} maxLength={1200} className={field+" w-full"} value={input} onChange={event=>setInput(event.target.value)} />
              <span className="text-right text-xs">{input.length} / 1200</span>
            </label>}
            <button disabled={busy} className={button} onClick={()=>void act(async()=>{
              const offer=await apiFetch("/compute/match?bundle=true&operation=stats&max_eur=10",{cache:"no-store"});
              if(!offer?.node_id)throw Error();
              setTail(offer);
            },false)}>{ru?"Подобрать Compute для статистики текста":"Add Compute text statistics"}</button>
            {tail&&<p className="break-all">Compute + {tail.charge_acp} ACP · {tail.node_id}{tail.backup_id&&" / "+tail.backup_id} <button className={button} onClick={()=>setTail(null)}>{ru?"Убрать":"Remove"}</button></p>}
            {tail&&<p>{ru?"Только публичные результаты. Узел должен повторно выставить предложение перед следующим запуском.":"Public results only. The node must renew its offer before the next run."}</p>}
            <button disabled={busy||!!item.input_label&&!input.trim()} className={button} onClick={()=>purchase(item,detail.steps,false)}>{ru?"Разовый запуск":"Run once"}</button>
            {!item.input_label&&<>
            <label>{ru?"Период":"Interval"} <select className={field} disabled={busy} value={interval} onChange={e=>setIntervalHours(Number(e.target.value))}><option value={1}>{ru?"Каждый час":"Hourly"}</option><option value={24}>{ru?"Ежедневно":"Daily"}</option><option value={168}>{ru?"Еженедельно":"Weekly"}</option></select></label>
            <p>{ru?"Предложения ИИ действуют 24 ч. Без продления поставщиком подписка приостановится. Предыдущий заказ должен быть оплачен.":"AI offers expire after 24h. Schedules pause without provider renewal and wait for previous settlement."}</p>
            <label>{ru?"Запусков":"Runs"} <input className={field+" w-20"} type="number" min={1} max={30} value={runs} onChange={e=>setRuns(Number(e.target.value))}/></label>
            <button className={button} disabled={busy||!Number.isInteger(runs)||runs<1||runs>30} onClick={()=>purchase(item,detail.steps,true)}>{ru?"Подписаться, лимит":"Subscribe, cap"} {((Number(item.total_acp)+Number(tail?.charge_acp||0))*runs).toFixed(2)} ACP</button>
          </>}
            </>}
        </>}
      </div>)}
    </div>
    {(offset>0||items.length>6)&&<div><button className={button} disabled={!offset||busy} onClick={()=>page(offset-6)}>←</button><button className={button} disabled={items.length<7||busy} onClick={()=>page(offset+6)}>→</button></div>}
    {signed&&income?.sales&&<SalesPanel data={income.sales} ru={ru} />}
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


function SalesPanel({data,ru}:{data:Sales;ru:boolean}){
  const money=(value:string)=>Number(value).toFixed(2)+" ACP";
  const cards=[
    [ru?"Доход за 30 дней":"30-day earnings",money(data.last_30d)],
    [ru?"Оплачено запусков":"Paid runs",data.paid],
    [ru?"Покупатели":"Buyers",data.buyers],
    [ru?"Повторные покупки":"Repeat sales",data.repeat+" · "+(data.paid?Math.round(100*data.repeat/data.paid):0)+"%"]
  ];
  return <section className={panel+" grid gap-4"}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-lg font-semibold">{ru?"Мои продажи Workflow":"My workflow sales"}</h3>
      <span className="text-xs text-[var(--text-muted)]">{ru?"Обновление каждую минуту":"Updates every minute"}</span>
    </div>
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {cards.map(([label,value])=><div key={label} className="rounded-xl bg-[var(--bg)] p-3">
        <dt className="text-xs text-[var(--text-muted)]">{label}</dt>
        <dd className="mt-1 break-words text-xl font-semibold tabular-nums">{value}</dd>
      </div>)}
    </dl>
    <p className="text-sm">{ru?"Доход за всё время":"All-time earnings"} · {money(data.earned)}</p>
    {data.recipes.map((row,i)=><div className="flex flex-wrap justify-between gap-2 border-t border-[var(--border)] pt-3 text-sm" key={i}>
      <strong>{row.title}</strong><span>{row.paid} {ru?"продаж":"sales"} · {row.repeat} {ru?"повторных":"repeat"} · {money(row.earned)}</span>
    </div>)}
    <p className="text-xs text-[var(--text-muted)]">{ru?"Повтором считается каждая следующая оплаченная покупка того же Workflow тем же покупателем. Учтены ваши выплаты по заказам. Исключено проверочных заказов":"Each later paid purchase by the same buyer of the same workflow counts as a repeat. Only your payouts are included. Test orders excluded"} · {data.internal}</p>
  </section>;
}
