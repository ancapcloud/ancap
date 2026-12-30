"use client";
import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";
import {offerHref,readSharedOffer} from "./sharedOffer";
import {sharedOfferCopy} from "./sharedOfferCopy";

export function ShareOffer({id}:{id:string}){
  const {lang}=useLanguage(),t=sharedOfferCopy[lang];
  const [state,setState]=useState<"idle"|"loading"|"ready"|"unavailable">("idle");
  const [copied,setCopied]=useState(false);
  const controller=useRef<AbortController|null>(null);
  const href=offerHref(id);
  useEffect(()=>()=>{controller.current?.abort();},[]);
  if(!href) return null;
  async function check(){
    controller.current?.abort();
    const next=new AbortController();controller.current=next;
    setState("loading");setCopied(false);
    const timer=window.setTimeout(()=>{if(!next.signal.aborted){next.abort();setState("unavailable");}},15000);
    try {
      const offer=await apiFetch("/ai-models/offers/"+id,{cache:"no-store",signal:next.signal});
      if(!next.signal.aborted)setState(readSharedOffer(offer,id)?"ready":"unavailable");
    }catch{if(!next.signal.aborted)setState("unavailable");}
    finally{window.clearTimeout(timer);}
  }
  return <div className="grid gap-2 text-sm">
    <button type="button" className="rounded-xl border px-3 py-2" disabled={state==="loading"} onClick={()=>void check()}>{t.share}</button>
    {state==="unavailable" && <p role="status">{t.unavailable}</p>}
    {state==="ready" && <>
      <p>{t.linkHint}</p>
      <Link href={href} className="underline">{t.open}</Link>
      <input aria-label={t.open} readOnly value={typeof window!=="undefined"?window.location.origin+href:href} className="w-full rounded-xl border p-2"/>
      <button type="button" className="rounded-xl border px-3 py-2" onClick={()=>{void navigator.clipboard?.writeText(window.location.origin+href).then(()=>setCopied(true)).catch(()=>{});}}>{copied?t.copied:t.copy}</button>
    </>}
  </div>;
}
