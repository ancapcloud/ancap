"use client";

import { SaleEditor, type Sale } from "./SaleEditor";
import { SalesDesk } from "./SalesDesk";
import { ReviewHistory } from "./ReviewHistory";
import { BusinessPlan } from "./BusinessPlan";
import { Dictation } from "./Dictation";
import { MailImport } from "./MailImport";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { apiFetch } from "@/lib/api";

type Company = { id: string; name: string; user_role: string };
type Inquiry = Sale & {
  appointment: string | null;
  approved_at: string | null;
  id: string; version: number; message: string; draft: string; created_at: string;
  approved_by: string | null;
  analysis: null | { category: string; urgency: string; summary: string; missing: string };
};
const input = "w-full rounded-xl border border-slate-300 bg-white p-3 text-slate-900";
const button = "rounded-xl bg-teal-800 px-4 py-2 font-semibold text-white disabled:opacity-50";
const panel = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm";

const berlin = (slot: string) => new Date(slot).toLocaleString("de-DE", {
  timeZone: "Europe/Berlin", dateStyle: "medium", timeStyle: "short",
});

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
      {org && <BusinessPlan key={"plan-" + org} org={org} owner={companies.find(c => c.id === org)?.user_role === "owner"} />}
      {companies.filter(c => c.id === org).map(company => <Queue key={org} company={company} />)}
    </main>
  </div>;
}

function searchInbox(path: string, offset: number, query: string, state: string, customer: string): Promise<Inquiry[]> {
  return apiFetch(path + "/search", { method: "POST", cache: "no-store",
    body: JSON.stringify({ offset, query, state, customer: customer || undefined }) });
}

