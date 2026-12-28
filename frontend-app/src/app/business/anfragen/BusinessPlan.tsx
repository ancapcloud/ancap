"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type Plan = {
  available: boolean; state: "active" | "inactive" | "paused" | "cancelled" | "expired";
  version: number; expires_at: string | null; imported: number;
};
const labels = { active: "Aktiv", inactive: "Nicht gebucht", paused: "Pausiert", cancelled: "Beendet", expired: "Abgelaufen" };
const actions = { purchase: "Für 99 € buchen", pause: "Pausieren", resume: "Fortsetzen", cancel: "Sofort beenden" };

export function BusinessPlan({ org, owner }: {org: string; owner: boolean}) {
  const [plan, setPlan] = useState<Plan>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const path = "/business/" + org + "/inquiries/plan";
  useEffect(() => {
    apiFetch(path, {cache: "no-store"}).then(setPlan).catch(() => setNotice("Status nicht verfügbar."));
  }, [path]);

  async function change(action: keyof typeof actions) {
    if (!plan || busy) return;
    const purchase = action === "purchase";
    if (!window.confirm(purchase
      ? "Neue E-Mails aus dem eingerichteten Postfach importieren, Telegram-Hinweise aktivieren und einmalig 9.900 ACP (99 €) vom persönlichen Guthaben abbuchen?"
      : actions[action] + "? Die ursprüngliche Laufzeit bleibt bestehen.")) return;
    setBusy(true); setNotice("");
    try {
      setPlan(await apiFetch(path, { method: "POST", body: JSON.stringify({
        action, version: plan.version, ...(purchase ? {confirm_acp: 9900} : {}),
      }) }));
    } catch { setNotice("Status unbestätigt. Bitte vor einem neuen Versuch den Kontostand prüfen und neu laden."); }
    finally { setBusy(false); }
  }
  return <details className="mb-5 rounded-xl border border-slate-200 bg-white p-4">
    <summary className="cursor-pointer font-semibold">Postfach und Telegram · 99 € für 30 Tage</summary>
    <p className="my-2">Bis zu 50 neue Textnachrichten aus dem eingerichteten Firmenpostfach.
      Keine Anhänge. Telegram meldet nur Anzahlen und den Link zum Posteingang.
      Keine automatische Verlängerung. Limit: 9.900 ACP. Eine Pause verlängert die Laufzeit nicht.</p>
    {plan && <>
      <p>{labels[plan.state]} · {plan.imported}/50
        {plan.expires_at && " · Laufzeit bis " + new Date(plan.expires_at).toLocaleString("de-DE", { timeZone: "Europe/Berlin" }) + " (Berlin)"}</p>
      {!plan.available && <p>Pilotzugang noch nicht eingerichtet.</p>}
      {owner && <div className="mt-2 flex gap-4">
        {plan.available && ["inactive","expired"].includes(plan.state) &&
          <button disabled={busy} className="rounded-xl bg-teal-800 px-4 py-2 text-white" onClick={() => change("purchase")}>{actions.purchase}</button>}
        {["active","paused"].includes(plan.state) && <>
          <button className="underline" disabled={busy} onClick={() => change(plan.state === "active" ? "pause" : "resume")}>
            {plan.state === "active" ? actions.pause : actions.resume}</button>
          <button className="text-red-800" disabled={busy} onClick={() => change("cancel")}>{actions.cancel}</button>
        </>}
      </div>}
    </>}
    <p role="status">{notice}</p>
  </details>;
}
