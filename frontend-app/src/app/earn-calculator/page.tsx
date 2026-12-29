"use client";

import Link from "next/link";
import {useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {estimate} from "../network/intent";
import {calculatorForm, calculatorGuide} from "./guide";

export default function Calculator(){
  const {lang}=useLanguage();
  const guide=calculatorGuide[lang];
  const form=calculatorForm[lang];
  const [values,set]=useState(["150","8","30","0.30","0","0"]);
  const labels=form.labels;
  const [w,h,d,r,u,p]=values.map(v=>v===""?NaN:Number(v));
  const result=estimate(w,h,d,r,u,p);
  const euro=new Intl.NumberFormat(lang,{style:"currency",currency:"EUR"});
  const rateEuro=new Intl.NumberFormat(lang,{style:"currency",currency:"EUR",minimumFractionDigits:2,maximumFractionDigits:4});
  const decimal=new Intl.NumberFormat(lang,{maximumFractionDigits:4});
  return <main className="mx-auto max-w-3xl space-y-6 p-6">
    <Link href="/network" className="underline">← ANCAP Compute</Link>
    <h1 className="text-3xl font-semibold">{form.title}</h1>
    <p>{form.lead}</p>
    <div className="grid gap-4 sm:grid-cols-2">{labels.map((label,i)=><label key={i}>{label}
      <input type="number" min="0" max={[undefined,24,31,undefined,100,undefined][i]} step={i===2?1:"any"}
        className="mt-1 block w-full rounded-xl border bg-[var(--card)] p-3" value={values[i]}
        onChange={e=>set(values.map((v,j)=>i===j?e.target.value:v))}/>
    </label>)}</div>
    <section aria-live="polite" className="space-y-2 rounded-xl border p-5">
      {result?<>
        <p>{form.energy} · {result.energy.toFixed(2)} kWh</p>
        <p>{form.cost} · {euro.format(result.cost)}</p>
        <p>{guide.paidHours} · {decimal.format(result.paidHours)}</p>
        <p>{form.gross} · {euro.format(result.gross)}</p>
        <p>{guide.breakEven} · {result.breakEven===null ? (result.paidHours===0 ? guide.noPaidHours : "—") : rateEuro.format(result.breakEven)}</p>
        <p className="text-xl font-semibold">{form.net} · {euro.format(result.net)}</p>
      </>:form.error}
    </section>
    <section className="space-y-3 rounded-xl border p-5">
      <h2 className="text-xl font-semibold">{guide.heading}</h2>
      <p>{guide.measure}</p>
      <p>{guide.example}</p>
      <p>{guide.limits}</p>
    </section>
    <Link className="inline-block rounded-xl bg-emerald-400 p-3 font-semibold text-slate-950" href="/connect-earn">{form.connect}</Link>
  </main>;
}