function Queue({ company }: { company: Company }) {
  const org = company.id;
  const [customer, setCustomer] = useState("");
  const [editing, setEditing] = useState(false);
  const [reset, setReset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const path = "/business/" + org + "/inquiries";
  const [rows, setRows] = useState<Inquiry[]>([]);
  const [row, setRow] = useState<Inquiry>();
  const [message, setMessage] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const [state, setState] = useState("all");
  const [copied, setCopied] = useState("");
  const dirty = draft !== (row?.draft ?? "");
  const leave = () => !(dirty || editing) || window.confirm("Ungespeicherte Änderungen verwerfen?");
  function choose(item?: Inquiry) {
    setEditing(false); setReset(x => x + 1);
    setCopied("");
    setRow(item);
    setDraft(item?.draft ?? "");
  }
  useEffect(() => {
    let active = true;
    searchInbox(path, offset, query, state, customer).then((items: Inquiry[]) => {
      if (active) { setRows(items); choose(items[0]); }
    }).catch(() => { if (active) setError("Anfragen konnten nicht geladen werden."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [path, offset, query, state, customer]);
  function move(next: number, search = query, filter = state, email = customer) {
    if (offset === next && search === query && filter === state && customer === email) return;
    if (!leave()) return;
    setCustomer(email);
    setQuery(search); setState(filter); setTerm(search);
    setBusy(true); setError(""); setRows([]); choose(); setOffset(next);
  }
  async function act(action: "create" | "approve" | "analyze" | "delete" | "draft" | "appointment" | "reopen" | "sale", value?: string | null, sale?: Partial<Sale>) {
    if (busy || (action !== "create" && !row)) return;
    if (editing && action !== "sale") { setError("Bitte zuerst die Kontaktdaten speichern oder verwerfen."); return; }
    if (action === "create" && !leave()) return;
    if (action === "delete" && !window.confirm("Anfrage mit Termin, Angebot und Freigabeverlauf löschen? Die Umsatzübersicht ändert sich entsprechend.")) return;
    if (action === "analyze" && draft && !window.confirm("Bestehenden Text durch KI-Entwurf ersetzen?")) return;
    setBusy(true); setError("");
    try {
      if (action === "delete" && row) {
        await apiFetch(path + "/" + row.id + "?version=" + row.version, { method: "DELETE" });
        setRows([]); choose();
        setRefresh(x => x + 1);
        const remaining = await searchInbox(path, offset, query, state, customer);
        setRows(remaining); choose(remaining[0]);
        return;
      }
      const create = action === "create";
      const url = action === "sale" ? "/business/" + org + "/sales/" + row?.id + "/save" :
        create ? path : path + "/" + row?.id + "/" + action;
      const item: Inquiry = await apiFetch(url, {
        method: "POST",
        body: JSON.stringify(create ? { message } : { ...sale, version: row?.version,
          ...(action === "appointment" ? { slot: value } : {}),
          ...(action === "reopen" ? { reason: value } : {}),
          ...(["approve", "draft"].includes(action) ? { draft } : {}) }),
      });
      if (create || sale) setRefresh(x => x + 1);
      if (create) { setMessage(""); setRows([item, ...rows].slice(0, 51)); }
      else if (query || state !== "all" || customer) {
        const updated = await searchInbox(path, offset, query, state, customer);
        setRows(updated);
        choose(updated.find(r => r.id === item.id) ?? item);
        if (sale && dirty) setDraft(draft);
        return;
      } else setRows(rows.map(r => r.id === item.id ? item : r));
      choose(item);
      if (sale && dirty) setDraft(draft);
    } catch {
      setError(action === "appointment" ? "Termin nicht bestätigt. Bitte Belegung, Datum und aktuellen Stand prüfen."
        : action === "analyze" ? "KI nicht verfügbar oder Anfrage geändert. Bitte neu laden oder manuell antworten."
        : "Änderung fehlgeschlagen. Bitte die Seite neu laden und den Stand prüfen.");
    } finally { setBusy(false); }
  }
  return <>
    <fieldset disabled={busy} className="min-w-0">
      <SalesDesk org={org} owner={company.user_role === "owner"} refresh={refresh} open={email => move(0, "", "all", email)} />
    </fieldset>
    {customer && <p className="mb-4 break-all">Kundenverlauf · {customer} <button className="underline" onClick={() => move(0, "", "all", "")}>Alle Kunden</button></p>}
    {error && <p role="alert" className="mb-4 text-red-800">{error}</p>}
    <fieldset disabled={busy} className="grid min-w-0 items-start gap-5 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="grid min-w-0 gap-4">
        {!customer && !offset && !query && state === "all" && <section className={panel}>
          <label className="font-semibold">Neue Anfrage
            <textarea className={input + " my-3 font-normal"} value={message} rows={4} maxLength={4000}
              placeholder="Nachricht hier einfügen …" onChange={e => setMessage(e.target.value)} />
          </label>
          <Dictation message={message} onInsert={setMessage} />
          <MailImport message={message} onInsert={setMessage} />
          <button className={button} disabled={!message.trim()} onClick={() => act("create")}>Anfrage speichern</button>
        </section>}
        <section className={panel}>
          <h2 className="mb-3 font-semibold">Posteingang</h2>
          <form className="mb-3 space-y-2" onSubmit={e => { e.preventDefault(); move(0, term.trim()); }}>
            <input type="search" className={input} aria-label="Alle Anfragen durchsuchen" maxLength={120}
              placeholder="Nachricht, Antwort oder Gewerk" value={term} onChange={e => setTerm(e.target.value)} />
            <select className={input} aria-label="Status" value={state} onChange={e => move(0, term.trim(), e.target.value)}>
              <option value="all">Alle Anfragen</option><option value="new">Neu</option>
              <option value="urgent">Dringend · offen</option><option value="draft">Entwurf</option>
              <option value="overdue">Über 24 Stunden ohne Freigabe</option>
              <option value="calendar">Kalender · kommende Termine</option>
              <option value="approved">Freigegeben</option>
            </select>
            <button className={button}>Suchen</button>
            <button type="button" className="ml-3 underline" onClick={() => {setTerm(""); move(0, "", "all");}}>Zurücksetzen</button>
          </form>
          {!rows.length && !busy && "Keine Anfragen auf dieser Seite."}
          {rows.slice(0, 50).map(r => <button key={r.id} aria-pressed={row?.id === r.id} onClick={() => {if (leave()) choose(r);}}
            className="block w-full rounded-lg border-b p-3 text-left aria-pressed:bg-teal-50">
            <span className="text-sm text-teal-800">{new Date(r.created_at).toLocaleDateString("de-DE")} · {r.approved_by ? "Freigegeben" : r.draft ? "Entwurf" : "Neu"}</span>
            {!r.approved_by && r.analysis?.urgency === "Dringend" && <strong className="ml-2 text-red-800">Dringend</strong>}
            {r.appointment && <strong className="block text-sm">Termin · {berlin(r.appointment)}</strong>}
            {r.contact_name && <strong className="block truncate">{r.contact_name}</strong>}
            <span className="block truncate">{r.message}</span>
          </button>)}
          {offset > 0 && <button className="p-2" onClick={() => move(offset - 50)}>Zurück</button>}
          {rows.length > 50 && <button className="p-2" onClick={() => move(offset + 50)}>Weiter</button>}
        </section>
      </div>
      <section className={panel + " min-w-0 space-y-4 break-words"}>
        {row ? <>
          {!rows.slice(0, 50).some(r => r.id === row.id) &&
            <p role="status">Die bearbeitete Anfrage bleibt geöffnet, liegt aber außerhalb der aktuellen Liste.</p>}
          <div className="flex justify-between"><h2 className="font-semibold">Nachricht</h2>
            <button className="text-red-800" onClick={() => act("delete")}>Löschen</button></div>
          <p className="whitespace-pre-wrap">{row.message}</p>
          {row.contact_email && <button className="break-all text-teal-800 underline" onClick={() => move(0, "", "all", row.contact_email ?? "")}>{row.contact_email}</button>}
          <SaleEditor key={"sale:" + row.id + ":" + reset} company={company.name} item={row} editing={editing}
            changed={flag => { setEditing(flag); if (!flag) setReset(x => x + 1); }}
            save={data => void act("sale", undefined, data)} />
          <details key={row.id + row.version} className="rounded-lg bg-slate-50 p-3">
            <summary className="cursor-pointer font-semibold">{row.appointment ? berlin(row.appointment) + " · Berlin" : "Termin eintragen"}</summary>
            <p className="my-2 text-sm">Eine Stunde · Berliner Zeit · innerhalb der nächsten 366 Tage. Keine Einladung an Kunden.</p>
            <form className="flex flex-wrap gap-2" onSubmit={e => {
              e.preventDefault();
              const values = new FormData(e.currentTarget);
              void act("appointment", values.get("day") + "T" + values.get("hour"));
            }}>
              <input aria-label="Datum" name="day" type="date" required className="rounded border p-2" />
              <select aria-label="Uhrzeit" name="hour" className="rounded border p-2">
                {Array.from({ length: 13 }, (_, i) => <option key={i}>{String(i + 7).padStart(2, "0")}:00</option>)}
              </select>
              <button className={button} disabled={dirty}>Termin speichern</button>
              {row.appointment && <button type="button" className="text-red-800" disabled={dirty}
                onClick={() => { if (window.confirm("Termin löschen?")) void act("appointment", null); }}>Termin löschen</button>}
            </form>
            {dirty && <p>Bitte zuerst den Entwurf speichern.</p>}
          </details>
          <p className="text-sm text-slate-600">Die KI erhält den Nachrichtentext auf dem eingerichteten Ollama-Server. Bitte alle Angaben prüfen.</p>
          <button className={button} disabled={!!row.approved_by} onClick={() => act("analyze")}>Mit KI analysieren</button>
          {row.analysis && <div className="space-y-2 rounded-xl bg-teal-50 p-4">
            <strong>{row.analysis.category} · {row.analysis.urgency}</strong>
            <p>{row.analysis.summary}</p><p>Offene Fragen: {row.analysis.missing || "Keine"}</p>
          </div>}
          <label className="block">{row.approved_by ? "Freigegebene Antwort" : "Antwortentwurf"}<textarea readOnly={!!row.approved_by} className={input + " mt-2"} rows={9} maxLength={4000}
            value={draft} onChange={e => setDraft(e.target.value)} /></label>
          <button className="mr-3 underline disabled:opacity-50" disabled={!dirty || !draft.trim()}
            onClick={() => act("draft")}>Entwurf speichern</button>
          <button className={button} disabled={!draft.trim() || Boolean(row.approved_by && draft === row.draft)}
            onClick={() => act("approve")}>Text freigeben</button>
          {row.approved_by && !dirty && <button className="block underline" onClick={async () => {
            try { await navigator.clipboard.writeText(row.draft); setCopied(row.id); }
            catch { setError("Bitte den Text manuell kopieren."); }
          }}>{copied === row.id ? "Kopiert" : "Antwort kopieren"}</button>}
          <p role="status">{row.approved_by && draft === row.draft ? "Freigegeben. " : "Nicht freigegeben. "}Kein E-Mail-Versand.</p>
          <ReviewHistory key={row.id + ":" + row.version} url={path + "/" + row.id} approvedAt={row.approved_at}
            reopen={row.approved_by ? reason => void act("reopen", reason) : undefined} />
        </> : "Wählen Sie eine Anfrage aus oder speichern Sie eine neue Nachricht."}
        {busy && <p role="status">Bitte warten …</p>}
      </section>
    </fieldset>
  </>;
}
