"use client";

import {Offer} from "./Offer";
import Link from "next/link";
import {useEffect, useState} from "react";
import {useAuth} from "@/components/AuthProvider";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";

type Report = {
  as_of: string;
  shards?:{runs:number;steps_per_second:number|null;mean_first_step_ms:number|null};
  capacity: {phones:number; vram_mb:number|null; vram_reporting_nodes:number; online:number; idle:number; cpu_threads:number; gpus:number; free_ram_mb:number; models:string[]};
  orders: {paid:number; customers:number; provider_acp:string; fees_acp:string; refunded:number; failed:number; paid_pct:number|null};
  verified_samples:number;
  grants: {budget_acp:string; funded_acp:string; paid_acp:string};
  catalog: {model:string; layers:number; ram_mb:number}[];
};

function Metrics({rows}:{rows:[string,string|number][]}) {
  return <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
    {rows.map(([name,value])=><div key={name} className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      <dt className="text-sm opacity-75">{name}</dt>
      <dd className="mt-2 break-words text-2xl font-semibold tabular-nums">{value}</dd>
    </div>)}
  </dl>;
}

function MyCompute(){
  const {lang}=useLanguage();
  const ru=lang==="ru";
  const [offers,setOffers]=useState<{offers:Record<string,number>;min_eur:Record<string,string>}|null>(null);
  const [nodes,setNodes]=useState<{name:string;paid:number;refunded:number;failed:number;paid_pct:number}[]>([]);
  const [error,setError]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    const options={signal:controller.signal,cache:"no-store" as const};
    Promise.all([apiFetch("/compute/network",options),apiFetch("/compute/network/reliability",options)])
      .then(([market,rows])=>{if(!controller.signal.aborted){setOffers(market);setNodes(rows);}})
      .catch(()=>{if(!controller.signal.aborted)setError(true);});
    return ()=>controller.abort();
  },[]);
  return <section className="space-y-3">
    <h2 className="text-xl font-semibold">{ru?"Предложения при открытии страницы":"Offers at page load"}</h2>
    {error&&<p role="alert">{ru?"Не удалось получить данные":"Could not load data"}</p>}
    {offers&&Object.entries(offers.offers).map(([name,count])=>
      <Offer key={name} name={name} count={count} ru={ru} price={offers.min_eur[name]}/>)}
    {offers&&!Object.keys(offers.offers).length&&<p>{ru?"Нет доступных предложений":"No offers available"}</p>}
    {nodes.length>0&&<h2 className="text-xl font-semibold">{ru?"Мои узлы · оплачено / возвраты / ошибки":"My nodes · paid / refunded / failed"}</h2>}
    {nodes.map((node,index)=><p key={index}>{node.name} · {node.paid} / {node.refunded} / {node.failed} · {node.paid_pct}% {ru?"оплачено":"paid"}</p>)}
  </section>;
}

