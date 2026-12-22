"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";

type KeyStatus = {
  active: boolean;
  key_prefix: string | null;
};

const card = "min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5";
const muted = "text-sm leading-6 text-[var(--text-muted)]";
const button = "rounded-xl border border-[var(--border)] px-4 py-2 text-sm font-semibold hover:border-emerald-500 disabled:opacity-50";
const primary = "rounded-xl bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-50";

export function BuyerAccess() {
  const { lang } = useLanguage();
  const c = aiMarket[lang];
  const [status, setStatus] = useState<KeyStatus | null>(null);
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [notice, setNotice] = useState("");

  async function load() {
    setBusy(true);
    setError(false);
    try {
      const next = await apiFetch("/keys/account", { cache: "no-store" });
      if (typeof next?.active !== "boolean") throw new Error("key status");
      setStatus(next);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
    return () => setSecret("");
    // Load once for the signed-in buyer; secrets stay in memory only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function create() {
    if (busy) return;
    setBusy(true);
    setError(false);
    setNotice("");
    try {
      const created = await apiFetch("/keys/account", { method: "POST" });
      setStatus(created);
      setSecret(created.key);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return <section className={card} id="buyer-key">
    <h2 className="text-xl font-semibold">{c.buyerTitle}</h2>
    <p className={muted + " mt-2"}>{c.buyerLead}</p>
    {busy && <p role="status" className="mt-3">{c.loading}</p>}
    {error && <p role="alert" className="mt-3">{c.error}</p>}
    {status?.active && <code className="mt-3 block break-all">{status.key_prefix}••••••••</code>}
    {status && !status.active && <button className={primary + " mt-4"} disabled={busy} onClick={() => void create()}>{c.createKey}</button>}
    {secret && <div className="mt-4 rounded-xl border border-emerald-400/30 p-4">
      <p>{c.saveKey}</p>
      <code className="my-3 block select-all break-all">{secret}</code>
      <div className="flex flex-wrap gap-2">
        <button className={primary} onClick={async () => {
          try { await navigator.clipboard.writeText(secret); setNotice(c.copiedKey); }
          catch { setNotice(c.manualKey); }
        }}>{c.copyKey}</button>
        <button className={button} onClick={() => { setSecret(""); setNotice(""); }}>{c.hideKey}</button>
      </div>
    </div>}
    <p className={muted + " mt-4"}>{c.mcpHint}</p>
    <div className="mt-3 flex flex-wrap gap-4 text-sm font-semibold">
      <Link className="underline underline-offset-4" href="/mcp">{c.mcpDocs}</Link>
      <Link className="underline underline-offset-4" href="/developers/connect">{c.manageKey}</Link>
    </div>
    <p role="status" className="mt-2 text-sm">{notice}</p>
  </section>;
}
