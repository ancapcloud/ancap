"use client";

import { useEffect, useRef, useState } from "react";

type Recognizer = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start(): void;
  abort(): void;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognizer;
  webkitSpeechRecognition?: new () => Recognizer;
};

function cancel(ref: { current: Recognizer | null }) {
  const active = ref.current;
  ref.current = null;
  active?.abort();
}

export function Dictation({ message, onInsert }: { message: string; onInsert: (text: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const active = useRef<Recognizer | null>(null);
  const [listening, setListening] = useState(false);
  const [note, setNote] = useState("");
  const [info, setInfo] = useState("");
  const combined = [message.trimEnd(), note.trim()].filter(Boolean).join("\n");
  useEffect(() => () => cancel(active), []);

  function stop() {
    cancel(active);
    setListening(false);
  }

  function start() {
    const host = window as SpeechWindow;
    const Speech = host.SpeechRecognition ?? host.webkitSpeechRecognition;
    if (!Speech) {
      setInfo("Dieser Browser unterstützt keine Spracherkennung. Bitte Text eingeben.");
      return;
    }
    if (active.current) return;
    setInfo("");
    try {
      const rec = new Speech();
      active.current = rec;
      rec.lang = "de-DE";
      rec.interimResults = false;
      rec.continuous = false;
      rec.onresult = event => {
        if (active.current !== rec) return;
        const text = Array.from(event.results, result => result[0]?.transcript ?? "").join(" ").trim();
        if (text) setNote(previous => [previous.trimEnd(), text].filter(Boolean).join(" "));
        setInfo(text ? "Bitte Namen, Adressen und Termine prüfen." : "Keine Sprache erkannt.");
        stop();
      };
      rec.onerror = event => {
        if (active.current !== rec) return;
        setInfo(["not-allowed", "service-not-allowed"].includes(event.error)
          ? "Mikrofonzugriff verweigert. Bitte Berechtigung prüfen oder Text eingeben."
          : "Diktat fehlgeschlagen. Bitte erneut versuchen oder Text eingeben.");
        stop();
      };
      rec.onend = () => {
        if (active.current !== rec) return;
        active.current = null;
        setListening(false);
        setInfo("Keine Sprache erkannt. Bitte erneut versuchen.");
      };
      setListening(true);
      rec.start();
    } catch {
      stop();
      setInfo("Mikrofon nicht verfügbar. Bitte Text eingeben.");
    }
  }

  return <>
    <button type="button" className="mb-3 block text-teal-800 underline"
      onClick={() => { setInfo(""); setNote(""); dialog.current?.showModal(); }}>
      Anfrage diktieren
    </button>
    <dialog ref={dialog} aria-labelledby="dictation-title" onClose={() => { stop(); setNote(""); setInfo(""); }}
      className="m-auto w-[min(94vw,30rem)] rounded-2xl bg-white p-5 text-slate-900 backdrop:bg-black/50">
      <h2 id="dictation-title" className="text-xl font-semibold">Diktat · Deutsch</h2>
      <p className="my-3 text-sm">Ihr Browser kann Ton zur Erkennung an einen externen Dienst senden.
        Bitte nur freigegebene Daten diktieren. ANCAP speichert kein Audio.</p>
      <button type="button" className="rounded-xl bg-teal-800 px-4 py-2 text-white"
        onClick={listening ? stop : start}>
        {listening ? "Aufnahme abbrechen" : "Mikrofon starten"}
      </button>
      <p role="status" className="my-2 text-sm">{listening ? "Bitte sprechen Sie jetzt …" : info}</p>
      <label htmlFor="inquiry-dictation-preview">Vorschau</label>
      <textarea id="inquiry-dictation-preview" className="w-full rounded-xl border border-slate-300 p-3"
        rows={5} readOnly={listening} value={note} onChange={e => setNote(e.target.value)} />
      <p className="mb-3 text-sm">{combined.length > 4000 ? "Bitte Text kürzen. " : ""}
        {combined.length} / 4000 Zeichen inklusive Anfrage</p>
      <div className="flex flex-wrap gap-4">
        <button type="button" className="font-semibold text-teal-800 disabled:opacity-50"
          disabled={listening || !note.trim() || combined.length > 4000}
          onClick={() => { onInsert(combined); dialog.current?.close(); }}>Text übernehmen</button>
        <button type="button" onClick={() => { stop(); dialog.current?.close(); }}>Verwerfen</button>
      </div>
    </dialog>
  </>;
}
