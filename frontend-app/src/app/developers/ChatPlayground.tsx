"use client";
import {useState} from "react";
import {useLanguage} from "@/components/LanguageProvider";
import {apiFetch} from "@/lib/api";
import {trackEvent} from "@/lib/analytics";
import {chatBody} from "@/lib/startTools";

export function ChatPlayground(){
  const {lang}=useLanguage();
  const ru=lang==="ru";
  const [text,setText]=useState("Explain an API in one sentence.");
  const [result,setResult]=useState("");
  const [busy,setBusy]=useState(false);
  const body=chatBody(text,lang);
  async function run(){
    if(!body||busy)return;
    setBusy(true);setResult("");
    try{
      const data=await apiFetch("/chat/completions",{method:"POST",body:JSON.stringify(body)});
      const reply=data?.choices?.[0]?.message?.content;
      if(typeof reply!=="string"||!reply.trim())throw Error();
      setResult(reply);
      trackEvent("developer_chat_success");
    }catch{setResult(ru?"Запрос не выполнен. Проверьте доступность и лимиты.":"Request failed. Check availability and quota.");}
    finally{setBusy(false);}
  }
  return <section className="my-6 space-y-4 rounded-2xl border border-[var(--border)] p-6">
    <h2 className="text-xl font-semibold">POST /chat/completions</h2>
    <p>{ru?"Используйте только открытый текст. Действуют лимиты чата.":"Use public text only. Chat limits apply."}</p>
    <textarea aria-label="Prompt" value={text} maxLength={2000} disabled={busy}
      onChange={e=>{setText(e.target.value);setResult("");}}
      className="w-full rounded-xl border bg-[var(--bg)] p-3"/>
    {body&&<pre className="overflow-auto rounded-xl bg-slate-950 p-4 text-slate-100">{JSON.stringify(body,null,2)}</pre>}
    <button type="button" className="rounded-full bg-emerald-400 px-5 py-2 font-semibold text-slate-950 disabled:opacity-50"
      disabled={!body||busy} onClick={run}>{busy?"…":ru?"Отправить запрос":"Run request"}</button>
    <p role="status" className="whitespace-pre-wrap break-words">{result}</p>
  </section>;
}
