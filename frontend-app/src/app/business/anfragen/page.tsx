"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { apiFetch } from "@/lib/api";

type Company = { id: string; name: string; user_role: string };
type Inquiry = {
  id: string; version: number; message: string; draft: string; created_at: string;
  approved_by: string | null;
  analysis: null | { category: string; urgency: string; summary: string; missing: string };
};
const input = "w-full rounded-xl border border-slate-300 bg-white p-3 text-slate-900";
const button = "rounded-xl bg-teal-800 px-4 py-2 font-semibold text-white disabled:opacity-50";
const panel = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm";

export default function BusinessInbox() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [org, setOrg] = useState("");
  const [notice, setNotice] = useState("Unternehmen werden geladen …");
  useEffect(() => {
    apiFetch("/organizations", { cache: "no-store" }).then((all: Company[]) => {
      const allowed = all.filter(c => ["owner", "admin"].includes(c.user_role));
      setCompanies(allowed);
      setOrg(allowed[0]?.id ?? "");
      setNotice(allowed.length ? "" : "Nur Inhaber und Administratoren haben Zugriff.");
    }).catch(() => setNotice("Bitte anmelden und die Seite erneut öffnen."));
  }, []);
  return <div className="min-h-screen bg-slate-50">
    <Navigation />
    <main lang="de" className="mx-auto max-w-6xl px-4 py-10 text-slate-900">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><Link href="/business" className="font-semibold text-teal-800">ANCAP Business</Link>
          <h1 className="mt-1 text-3xl font-bold">Kundenanfragen</h1></div>
        {org && <label>Unternehmen<select className={input} value={org} onChange={e => setOrg(e.target.value)}>
          {companies.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>}
      </div>
      <p className="my-4">{notice} <Link href="/organizations" className="underline">Unternehmen verwalten</Link></p>
      {org && <Queue key={org} org={org} />}
    </main>
  </div>;
}

function Queue({ org }: { org: string }) {
  const path = "/business/" + org + "/inquiries";
  const [rows, setRows] = useState<Inquiry[]>([]);
  const [selected, setSelected] = useState("");
  const [message, setMessage] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const row = rows.find(item => item.id === selected);
  function choose(item?: Inquiry) {
    setSelected(item?.id ?? "");
    setDraft(item?.draft ?? "");
  }
  useEffect(() => {
    let active = true;
    apiFetch(path + "?offset=" + offset, { cache: "no-store" }).then((items: Inquiry[]) => {
      if (active) { setRows(items); choose(items[0]); }
    }).catch(() => { if (active) setError("Anfragen konnten nicht geladen werden."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [path, offset]);
  function move(next: number) {
    setBusy(true); setError(""); setRows([]); choose(); setOffset(next);
  }
  async function act(action: "create" | "approve" | "analyze" | "delete") {
    if (busy || (action !== "create" && !row)) return;
    if (action === "delete" && !window.confirm("Anfrage endgültig löschen?")) return;
    if (action === "analyze" && draft && !window.confirm("Bestehenden Text und Freigabe durch KI-Entwurf ersetzen?")) return;
    setBusy(true); setError("");
    try {
      if (action === "delete" && row) {
        await apiFetch(path + "/" + row.id + "?version=" + row.version, { method: "DELETE" });
        setRows([]); choose();
        const remaining: Inquiry[] = await apiFetch(path + "?offset=" + offset, { cache: "no-store" });
        setRows(remaining); choose(remaining[0]);
        return;
      }
      const create = action === "create";
      const item: Inquiry = await apiFetch(create ? path : path + "/" + row?.id + "/" + action, {
        method: "POST",
        body: JSON.stringify(create ? { message } : { version: row?.version, ...(action === "approve" ? { draft } : {}) }),
      });
      if (create) { setMessage(""); setRows([item, ...rows].slice(0, 50)); }
      else setRows(rows.map(r => r.id === item.id ? item : r));
      choose(item);
    } catch {
      setError(action === "analyze" ? "KI nicht verfügbar oder Anfrage geändert. Bitte neu laden oder manuell antworten."
        : "Änderung fehlgeschlagen. Bitte die Seite neu laden und den Stand prüfen.");
    } finally { setBusy(false); }
  }
  return <>
    {error && <p role="alert" className="mb-4 text-red-800">{error}</p>}
    <fieldset disabled={busy} className="grid min-w-0 items-start gap-5 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="grid min-w-0 gap-4">
        {!offset && <section className={panel}>
          <label className="font-semibold">Neue Anfrage
            <textarea className={input + " my-3 font-normal"} value={message} rows={4} maxLength={4000}
              placeholder="Nachricht hier einfügen …" onChange={e => setMessage(e.target.value)} />
          </label>
          <button className={button} disabled={!message.trim()} onClick={() => act("create")}>Anfrage speichern</button>
        </section>}
        <section className={panel}>
          <h2 className="mb-3 font-semibold">Posteingang</h2>
          {!rows.length && !busy && "Keine Anfragen auf dieser Seite."}
          {rows.map(r => <button key={r.id} aria-pressed={selected === r.id} onClick={() => choose(r)}
            className="block w-full rounded-lg border-b p-3 text-left aria-pressed:bg-teal-50">
            <span className="text-sm text-teal-800">{new Date(r.created_at).toLocaleDateString("de-DE")} · {r.approved_by ? "Freigegeben" : r.analysis ? "Entwurf" : "Neu"}</span>
            <span className="block truncate">{r.message}</span>
          </button>)}
          {offset > 0 && <button className="p-2" onClick={() => move(offset - 50)}>Zurück</button>}
          {rows.length === 50 && <button className="p-2" onClick={() => move(offset + 50)}>Weiter</button>}
        </section>
      </div>
      <section className={panel + " min-w-0 space-y-4 break-words"}>
        {row ? <>
          <div className="flex justify-between"><h2 className="font-semibold">Nachricht</h2>
            <button className="text-red-800" onClick={() => act("delete")}>Löschen</button></div>
          <p className="whitespace-pre-wrap">{row.message}</p>
          <p className="text-sm text-slate-600">Die KI erhält den Nachrichtentext auf dem eingerichteten Ollama-Server. Bitte alle Angaben prüfen.</p>
          <button className={button} onClick={() => act("analyze")}>Mit KI analysieren</button>
          {row.analysis && <div className="space-y-2 rounded-xl bg-teal-50 p-4">
            <strong>{row.analysis.category} · {row.analysis.urgency}</strong>
            <p>{row.analysis.summary}</p><p>Offene Fragen: {row.analysis.missing || "Keine"}</p>
          </div>}
          <label className="block">Antwortentwurf<textarea className={input + " mt-2"} rows={9} maxLength={4000}
            value={draft} onChange={e => setDraft(e.target.value)} /></label>
          <button className={button} disabled={!draft.trim() || Boolean(row.approved_by && draft === row.draft)}
            onClick={() => act("approve")}>Text freigeben</button>
          <p role="status">{row.approved_by && draft === row.draft ? "Freigegeben. " : "Nicht freigegeben. "}Kein E-Mail-Versand.</p>
        </> : "Wählen Sie eine Anfrage aus oder speichern Sie eine neue Nachricht."}
        {busy && <p role="status">Bitte warten …</p>}
      </section>
    </fieldset>
  </>;
}
