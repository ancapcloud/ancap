"use client";

import { useEffect, useState } from "react";
import { apiFetch, getApiUrl } from "@/lib/api";
import { euro } from "./SaleEditor";

type Summary = {
  inquiries: number; offered: number; won: number; lost: number; paid: number;
  open_gross: number; won_gross: number; paid_gross: number; paid_net: number;
  form: string | null; code: string | null; studio: string | null;
  portfolio: {name: string; inquiries: number; website: number}[];
};
type Customer = {email: string; count: number; latest: string};
const tabNames = ["Umsatz", "Kunden", "Webformular", "Partnerstudio"];

function embed(key: string) {
  const action = new URL(getApiUrl() + "/business/forms/" + key, window.location.origin);
  return [
    '<form action="' + action.href + '" method="post" target="_blank" rel="noopener noreferrer" accept-charset="UTF-8">',
    '  <label>Name <input name="contact_name" required maxlength="120"></label>',
    '  <label>E-Mail <input type="email" name="contact_email" required maxlength="254"></label>',
    '  <label>Anfrage <textarea name="message" required maxlength="4000"></textarea></label>',
    '  <input hidden name="website" autocomplete="off">',
    '  <label><input type="checkbox" name="consent" value="yes" required> Ich bin mit der Verarbeitung meiner Angaben über ANCAP zur Bearbeitung meiner Anfrage einverstanden.</label>',
    '  <button type="submit">Anfrage senden</button>',
    '</form>',
  ].join("\n");
}

