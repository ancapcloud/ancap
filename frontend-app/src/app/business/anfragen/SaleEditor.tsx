"use client";

import { useState } from "react";

export type Sale = {
  contact_name: string | null; contact_email: string | null; offer_title: string | null;
  net_cents: number | null; tax_bp: number | null; deal_state: "quoted" | "won" | "paid" | "lost" | null;
  paid_at: string | null; source: string | null;
};
export const euro = (cents: number) => (cents / 100).toLocaleString("de-DE", {style: "currency", currency: "EUR"});
const field = "block w-full rounded-lg border border-slate-300 bg-white p-2 disabled:bg-slate-100";

export function SaleEditor({ item, company, save, changed, editing }: {
  item: Sale & {id: string; version: number}; company: string;
  save: (data: Partial<Sale>) => void; changed: (dirty: boolean) => void; editing: boolean;
}) {
  const [name, setName] = useState(item.contact_name ?? "");
  const [email, setEmail] = useState(item.contact_email ?? "");
  const [title, setTitle] = useState(item.offer_title ?? "");
  const [net, setNet] = useState(item.net_cents ? String(item.net_cents / 100) : "");
  const [rate, setRate] = useState(item.tax_bp == null ? "" : String(item.tax_bp / 100));
  const [stage, setStage] = useState(item.deal_state ?? "quoted");
  const [error, setError] = useState(false);
  const paid = item.deal_state === "paid";
  const cents = Math.round(Number(net) * 100), bp = Math.round(Number(rate) * 100);
  const contact = { contact_name: name.trim(), contact_email: email.trim() };
  const offer = { ...contact, offer_title: title.trim(), net_cents: cents, tax_bp: bp };
  const hasOffer = Boolean(title || net || rate || item.net_cents);

  async function download() {
    if (!item.offer_title || !item.contact_name || !item.contact_email || !item.net_cents || item.tax_bp == null) return;
    setError(false);
    try {
      const { offerPdf } = await import("./offerPdf");
      const number = item.id.slice(0, 8).toUpperCase() + "-" + item.version;
      const bytes = await offerPdf({ company, number, title: item.offer_title, client: item.contact_name,
        email: item.contact_email, net: item.net_cents, tax: item.tax_bp });
      const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], {type: "application/pdf"}));
      const link = document.createElement("a");
      link.href = url; link.download = "Angebot-" + number + ".pdf"; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch { setError(true); }
  }
  return <details className="rounded-xl border border-slate-200 p-4">
    <summary className="cursor-pointer font-semibold">Kontakt & Angebot {item.net_cents ? "· " + euro(item.net_cents) + " netto" : ""}</summary>
    <form className="my-3 space-y-3" onChange={() => changed(true)} onSubmit={e => {
      e.preventDefault();
      if (!paid) save(hasOffer ? {...offer, deal_state: stage} : contact);
    }}>
      <fieldset disabled={paid} className="min-w-0 space-y-3">
        <label className="block">Kundenname<input className={field} required maxLength={120} value={name} onChange={e => setName(e.target.value)} /></label>
        <label className="block">E-Mail<input className={field} required type="email" maxLength={254} value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label className="block">Leistung<textarea className={field} rows={2} maxLength={240} required={hasOffer}
          value={title} onChange={e => setTitle(e.target.value.replace(/[\r\n]/g, " "))} /></label>
        <div className="grid grid-cols-2 gap-3">
          <label>Netto (€)<input className={field} type="number" step=".01" min=".01" max="1000000" required={hasOffer} value={net} onChange={e => setNet(e.target.value)} /></label>
          <label>USt. (%)<input className={field} type="number" step=".01" min="0" max="100" required={hasOffer} value={rate} onChange={e => setRate(e.target.value)} /></label>
        </div>
        {hasOffer && <label className="block">Status<select className={field} value={stage} onChange={e => setStage(e.target.value as typeof stage)}>
          <option value="quoted">Angeboten</option><option value="won">Beauftragt</option><option value="lost">Abgelehnt</option>
          {paid && <option value="paid">Bezahlt</option>}
        </select></label>}
      </fieldset>
      {net && rate && <p className="font-semibold">Brutto · {euro(cents + Math.floor((cents * bp + 5000) / 10000))}</p>}
      {!paid && <button className="rounded-lg bg-teal-800 px-3 py-2 text-white">{hasOffer ? "Angebot speichern" : "Kontakt speichern"}</button>}
    </form>
    {editing && <p className="text-sm">Vor weiteren Aktionen speichern oder <button className="underline" onClick={() => changed(false)}>Änderungen verwerfen</button>.</p>}
    {item.net_cents && !editing && <div className="flex flex-wrap gap-4">
      <button className="font-semibold text-teal-800 underline" onClick={download}>Angebot als PDF</button>
      {!paid && item.deal_state !== "lost" && <button className="underline" onClick={() => {
        if (window.confirm("Zahlung bereits erhalten? Diese manuelle Markierung sperrt das Angebot. Es wird kein Geld abgebucht.")) save({...offer, deal_state:"paid"});
      }}>Zahlung vermerken</button>}
    </div>}
    {item.paid_at && <p>Als bezahlt markiert am {new Date(item.paid_at).toLocaleDateString("de-DE")}</p>}
    {error && <p role="alert">PDF nicht erstellt. Bitte Schriftzeichen und Eingaben prüfen.</p>}
  </details>;
}
