"use client";

import { useRef, useState } from "react";
import { mailPreview, maxMailBytes } from "./mailPreview";

export function MailImport({ message, onInsert }: { message: string; onInsert: (value: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState("");
  const [notice, setNotice] = useState("");
  const [reading, setReading] = useState(false);
  const combined = [message.trimEnd(), preview.trim()].filter(Boolean).join("\n\n");

  async function load(file: File) {
    setNotice("");
    if (!/\.eml$/i.test(file.name) || !file.size || file.size > maxMailBytes) {
      setNotice("Bitte eine EML-Datei bis 2 MiB auswählen.");
      return;
    }
    setReading(true);
    try {
      const text = await mailPreview(await file.arrayBuffer());
      setPreview(text);
      dialog.current?.showModal();
    } catch {
      setNotice("Keine lesbare Nachricht gefunden. Bitte den Text manuell einfügen.");
    } finally { setReading(false); }
  }

  return <details className="mb-4">
    <summary className="cursor-pointer text-teal-800">E-Mail importieren</summary>
    <p className="my-2 text-sm">Lokale Vorschau ohne Anhänge. Gespeichert wird erst mit „Anfrage speichern“.</p>
    <input type="file" aria-label="EML-Datei" className="w-full text-sm" disabled={reading}
      accept=".eml,message/rfc822" onChange={event => {
        const file = event.target.files?.[0];
        event.target.value = "";
        if (file) void load(file);
      }} />
    <p role="status">{reading ? "Wird gelesen …" : notice}</p>
    <dialog ref={dialog} onClose={() => setPreview("")} aria-labelledby="email-heading"
      className="m-auto w-[min(94vw,36rem)] rounded-2xl bg-white p-5 text-slate-900 backdrop:bg-black/50">
      <h2 id="email-heading" className="font-semibold">E-Mail prüfen</h2>
      <p className="my-2 text-sm">Bitte Signaturen, vertrauliche Daten und alte Nachrichten entfernen.</p>
      <textarea aria-label="E-Mail-Text" className="w-full rounded-xl border p-3" rows={10}
        value={preview} onChange={e => setPreview(e.target.value)} />
      <p className="mb-3 text-sm">{combined.length > 4000 ? "Bitte kürzen. " : ""}
        {combined.length} / 4000 Zeichen inklusive Anfrage</p>
      <button type="button" className="mr-4 font-semibold text-teal-800 disabled:opacity-50"
        disabled={!preview.trim() || combined.length > 4000}
        onClick={() => { onInsert(combined); dialog.current?.close(); }}>Zur Anfrage hinzufügen</button>
      <button type="button" onClick={() => dialog.current?.close()}>Verwerfen</button>
    </dialog>
  </details>;
}