export function SalesDesk({ org, owner, refresh, open }: {
  org: string; owner: boolean; refresh: number; open: (email: string) => void;
}) {
  const path = "/business/" + org;
  const [tab, setTab] = useState(-1);
  const [summary, setSummary] = useState<Summary>();
  const [contacts, setContacts] = useState<Customer[]>([]);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    if (tab < 0) return;
    let active = true;
    setBusy(true); setError(""); setSummary(undefined); setContacts([]);
    apiFetch(tab === 1 ? path + "/customers?offset=" + offset : path + "/sales", {cache: "no-store"})
      .then(data => { if (active) { if (tab === 1) setContacts(data); else setSummary(data); } })
      .catch(() => { if (active) setError("Daten nicht verfügbar."); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [tab, path, offset, refresh, reload]);

  async function configure(action: string) {
    setBusy(true); setError("");
    try {
      const body = {action, code: action === "connect" ? code.trim() : undefined, studio_id: undefined as string | undefined};
      if (action === "connect") {
        const studio = await apiFetch(path + "/studio", {method:"POST", body:JSON.stringify(body)});
        if (!window.confirm("Mit „" + studio.name + "“ verbinden? Das Studio sieht Ihren Firmennamen und die Anzahl aller bisherigen und künftigen Anfragen, davon die Anzahl über das Webformular.")) return;
        body.studio_id = studio.id;
      }
      if (action === "disable_form" && !window.confirm("Formular deaktivieren? Bereits eingebauter Code wird ungültig.")) return;
      setSummary(await apiFetch(path + "/settings", {method:"POST", body: JSON.stringify(body)}));
      setCode("");
    } catch { setError("Nicht gespeichert. Bitte Code und Berechtigung prüfen."); }
    finally { setBusy(false); }
  }
  return <section className="mb-5 rounded-2xl border border-slate-200 bg-white p-4">
    <div className="flex flex-wrap gap-2">
      {tabNames.slice(0, owner ? 4 : 2).map((label, i) =>
        <button key={label} disabled={busy} aria-pressed={tab === i} className="rounded-lg bg-slate-100 px-3 py-2 font-semibold aria-pressed:bg-teal-800 aria-pressed:text-white"
          onClick={() => setTab(tab === i ? -1 : i)}>{label}</button>)}
      {tab >= 0 && <button className="ml-auto text-sm underline" disabled={busy} onClick={() => setReload(x => x + 1)}>Aktualisieren</button>}
    </div>
    {busy && <p role="status">Bitte warten …</p>}
    {error && <p role="alert">{error}</p>}
    {tab === 0 && summary && <>
      <div className="my-4 grid gap-3 sm:grid-cols-3">
        {[[summary.offered + " angeboten",summary.open_gross],[summary.won + " beauftragt",summary.won_gross],
          [summary.paid + " bezahlt",summary.paid_gross]].map(([label, amount]) =>
          <div className="rounded-xl bg-teal-50 p-4" key={label}><p>{label}</p><strong className="text-xl">{euro(Number(amount))}</strong></div>)}
      </div>
      <p>{summary.inquiries} Anfragen · {summary.lost} abgelehnt · Bezahlt netto {euro(summary.paid_net)} · USt. {euro(summary.paid_gross - summary.paid_net)}</p>
      <p className="mt-1 text-sm text-slate-600">Bruttobeträge aller gespeicherten Anfragen. Zahlungseingänge werden manuell vermerkt. Gelöschte Anfragen zählen nicht mit.</p>
    </>}
    {tab === 1 && <div className="mt-3">
      {!busy && !contacts.length && !error && <p>Keine Kontakte auf dieser Seite. Speichern Sie eine E-Mail-Adresse in der Anfrage.</p>}
      {contacts.slice(0,25).map(c => <button key={c.email} className="flex w-full flex-wrap justify-between gap-2 border-b py-3 text-left" onClick={() => open(c.email)}>
        <strong className="break-all text-teal-800">{c.email}</strong>
        <span>{c.count} · zuletzt {new Date(c.latest).toLocaleDateString("de-DE")}</span>
      </button>)}
      {offset > 0 && <button className="p-2" disabled={busy} onClick={() => setOffset(offset - 25)}>Vorherige Kontakte</button>}
      {contacts.length > 25 && <button className="p-2" disabled={busy} onClick={() => setOffset(offset + 25)}>Weitere Kontakte</button>}
    </div>}
    {tab === 2 && summary && <fieldset disabled={busy} className="mt-4 space-y-3">
      <p>Für Ihre Website. Veröffentlichen Sie den Code zusammen mit Ihren Datenschutzhinweisen. Das Formular sendet Anfragen direkt an diesen Betrieb.</p>
      {summary.form ? <>
        <textarea readOnly aria-label="HTML zum Einbetten" className="w-full rounded-lg bg-slate-100 p-3 font-mono text-sm" rows={7}
          value={embed(summary.form)} onFocus={e => e.currentTarget.select()} />
        <button className="text-red-800 underline" onClick={() => configure("disable_form")}>Formular deaktivieren</button>
      </> : <button className="font-semibold underline" onClick={() => configure("enable_form")}>Formular aktivieren</button>}
    </fieldset>}
    {tab === 3 && summary && <fieldset disabled={busy} className="mt-4 grid min-w-0 gap-4 md:grid-cols-2">
      <div className="min-w-0 space-y-2"><h2 className="font-semibold">Als Webstudio</h2>
        {summary.code ? <>
          <p>Einladungscode für Kunden</p><code className="block break-all">{summary.code}</code>
          {!summary.portfolio.length && <p>Noch keine verbundenen Firmen.</p>}
          {summary.portfolio.map((p,i) => <p key={i} className="border-t py-2">{p.name} · {p.inquiries} Anfragen, davon {p.website} per Webformular</p>)}
        </> : <button className="underline" onClick={() => configure("studio_code")}>Einladungscode erstellen</button>}
      </div>
      <div className="min-w-0 space-y-2"><h2 className="font-semibold">Als Kunde</h2>
        {summary.studio ? <><p>Verbunden mit {summary.studio}</p><button className="underline" onClick={() => configure("disconnect")}>Freigabe widerrufen</button></> :
          <><input className="w-full rounded border p-2" aria-label="Studiocode" placeholder="Studiocode" value={code} maxLength={64} onChange={e => setCode(e.target.value)} />
            <button disabled={!code.trim()} className="underline" onClick={() => configure("connect")}>Studio prüfen</button></>}
      </div>
    </fieldset>}
  </section>;
}
