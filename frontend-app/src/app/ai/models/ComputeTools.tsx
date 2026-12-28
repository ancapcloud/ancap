"use client";
import {useEffect,useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";
import {aiMarket} from "@/locales/aiMarket";

const words={
  en:["Word count","Text statistics","Word lengths","Balance","Lowest price","Reliability","New node","Attach verified Compute result","Send these values with the first prompt","Run two-node AI test","Public test vector only. No charges. Two opted-in owners required.","Test incomplete","Verified","Operation","Priority","Up to 2,000 public characters. The verified result is paid automatically."],
  ru:["Подсчёт слов","Статистика текста","Длины слов","Баланс","Минимальная цена","Надёжность","Новый узел","Добавить проверенный результат Compute","Передать эти данные с первым запросом","Запустить тест ИИ на двух узлах","Бесплатная проверка на открытых данных. Нужны два согласившихся владельца.","Тест не завершён","Проверено","Операция","Приоритет","До 2 000 символов открытого текста. Проверенный результат оплачивается автоматически."],
  uk:["Підрахунок слів","Статистика тексту","Довжини слів","Баланс","Мінімальна ціна","Надійність","Новий вузол","Додати результат Compute","Передати дані з першим запитом","Перевірити ШІ на двох вузлах","Безкоштовний тест на відкритих даних. Потрібна згода двох власників.","Тест не завершено","Перевірено","Операція","Пріоритет","До 2 000 символів відкритого тексту. Автоматична оплата після перевірки."],
  de:["Wortzählung","Textstatistik","Wortlängen","Ausgewogen","Niedrigster Preis","Zuverlässigkeit","Neuer Knoten","Compute-Ergebnis anhängen","Daten mit der ersten Anfrage senden","KI auf zwei Knoten testen","Kostenloser Test mit öffentlichen Daten und zwei teilnehmenden Anbietern.","Test unvollständig","Geprüft","Aufgabe","Priorität","Bis 2.000 öffentliche Zeichen. Automatische Zahlung nach Prüfung."],
  "zh-Hant":["詞頻","文字統計","詞長","平衡","最低價格","可靠度","新節點","附加已驗證的運算結果","與第一個請求一起傳送","雙節點 AI 測試","公開資料免費測試。需兩位節點擁有者同意。","測試未完成","已驗證","操作","優先","最多 2,000 個公開字元。驗證後自動付款。"]
};
export function useTools(){return words[useLanguage().lang];}
export const kinds=["count","stats","lengths","qwen"];
export const models:Record<string,string>={qwen:"Qwen 2.5 3B",coder:"Qwen 2.5 Coder 7B",local:"Local model"};
export function Operation({initial,disabled,onChange,extended=true,qwen=true,coder=true,local=false}:{initial?:string;coder?:boolean;qwen?:boolean;local?:boolean;disabled?:boolean;onChange?:(value:string)=>void;extended?:boolean}){
  const t=useTools();
  const {lang}=useLanguage();
  const label=(value:string)=>value==="local"?(lang==="ru"?"Любая локальная модель":lang==="de"?"Beliebiges lokales Modell":lang==="uk"?"Будь-яка локальна модель":lang==="zh-Hant"?"任意本機模型":"Any local model"):models[value]||t[kinds.indexOf(value)];
  return <label>{t[13]} <select defaultValue={initial} name="operation" className="rounded-lg border bg-[var(--bg)] p-2" disabled={disabled} onChange={e=>onChange?.(e.target.value)}>
    {[...kinds.slice(0,extended?3:1),...Object.keys(models).filter(key=>extended&&(key==="local"?local:key==="qwen"?qwen:coder))].map(value=><option key={value} value={value}>{label(value)}</option>)}
  </select></label>;
}
export type Rating={reliability?:number|null;completed?:number;refunded?:number};
export function Reliability({node}:{node:Rating}){
  const t=useTools();
  return <p className="text-sm">{t[5]} · {node.reliability==null?t[6]:node.reliability+"% · "+node.completed+"/"+((node.completed??0)+(node.refunded??0))}</p>;
}
type Row={id:string;status:string;operation:string;counts:Record<string,number>};
export function Attachment({id,change,disabled}:{id:string;change:(id:string)=>void;disabled:boolean}){
  const t=useTools(), {lang}=useLanguage();
  const [rows,set]=useState<Row[]|null>(null);
  const [error,fail]=useState(false);
  const row=rows?.find(r=>r.id===id);
  return <div className="grid gap-2">
    {!rows?<button className="text-left underline" type="button" disabled={disabled} onClick={async()=>{
      try{const res=await apiFetch("/compute/orders",{cache:"no-store"});set(res.items.filter((r:Row)=>r.status==="paid"&&r.counts));fail(false);}
      catch{fail(true);}
    }}>+ {t[7]}</button>:<label>{t[7]}
      <select className="w-full rounded-xl border bg-[var(--bg)] p-2" disabled={disabled} value={id} onChange={e=>change(e.target.value)}>
        <option value="">—</option>
        {rows.map(r=><option key={r.id} value={r.id}>{t[kinds.indexOf(r.operation)]} · {r.id.slice(0,8)}</option>)}
      </select>
    </label>}
    {error&&<span role="alert">{aiMarket[lang].error}</span>}
    {row&&<p className="break-all">{t[8]} · {JSON.stringify(row.counts)}</p>}
  </div>;
}
type Trial={id:string;status:string;result:number|null};
export function TrialPanel(){
  const t=useTools();
  const [trial,set]=useState<Trial|null>(null);
  const [busy,wait]=useState(false);
  const [error,fail]=useState(false);
  useEffect(()=>{
    if(trial?.status!=="running")return;
    const controller=new AbortController();
    const timer=window.setInterval(async()=>{
      try{
        const r=await apiFetch("/compute/trials/"+trial.id,{cache:"no-store",signal:controller.signal});
        if(!controller.signal.aborted){set(r);fail(false);}
      }catch{if(!controller.signal.aborted)fail(true);}
    },5000);
    return ()=>{controller.abort();window.clearInterval(timer);};
  },[trial]);
  return <div className="my-4 grid gap-2 text-sm">
    <p>{t[10]}</p>
    <button className="justify-self-start rounded-xl border px-3 py-2 disabled:opacity-50" disabled={busy||trial?.status==="running"} onClick={async()=>{
      wait(true);fail(false);set(null);
      try{set(await apiFetch("/compute/trials",{method:"POST"}));}catch{fail(true);}finally{wait(false);}
    }}>{t[9]}</button>
    <span role="status">{error?t[11]:trial?.status==="verified"?t[12]+" · ReLU · "+trial.result:trial?.status==="running"?"…":trial?t[11]:""}</span>
  </div>;
}