export default function NetworkPage(){
  const {isAuthenticated}=useAuth();
  const {lang}=useLanguage();
  const t=(ru:string,en:string)=>lang==="ru"?ru:en;
  const [data,setData]=useState<Report|null>(null);
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    let fetching=false;
    async function refresh(){
      if(fetching||document.hidden)return;
      fetching=true;
      try{
        const result=await apiFetch("/compute/network-public/report",{signal:controller.signal,cache:"no-store"});
        if(!result?.capacity||!result.orders||!result.grants||!Array.isArray(result.catalog))throw Error();
        if(!controller.signal.aborted){setData(result);setFailed(false);}
      }catch{if(!controller.signal.aborted)setFailed(true);}
      finally{fetching=false;}
    }
    void refresh();
    const timer=setInterval(refresh,30000);
    document.addEventListener("visibilitychange",refresh);
    return ()=>{controller.abort();clearInterval(timer);document.removeEventListener("visibilitychange",refresh);};
  },[]);
  const c=data?.capacity,o=data?.orders,g=data?.grants;
  return <main className="mx-auto max-w-5xl space-y-5 px-5 py-10">
    <nav className="flex flex-wrap gap-5 underline">
      <Link href="/network">ANCAP Compute</Link>
      <Link href="/compute/grants">{t("Гранты","Grants")}</Link>
      <Link href="/earn-calculator">{t("Расчёт затрат","Cost calculator")}</Link>
      <Link href="/connect-earn">{t("Подключить устройство","Join")}</Link>
      <Link href="/ai/models">{t("Маркетплейс","Marketplace")}</Link>
    </nav>
    <h1 className="text-3xl font-semibold">{t("Вычислительная сеть","Compute network")}</h1>
    {failed?<p role="alert">{t("Обновить данные не удалось. Проверьте время снимка.","Refresh failed. Check snapshot time.")}</p>:!data?<p role="status">…</p>:null}
    {data&&c&&o&&g&&<>
      <p>{new Date(data.as_of).toLocaleString(lang)} · {t("Онлайн за 90 с. Ресурсы свободных проверенных узлов.","Online within 90s. Capacity of idle benchmarked nodes.")}</p>
      <p>{t("Свободно узлов","Idle nodes")} · {c.idle} / {c.online}</p>
      <progress className="w-full accent-emerald-500" aria-label={t("Свободные узлы","Idle nodes")} max={Math.max(1,c.online)} value={c.idle}/>
      <Metrics rows={[[t("Онлайн","Online"),c.online],[t("Свободны","Idle"),c.idle],["CPU threads",c.cpu_threads],["GPU",c.gpus],
        [t("Телефоны онлайн","Phones online"),c.phones],
        ["VRAM · "+c.vram_reporting_nodes+" "+t("узл.","nodes"),c.vram_mb==null?"—":c.vram_mb+" MB"],["RAM",c.free_ram_mb+" MB"],[t("Проверено тестов без выплат","Verified unpaid samples"),data.verified_samples]]}/>
      {data.shards&&<>
        <h2 className="text-xl font-semibold">{t("Распределённые ответы · этот процесс API за 5 минут","Sharded replies · this API process over 5 minutes")}</h2>
        <Metrics rows={[[t("Ответы","Replies"),data.shards.runs],[t("Шагов в секунду","Steps per second"),data.shards.steps_per_second??"—"],[t("Первый шаг в среднем, мс","Mean first step, ms"),data.shards.mean_first_step_ms??"—"]]}/>
      </>}
      <h2 className="text-xl font-semibold">{t("Прямые заказы за всё время","All-time direct orders")}</h2>
      <Metrics rows={[[t("Оплачено","Paid"),o.paid],[t("Покупатели","Paying buyers"),o.customers],[t("Возвраты","Refunded"),o.refunded],[t("Ошибки","Failed"),o.failed],[t("Доля оплат среди завершённых","Paid share of terminal orders"),o.paid_pct==null?"—":o.paid_pct+"%"],[t("Поставщикам","Provider payouts"),o.provider_acp+" ACP"],[t("Комиссии","Platform fees"),o.fees_acp+" ACP"]]}/>
      <h2 className="text-xl font-semibold" id="grants">{t("Гранты · общие суммы","Grants · totals")}</h2>
      <Metrics rows={[[t("Бюджет","Budget"),g.budget_acp+" ACP"],[t("Профинансировано","Funded"),g.funded_acp+" ACP"],[t("Выплачено","Paid"),g.paid_acp+" ACP"]]}/>
      <h2 className="text-xl font-semibold">{t("Совместимые модели","Supported models")}</h2>
      <p>{t("На свободных узлах","Reported by idle nodes")} · {c.models.join(", ")||"—"}</p>
      {data.catalog.map(m=><p key={m.model}>{m.model} · {m.layers} {t("слоёв","layers")} · {t("Оценка RAM","RAM estimate")} {m.ram_mb} MB</p>)}
    </>}
    {isAuthenticated?<MyCompute />:<Link className="inline-block rounded-xl bg-emerald-400 px-4 py-2 font-semibold text-slate-950" href="/login?next=%2Fnetwork">{t("Войти для подбора узла","Sign in to find a node")}</Link>}
  </main>;
}
