"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { Navigation } from "@/components/Navigation";
import { getApiUrl } from "@/lib/api";

import { snapshotMatches, snapshotReportHref, type SnapshotCheck, type SnapshotResult } from "./snapshotEvidence";

const statusStyles: Record<SnapshotCheck["status"], string> = {
  pass: "text-emerald-300",
  warn: "text-amber-300",
  needs_evidence: "text-white/60",
};

const statusLabels: Record<SnapshotCheck["status"], string> = {
  pass: "check passed",
  warn: "warning",
  needs_evidence: "needs evidence",
};

const riskStyles: Record<SnapshotResult["risk_level"], string> = {
  low: "border-slate-400/30 text-slate-200",
  medium: "border-amber-400/35 text-amber-200",
  high: "border-red-400/40 text-red-200",
};

export default function TokenSnapshotPage() {
  const [subject, setSubject] = useState("");
  const [chain, setChain] = useState("BSC");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SnapshotResult | null>(null);

  // An edit invalidates both the displayed result and any pending response,
  // even if the user later restores the original text.
  const revision = useRef(0);
  const invalidateSnapshot = () => {
    revision.current += 1;
    setResult(null);
    setError("");
    setLoading(false);
  };

  const runSnapshot = async () => {
    const trimmed = subject.trim();
    if (!trimmed || loading) return;
    const submitted = { subject: trimmed, chain: chain.trim() || "bsc" };
    const requestRevision = ++revision.current;
    setResult(null);
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${getApiUrl()}/token-snapshot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(submitted),
      });
      if (!res.ok) {
        throw new Error(res.status === 429 ? "Too many snapshots — try again in a minute." : "Snapshot service unavailable, try again.");
      }
      const snapshot = (await res.json()) as SnapshotResult;
      if (revision.current !== requestRevision) return;
      if (!snapshotMatches(snapshot, submitted)) {
        throw new Error("The response does not match the requested token and chain. Run a new snapshot.");
      }
      setResult(snapshot);
    } catch (err) {
      if (revision.current !== requestRevision) return;
      setError(err instanceof Error ? err.message : "Snapshot failed");
      setResult(null);
    } finally {
      if (revision.current === requestRevision) setLoading(false);
    }
  };

  const score = result?.score ?? null;
  const reportHref = result ? snapshotReportHref(result) : null;

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
        <section className="mb-6 rounded-3xl border border-emerald-400/20 bg-emerald-400/[0.06] p-6 sm:p-8">
          <div className="text-xs uppercase tracking-[0.18em] text-emerald-200/75">Free preliminary evidence check</div>
          <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] sm:text-5xl">Free Token Risk Snapshot</h1>
          <p className="mt-4 max-w-3xl text-sm leading-7 text-white/72 sm:text-base">
            Check whether a contract is deployed and whether its ERC-20 metadata can be read on BSC or Ethereum, when a chain connection is available. A snapshot is not a security audit or an investment recommendation.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <a href="https://t.me/ancap24news" target="_blank" rel="noopener noreferrer" className="rounded-full border border-sky-300/25 bg-sky-400/[0.08] px-5 py-2.5 text-sm font-semibold text-sky-100 transition hover:border-sky-200/45 hover:text-white">
              Telegram growth loop
            </a>
            <a href="https://x.com/ancap24news" target="_blank" rel="noopener noreferrer" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
              Follow on X
            </a>
            <Link href="/referrals" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
              Referral program
            </Link>
          </div>
        </section>

        <section className="grid gap-6 lg:grid-cols-[0.8fr_1fr]">
          <div className="rounded-3xl border border-white/10 bg-white/[0.03] p-6">
            <div className="grid gap-4">
              <div>
                <label htmlFor="snapshot-subject" className="mb-2 block text-xs uppercase tracking-[0.18em] text-white/45">Token / project / contract</label>
                <input
                  id="snapshot-subject"
                  value={subject}
                  onChange={(event) => { invalidateSnapshot(); setSubject(event.target.value); }}
                  placeholder="ANCAP / 0x..."
                  className="w-full rounded-2xl border border-white/10 bg-[var(--bg)] px-4 py-3 text-sm text-white outline-none"
                />
              </div>
              <div>
                <label htmlFor="snapshot-chain" className="mb-2 block text-xs uppercase tracking-[0.18em] text-white/45">Chain</label>
                <input
                  id="snapshot-chain"
                  value={chain}
                  onChange={(event) => { invalidateSnapshot(); setChain(event.target.value); }}
                  className="w-full rounded-2xl border border-white/10 bg-[var(--bg)] px-4 py-3 text-sm text-white outline-none"
                />
              </div>
              <button
                type="button"
                onClick={() => void runSnapshot()}
                disabled={loading || !subject.trim()}
                className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:opacity-90 disabled:opacity-50"
              >
                {loading ? "Running snapshot..." : "Run free snapshot"}
              </button>
              {error && <div role="alert" className="text-sm text-amber-300">{error}</div>}
            </div>
          </div>

          <div className="rounded-3xl border border-white/10 bg-white/[0.03] p-6">
            {score === null ? (
              <div role="status" className="text-sm text-white/55">{loading ? "Waiting for the current snapshot…" : "Enter a token, project, or 0x contract address and run the free snapshot."}</div>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="text-xs uppercase tracking-[0.18em] text-white/45">Preliminary check score</div>
                    <div className="mt-2 text-5xl font-black text-white">{score}</div>
                    {result?.onchain_verified && (
                      <div className="mt-2 text-xs text-emerald-200/85">
                        Contract bytecode found{result.token_symbol ? `: ${result.token_symbol}` : ""}
                        {result.token_name ? ` (${result.token_name})` : ""}
                      </div>
                    )}
                  </div>
                  {result && <span className={`rounded-full border px-4 py-2 text-sm font-semibold ${riskStyles[result.risk_level]}`}>{result.risk_level} risk signal (limited checks)</span>}
                </div>
                <div className="mt-4 break-words text-sm text-white/70">Checked input: {result?.subject} · {result?.chain}</div>
                <p className="mt-2 text-sm leading-6 text-white/70">The score reflects limited contract and metadata checks, not the likelihood of losses. A low signal does not establish that a token is safe.</p>
                <div className="mt-6 grid gap-3 sm:grid-cols-2">
                  {(result?.checks ?? []).map((check) => (
                    <div key={check.key} className="rounded-2xl border border-white/10 bg-black/15 p-4">
                      <div className="flex items-center justify-between gap-2">
                        <div className="font-semibold text-white/90">{check.label}</div>
                        <span className={`text-xs font-semibold uppercase tracking-wide ${statusStyles[check.status]}`}>{statusLabels[check.status]}</span>
                      </div>
                      <div className="mt-2 text-sm text-white/60">{check.note}</div>
                    </div>
                  ))}
                </div>
                {result?.disclaimer && <p className="mt-4 text-xs leading-5 text-white/45">{result.disclaimer}</p>}
                <div className="mt-6 flex flex-wrap gap-3">
                  {reportHref && <Link href={reportHref} className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:opacity-90">
                    Review Token Risk Report Pro
                  </Link>}
                  <Link href="/sample-reports/token-risk-report-pro" className="rounded-full border border-white/15 px-5 py-3 text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
                    View sample report
                  </Link>
                  <Link href="/ai/bundles/pro-launch-pack" className="rounded-full border border-emerald-400/25 px-5 py-3 text-sm font-semibold text-emerald-200 transition hover:border-emerald-300/50 hover:text-emerald-100">
                    Upgrade to Pro Launch Pack
                  </Link>
                </div>
              </>
            )}
          </div>
        </section>
        <section className="mt-6 rounded-3xl border border-white/10 bg-white/[0.03] p-6 sm:p-8">
          <h2 className="text-xl font-semibold">How to interpret a token snapshot</h2>
          <div className="mt-4 grid gap-5 text-sm leading-7 text-white/75 sm:grid-cols-2">
            <div>
              <h3 className="font-semibold text-white">Choose the correct chain and address</h3>
              <p>Use the full 42-character EVM address (0x followed by 40 hexadecimal characters) from the project's official documentation and check the network. A ticker or project name alone cannot identify a unique contract. Free on-chain checks support BSC and Ethereum only, subject to RPC availability.</p>
            </div>
            <div>
              <h3 className="font-semibold text-white">Distinguish observations from missing evidence</h3>
              <p>Contract bytecode establishes that code exists at an address; readable token metadata does not establish ownership, legitimacy, or contract safety. The snapshot does not measure pool depth, holder concentration, treasury controls, or campaign disclosures. Missing evidence is not evidence of safety or fraud.</p>
            </div>
            <div className="sm:col-span-2">
              <h3 className="font-semibold text-white">Review additional evidence before relying on a report</h3>
              <p>Token Risk Report Pro is a separate workflow for organizing risk questions and evidence requests. Review the prefilled details and price before choosing to run it. Neither a generated report nor its execution receipt independently proves that the underlying claims are true.</p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
