"use client";

import Link from "next/link";
import {useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {estimate} from "../network/intent";

export default function Calculator(){
  const {lang}=useLanguage();
  const t=(ru:string,en:string)=>lang==="ru"?ru:en;
  const [values,set]=useState(["150","8","30","0.30","0","0"]);
  const labels=[t("Средняя мощность из розетки, Вт","Average wall power, W"),
    t("Часов онлайн в сутки","Hours online per day"),t("Дней","Days"),
    t("Электричество, €/кВт·ч","Electricity, €/kWh"),
    t("Доля оплаченных часов, %","Paid share of online hours, %"),
    t("Выплата за оплаченный час, €","Payout per paid hour, €")];
  const [w,h,d,r,u,p]=values.map(v=>v===""?NaN:Number(v));
  const result=estimate(w,h,d,r,u,p);
  const euro=new Intl.NumberFormat(lang,{style:"currency",currency:"EUR"});
  return <main className="mx-auto max-w-3xl space-y-6 p-6">
    <Link href="/network" className="underline">← ANCAP Compute</Link>
    <h1 className="text-3xl font-semibold">{t("Затраты и выплаты за период","Provider costs and payouts")}</h1>
    <p>{t("Введите свои допущения. Спрос и ставка неизвестны. Электричество учитывается за всё время онлайн. Износ и налоги не включены.",
    "Enter your assumptions. Demand and rates are unknown. Power costs cover all online hours. Taxes and depreciation are excluded.")}</p>
    <div className="grid gap-4 sm:grid-cols-2">{labels.map((label,i)=><label key={i}>{label}
      <input type="number" min="0" max={[undefined,24,31,undefined,100,undefined][i]} step={i===2?1:"any"}
        className="mt-1 block w-full rounded-xl border bg-[var(--card)] p-3" value={values[i]}
        onChange={e=>set(values.map((v,j)=>i===j?e.target.value:v))}/>
    </label>)}</div>
    <section aria-live="polite" className="space-y-2 rounded-xl border p-5">
      {result?<>
        <p>{t("Расход энергии","Energy")} · {result.energy.toFixed(2)} kWh</p>
        <p>{t("Электричество","Power cost")} · {euro.format(result.cost)}</p>
        <p>{t("Выплаты","Payouts")} · {euro.format(result.gross)}</p>
        <p className="text-xl font-semibold">{t("После электричества","After power costs")} · {euro.format(result.net)}</p>
      </>:t("Проверьте значения, часы (0–24), дни (0–31) и долю (0–100%).","Check inputs, hours (0–24), days (0–31) and share (0–100%).")}
    </section>
    <Link className="inline-block rounded-xl bg-emerald-400 p-3 font-semibold text-slate-950" href="/connect-earn">{t("Подключить устройство","Connect a device")}</Link>
  </main>;
}
