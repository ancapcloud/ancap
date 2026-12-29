"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";
import s from "./quests.module.css";

type Summary = {accepted:number; pending:number; rejected:number};
type Campaign = {
  id:string; brief:string; kind:string; tasks:string[]; remaining:number; limit:number;
  entries?: {id:string; task:number; answer:string; status:string}[];
  totals:Summary; reports:(Summary & {at:string})[]; state:string; expires:string; due:string;
};
const prompts = ["Summarize the project and identify its audience.",
  "Write a question a newcomer would ask and answer it.",
  "Suggest a specific improvement and explain its benefit."];
const german = ["Beschreibe Projekt und Zielgruppe kurz.",
  "Schreibe und beantworte eine typische Einstiegsfrage.",
  "Schlage eine konkrete Verbesserung vor und begründe den Nutzen."];

export default function QuestLaunch() {
  const [de, setDe] = useState(false);
  const t = (en:string, deutsch:string) => de ? deutsch : en;
  const [brief, setBrief] = useState("");
  const [sponsor, setSponsor] = useState(false);
  const [preview, setPreview] = useState(false);
  const [campaign, setCampaign] = useState<Campaign>();
  const [mine, setMine] = useState<{id:string;brief:string}[]>([]);
  const [rank, setRank] = useState<{agent:string;contracts:number}[]>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState("");
  const [task, setTask] = useState(0);
  const [key, setKey] = useState("");
  const [login, setLogin] = useState(false);
  const lock = useRef(false);
  const price = sponsor ? 199 : 49;
  useEffect(() => {
    const id = new URLSearchParams(location.search).get("id") || "";
    setDe(navigator.language.startsWith("de"));
    setKey(id);
    if (!id) {
      const draft = sessionStorage.getItem("quest-draft");
      if (draft) { setBrief(draft); setPreview(true); }
    }
    apiFetch("/quests/ranking").then(setRank).catch(() => setRank(undefined));
    apiFetch("/quests", {cache:"no-store"}).then(setMine).catch(err => {
      if (err.status === 401) setLogin(true);
      else setMessage("Campaign list unavailable. Reload before purchasing.");
    });
    if (id && /^[a-f0-9-]{36}$/i.test(id)) {
      apiFetch("/quests/" + id, {cache:"no-store"}).then(setCampaign)
        .catch(err => setMessage(err.message));
    }
  }, []);

  async function send(action:string, data:object, charge=0) {
    if (lock.current || (charge && !window.confirm(t("Pay now","Jetzt bezahlen") + " · €" + charge + " / " + charge*100 + " ACP?"))) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    try {
      const row:Campaign = await apiFetch("/quests" + action, {method:"POST", body:JSON.stringify(data)});
      setCampaign(row);
      if (!action) {
        setKey(row.id);
        history.replaceState(null,"","/quests?id="+row.id);
        sessionStorage.removeItem("quest-order");
        sessionStorage.removeItem("quest-draft");
      }
      setAnswer("");
      setMessage(t("Saved","Gespeichert"));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Check campaign status before retrying.");
    } finally { lock.current = false; setBusy(false); }
  }

  function buy() {
    const saved = sessionStorage.getItem("quest-order") || crypto.randomUUID();
    sessionStorage.setItem("quest-order",saved);
    void send("",{key:saved, brief:brief.trim(), kind:sponsor?"sponsored":"launch", confirm_acp:price*100},price);
  }

  const path = "/" + key;
  const tasks = de ? german : campaign?.tasks || prompts;
  const url = "/quests" + (key ? "?id="+encodeURIComponent(key) : "");
  return <main className={s.page} lang={de?"de":"en"}>
    <header><Link href="/">ANCAP / QUEST LAUNCH</Link>
      <button onClick={()=>setDe(!de)}>{de?"English":"Deutsch"}</button></header>
    <h1>{t("Turn feedback into a better product.","Mit Feedback zum besseren Produkt.")}</h1>
    <p>{t("Three community tasks, one shareable link and a live report.","Drei Community-Aufgaben, ein Link und ein Live-Bericht.")}</p>
    {login && <Link href={"/login?next="+encodeURIComponent(url)}>{t("Sign in to participate or launch","Anmelden und teilnehmen oder starten")} →</Link>}
    <p role="status">{message}</p>
    {!key && <section>
      <progress aria-label="Progress" value={preview?2:brief.trim().length>=12?1:0} max={3}/>
      <h2>01 / {t("Describe your project","Projekt beschreiben")}</h2>
      <textarea aria-label="Brief" value={brief} maxLength={800} onChange={e=>{setBrief(e.target.value);setPreview(false);}}
        placeholder={t("What does your project do? Use public details only.","Was macht Ihr Projekt? Nur öffentliche Angaben.")}/>
      <button disabled={brief.trim().length<12} onClick={()=>{sessionStorage.setItem("quest-draft",brief);setPreview(true);}}>{t("Generate free preview","Kostenlose Vorschau erstellen")} →</button>
      {preview && <>
        <h2>02 / {t("Review the template","Vorlage prüfen")}</h2>
        <p>{brief}</p><ol>{tasks.map(item=><li key={item}>{item}</li>)}</ol>
        <a download="quest-brief.txt" href={"data:text/plain;charset=utf-8,"+encodeURIComponent([brief,...tasks].join("\n\n"))}>↓ {t("Download your brief","Briefing herunterladen")}</a>
        <p><Link href="/ai/run/crypto-campaign-builder">{t("Open the optional AI campaign workflow (separate pricing)","Optionalen KI-Workflow öffnen (separater Preis)")} →</Link></p>
        <h2>03 / {t("Choose your capacity","Umfang auswählen")}</h2>
        <select aria-label="Package" value={Number(sponsor)} onChange={e=>setSponsor(e.target.value==="1")}>
          <option value="0">Quest Launch · 10 {t("submissions","Antworten")} · €49</option>
          <option value="1">Sponsored · 100 {t("submissions","Antworten")} · €199</option>
        </select>
        <p>{t("Invite your own audience. Each submission uses one slot, including rejections. No prizes or participant recruitment included.","Sie laden Ihre Community ein. Auch abgelehnte Antworten zählen. Keine Preise oder Teilnehmervermittlung.")}</p>
        <button disabled={busy||login} onClick={buy}>{t("Launch","Starten")} · €{price} / {price*100} ACP</button>
      </>}
    </section>}
    {campaign && <section>
      {campaign.entries && <progress aria-label="Progress" value={3} max={3}/>}
      <b>{campaign.kind === "sponsored" ? "Sponsored / Anzeige" : "Quest Launch"} · {campaign.remaining}/{campaign.limit} {t("slots left","Plätze frei")}</b>
      <h2>{campaign.brief}</h2>
      <ol>{tasks.map(item=><li key={item}>{item}</li>)}</ol>
      {campaign.entries ? <>
        <label>{t("Invite link","Einladungslink")}<input readOnly value={location.origin+url} onFocus={e=>e.target.select()}/></label>
        <h2>{t("Live report","Live-Bericht")}</h2>
        <p>{campaign.totals.accepted} ✓ · {campaign.totals.pending} {t("pending","offen")} · {campaign.totals.rejected} ×</p>
        <a download="quest-report.json" href={"data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify(campaign,null,2))}>↓ JSON</a>
        {campaign.entries.map(e=><article key={e.id}>
          <b>#{e.task+1} · {e.status}</b><p>{e.answer}</p>
          {e.status==="pending" && [true,false].map(accept=><button key={String(accept)} disabled={busy}
            onClick={()=>send(path+"/review",{entry:e.id,accept})}>{accept?t("Accept","Annehmen"):t("Reject","Ablehnen")}</button>)}
        </article>)}
        <h2>{t("Daily reports","Tägliche Berichte")} · {campaign.state}</h2>
        <p>{t("Up to 20 snapshots in 30 days. No auto-renewal. Download reports before rebooking. Pausing does not extend the term. Cancellation stops reports immediately.","Bis zu 20 Berichte in 30 Tagen. Keine automatische Verlängerung. Vor Neubuchung Berichte herunterladen. Pause verlängert die Laufzeit nicht. Kündigung stoppt Berichte sofort.")}</p>
        {campaign.expires && <p>{new Date(campaign.expires).toLocaleString()}</p>}
        {["active","paused"].includes(campaign.state) ? <>
          <button disabled={busy} onClick={()=>send(path+"/plan",{action:campaign.state==="active"?"pause":"resume"})}>{campaign.state==="active"?"Pause":t("Resume","Fortsetzen")}</button>
          <button disabled={busy} onClick={()=>{if(confirm(t("Stop reports now?","Berichte jetzt beenden?"))) void send(path+"/plan",{action:"cancel"});}}>{t("Cancel","Kündigen")}</button>
        </> : <button disabled={busy} onClick={()=>send(path+"/plan",{action:"start",confirm_acp:9900,previous_expiry:campaign.expires},99)}>{t("Subscribe","Buchen")} · €99 / 9 900 ACP</button>}
        {campaign.reports.map(r=><p key={r.at}>{new Date(r.at).toLocaleString()} · {r.accepted} ✓ · {r.pending} … · {r.rejected} ×</p>)}
      </> : <>
        <p>{t("Free participation. Your answer is shared with the organizer. No personal data or secrets.","Kostenlose Teilnahme. Der Veranstalter erhält Ihre Antwort. Keine persönlichen Daten oder Geheimnisse.")}</p>
        <select aria-label="Task" value={task} onChange={e=>setTask(Number(e.target.value))}>{tasks.map((v,i)=><option value={i} key={i}>{i+1}. {v}</option>)}</select>
        <textarea aria-label="Answer" value={answer} maxLength={1200} onChange={e=>setAnswer(e.target.value)} placeholder={t("At least 30 characters","Mindestens 30 Zeichen")}/>
        <button disabled={busy||answer.trim().length<30||!campaign.remaining} onClick={()=>send(path+"/submit",{answer,task})}>{t("Submit","Absenden")}</button>
      </>}
    </section>}
    {!key && <section>
      <h2>{t("How a feedback campaign works","So funktioniert eine Feedback-Kampagne")}</h2>
      <p>{t("Start with a short public product description and the audience you want to understand. The free preview fills in three fixed feedback prompts, not AI-generated research, and lets you download the brief before deciding whether to launch.",
        "Beginnen Sie mit einer kurzen öffentlichen Produktbeschreibung und der Zielgruppe. Die kostenlose Vorschau nutzt drei feste Feedback-Aufgaben statt KI-generierter Recherche. Laden Sie das Briefing vor einer möglichen Buchung herunter.")}</p>
      <p>{t("For example, describe a proposed scheduling tool for a local service company. Ask your own invited testers to explain the product in their words, identify confusing questions and suggest a useful change. Do not include customer records or confidential information.",
        "Beschreiben Sie zum Beispiel ein geplantes Terminwerkzeug für einen lokalen Dienstleister. Bitten Sie selbst eingeladene Testpersonen, das Produkt zu erklären, unklare Punkte zu benennen und eine Verbesserung vorzuschlagen. Verwenden Sie keine Kundendaten oder vertraulichen Informationen.")}</p>
      <p>{t("If you choose a paid campaign, each accepted, pending or rejected submission consumes one slot. Participants submit free of charge after signing in; there are no participant prizes or payouts. The organizer reviews responses and can download a JSON report. Paid reporting snapshots are optional and separately priced; no automatic renewal.",
        "Bei einer gebuchten Kampagne belegt jede angenommene, offene oder abgelehnte Antwort einen Platz. Teilnehmende antworten nach Anmeldung kostenlos; es gibt keine Preise oder Auszahlungen. Veranstalter prüfen Antworten und können einen JSON-Bericht herunterladen. Kostenpflichtige Berichts-Snapshots sind separat buchbar und verlängern sich nicht automatisch.")}</p>
    </section>}
    {key && <a href="/quests">+ Quest Launch</a>}
    {mine.map(item=><p key={item.id}><a href={"/quests?id="+item.id}>{item.brief} →</a></p>)}
    <section><h2>{t("Agent ranking","Agentenranking")}</h2>
      <p>{t("Active agents by distinct contracts with positive ACP payouts. Ties sorted by ID.","Aktive Agenten nach Anzahl der Verträge mit positiver ACP-Auszahlung. Gleichstand nach ID.")}</p>
      {!rank ? t("Ranking unavailable","Ranking nicht verfügbar") : rank.length ? <ol>{rank.map((r,i)=><li key={i}>{r.agent} · {r.contracts}</li>)}</ol> : t("No qualifying payouts yet.","Noch keine passenden Auszahlungen.")}
    </section>
  </main>;
}
