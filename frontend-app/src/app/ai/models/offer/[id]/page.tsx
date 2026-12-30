"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import {useParams} from "next/navigation";
import {Navigation} from "@/components/Navigation";
import {useAuth} from "@/components/AuthProvider";
import {useLanguage} from "@/components/LanguageProvider";
import {aiMarket} from "@/locales/aiMarket";
import {apiFetch} from "@/lib/api";
import {orderId} from "../../orderLink";
import {offerHref,readSharedOffer,sameSharedOffer,type SharedOffer} from "../../sharedOffer";
import {sharedOfferCopy} from "../../sharedOfferCopy";
import {DataScopeControl,type DataScope} from "../../DataScope";
import {Ask,PaidOrders} from "../../PaidOrders";
import {formatAcp} from "../../formatAcp";

export default function SharedOfferPage(){
  const {lang}=useLanguage(),t=sharedOfferCopy[lang],c=aiMarket[lang];
  const {user,isLoading}=useAuth();
  const id=orderId(useParams<{id:string}>()?.id);
  return <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
    <Navigation/>
    <main className="mx-auto max-w-3xl px-4 py-10">
      <Link href="/ai/models#catalog" className="underline">{t.catalog}</Link>
      <h1 className="my-4 text-3xl font-semibold">{t.title}</h1>
      <p className="text-sm text-[var(--text-muted)]">{t.description}</p>
      {!id?<p role="alert">{t.invalid}</p>:isLoading?<p role="status">{c.loading}</p>:
        <OfferView key={JSON.stringify([user?.id??null,id])} id={id} signed={!!user?.id}/>}
    </main>
  </div>;
}

function OfferView({id,signed}:{id:string;signed:boolean}){
  const {lang}=useLanguage(),t=sharedOfferCopy[lang],c=aiMarket[lang];
  const [scope,setScope]=useState<DataScope>("public");
  const [revision,setRevision]=useState(0),[orders,setOrders]=useState(0);
  const [result,setResult]=useState<{revision:number;offer:SharedOffer|null;buyer:SharedOffer|null}|null>(null);
  const current=result?.revision===revision?result:null;
  useEffect(()=>{
    const controller=new AbortController();
    const options={cache:"no-store" as const,signal:controller.signal};
    const url="/ai-models/offers/"+id;
    const fetchOffer=(path:string)=>apiFetch(path,options).then(v=>readSharedOffer(v,id)).catch(()=>null);
    const timer=window.setTimeout(()=>{controller.abort();setResult({revision,offer:null,buyer:null});},15000);
    Promise.all([fetchOffer(url),signed?fetchOffer(url+"/buyer"):Promise.resolve(null)])
      .then(([offer,buyer])=>{if(!controller.signal.aborted)setResult({revision,offer,buyer});})
      .finally(()=>window.clearTimeout(timer));
    return ()=>{window.clearTimeout(timer);controller.abort();};
  },[id,signed,revision]);
  const offer=current?.offer;
  return <section className="grid gap-4 mt-4">
    <DataScopeControl value={scope} change={setScope}/>
    <button className="w-fit rounded-xl border px-4 py-2" disabled={!current} onClick={()=>setRevision(n=>n+1)}>{t.refresh}</button>
    {!current?<p role="status">{c.loading}</p>:!offer?<p role="alert">{t.unavailable}</p>:
      <article className="rounded-2xl border border-[var(--border)] bg-[var(--card)] grid gap-3 p-5">
        <h2 className="break-all text-2xl font-semibold">{offer.model}</h2>
        <p>{t.ready} · {offer.runtime==="local"?c.runtimeLocal:c.runtimeHosted}</p>
        <p className="font-semibold text-2xl">€{offer.price_eur} · {formatAcp(offer.per_request.charge_acp)} ACP</p>
        <p>{c.fee}: {formatAcp(offer.per_request.fee_acp)} ACP · {c.share}: {formatAcp(offer.per_request.provider_acp)} ACP</p>
        <p>{c.checked}: {new Date(offer.checked_at).toLocaleString(lang)} · {offer.latency_ms} {c.ms}</p>
        {scope==="public" && (!signed?
          <Link className="underline" href={"/login?next="+encodeURIComponent(offerHref(id)!)}>{c.loginOrder}</Link>:
          sameSharedOffer(offer,current.buyer)?
          <Ask key={JSON.stringify([revision,offer.id,offer.price_eur,offer.per_request.charge_acp])} id={offer.id} model={offer.model} price={offer.price_eur} amount={offer.per_request.charge_acp} done={()=>setOrders(n=>n+1)}/>:
          <p role="status">{t.notBuyer}</p>)}
      </article>}
    {signed && <PaidOrders revision={orders}/>}
  </section>;
}
