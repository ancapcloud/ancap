"use client";

import { useState } from "react";
import { apiFetch } from "@/lib/api";

type Review = {
  version: number; reason: string; draft: string; approved_at: string | null;
  reopened_at: string; approved_by: string; reopened_by: string;
};

function time(value: string) {
  return new Date(value).toLocaleString("de-DE", { timeZone: "Europe/Berlin" }) + " (Berlin)";
}

export function ReviewHistory({ url, reopen, approvedAt }: {
  url: string; reopen?: (reason: string) => void; approvedAt?: string | null;
}) {
  const [reason, setReason] = useState("");
  const [items, setItems] = useState<Review[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [more, setMore] = useState(true);

  async function load() {
    if (busy || !more) return;
    setBusy(true); setError(false);
    try {
      const last = items[items.length - 1];
      const batch: Review[] = await apiFetch(url + "/history" + (last ? "?before=" + last.version : ""), { cache: "no-store" });
      setItems(previous => [...previous, ...batch]);
      setMore(batch.length === 20);
    } catch { setError(true); }
    finally { setBusy(false); }
  }

  return <div className="space-y-3">
    {reopen && <details className="rounded-xl border border-teal-200 p-3">
      <summary className="cursor-pointer font-semibold">Zur Bearbeitung öffnen</summary>
      <p className="my-2 text-sm">Die Freigabe wird aufgehoben. Der bisherige Text bleibt im Verlauf erhalten.</p>
      {approvedAt && <p className="mb-2 text-sm">Freigegeben am {time(approvedAt)}</p>}
      <form onSubmit={event => { event.preventDefault(); if (reason.trim()) reopen(reason.trim()); }}>
        <label>Grund für die Änderung
          <input className="my-2 w-full rounded-lg border p-2" required maxLength={500}
            value={reason} onChange={event => setReason(event.target.value)} />
        </label>
        <button className="font-semibold text-teal-800 disabled:opacity-50" disabled={!reason.trim()}>Freigabe aufheben</button>
      </form>
    </details>}
    <details className="rounded-xl bg-slate-50 p-3" onToggle={event => {
      if (event.currentTarget.open && !items.length) void load();
    }}>
      <summary className="cursor-pointer font-semibold">Frühere Freigaben</summary>
      {items.map(item => <article key={item.version} className="mt-3 border-t pt-3">
        <p className="text-sm">Freigegeben{item.approved_at ? " am " + time(item.approved_at) : ""} · {item.approved_by}</p>
        <blockquote className="my-2 whitespace-pre-wrap rounded-lg bg-white p-3">{item.draft}</blockquote>
        <p className="text-sm">Geöffnet am {time(item.reopened_at)} · {item.reopened_by}</p>
        <p>Grund: {item.reason}</p>
      </article>)}
      {!more && !items.length && <p>Keine früheren Freigaben.</p>}
      {busy && <p role="status">Verlauf wird geladen …</p>}
      {error && <p role="alert">Verlauf nicht verfügbar.</p>}
      {more && !busy && (items.length > 0 || error) &&
        <button className="underline" onClick={load}>{error ? "Erneut versuchen" : "Weitere anzeigen"}</button>}
    </details>
  </div>;
}
