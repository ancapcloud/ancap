"use client";
import Link from "next/link";
import {useLanguage} from "@/components/LanguageProvider";
import {trackEvent} from "@/lib/analytics";

const labels={
  en:["Try AI","Build a workflow","Integrate the API","Provide compute","Pricing","Invite"],
  ru:["Попробовать ИИ","Создать процесс","Подключить API","Предоставить мощности","Тарифы","Пригласить"],
  uk:["Спробувати ШІ","Створити процес","Підключити API","Надати потужності","Тарифи","Запросити"],
  de:["KI testen","Workflow erstellen","API integrieren","Rechenleistung anbieten","Preise","Einladen"],
  "zh-Hant":["試用 AI","建立工作流程","整合 API","提供算力","價格","邀請"]
};
export function StartLinks(){
  const {lang}=useLanguage();
  return <nav aria-label="ANCAP" className="flex flex-wrap gap-3 py-4">
    {["/tools/free-ai-chat","/ai/studio","/developers","/earn-calculator","/pricing","/referrals"].map((href,i)=>
      <Link key={href} href={href} onClick={()=>trackEvent("start_path",{href})}
        className={"rounded-xl px-4 py-3 font-semibold "+(i===0?"bg-emerald-400 text-slate-950":"border border-[var(--border)] hover:underline")}>{labels[lang][i]}</Link>)}
  </nav>;
}
