"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { PhoneNodePanel } from "@/app/connect-earn/PhoneNodePanel";
import { NodeConsent } from "@/app/ai/models/NodeConsent";
import { NodeModelClassConsent } from "@/app/ai/models/NodeModelClassConsent";
import { NodeControls, NodeSafetyNote, type OwnerNode } from "@/app/ai/models/NodeOwnerControls";
import { apiFetch } from "@/lib/api";
import { connectEarnByLang } from "@/locales/connectEarn";

type Offer = {
  id: string;
  model: string;
  price_eur: string;
  per_request?: { charge_acp?: string; provider_acp?: string };
};

type OwnerNodeEarn = OwnerNode & {
  earned_acp?: string | number | null;
  platform?: string;
};

type OwnerView = {
  consent_accepted: boolean;
  recorded_total_acp: string | number;
  recorded_node_acp: string | number;
  nodes: OwnerNodeEarn[];
  commands: { setup_code: string; windows: string; linux: string; macos: string } | null;
};

function money(value: string | number | null | undefined) {
  const amount = Number(value ?? 0);
  return Number.isFinite(amount) ? amount.toFixed(2) : "0.00";
}

export default function ConnectEarnPage() {
  const { lang } = useLanguage();
  const text = connectEarnByLang[lang];
  const { isAuthenticated, isLoading } = useAuth();
  const [offers, setOffers] = useState<Offer[]>([]);
  const [owner, setOwner] = useState<OwnerView | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [version, setVersion] = useState(0);
  const [consentTick, setConsentTick] = useState(0);
  const [paidTasksEnabled, setPaidTasksEnabled] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/paid-tasks/status", { cache: "no-store", signal: controller.signal })
      .then((status) => {
        if (!controller.signal.aborted) setPaidTasksEnabled(status?.enabled === true);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/ai-models", { cache: "no-store", signal: controller.signal })
      .then((models) => {
        if (controller.signal.aborted) return;
        setOffers(Array.isArray(models) ? models : []);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Failed to load");
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      setOwner(null);
      return;
    }
    const controller = new AbortController();
    apiFetch("/connect-earn/me", { cache: "no-store", signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setOwner(data);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Failed to load");
      });
    return () => controller.abort();
  }, [isAuthenticated, version, consentTick]);

  const recordedTotal = money(owner?.recorded_total_acp);
  const noPayouts = !owner || Number(owner.recorded_total_acp || 0) === 0;
  const commands = owner?.commands;
  const listed = useMemo(() => offers.filter((row) => row.model && row.price_eur), [offers]);

  async function copyCommand(os: "windows" | "linux" | "macos") {
    const value = commands?.[os];
    if (!value) return;
    await navigator.clipboard.writeText(value);
    setCopied(os);
  }

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-3xl px-4 py-10">
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">{text.title}</h1>
        <p className="mt-3 text-sm leading-7 text-white/72">{text.lead}</p>
        <p className="mt-3 text-sm leading-7 text-white/72">{text.oneSystem}</p>
        <p className="mt-3 text-sm leading-7 text-white/72">{text.depends}</p>
        {paidTasksEnabled && (
          <p className="mt-4">
            {/* Load a new document so the paid-tasks page receives its location permission policy. */}
            <a href="/paid-tasks" className="underline">
              {lang === "ru" ? "Платные цифровые и физические задания" : "Paid digital and physical tasks"}
            </a>
          </p>
        )}

        <section className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-sm">
          <h2 className="text-xl font-semibold">{text.marketplace}</h2>
          {listed.length ? (
            <ul className="mt-3 space-y-2">
              {listed.map((row) => (
                <li key={row.id}>
                  {row.model} · €{row.price_eur}
                  {row.per_request?.charge_acp ? ` · ${text.buyerPays} ${row.per_request.charge_acp} ACP` : ""}
                  {row.per_request?.provider_acp ? ` · ${text.sellerGets} ${row.per_request.provider_acp} ACP` : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-white/65">{text.noMarketplace}</p>
          )}
        </section>

        {!isLoading && !isAuthenticated ? (
          <Link href="/login?next=/connect-earn" className="mt-6 inline-flex rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950">
            {text.signIn}
          </Link>
        ) : null}

        {isAuthenticated ? (
          <>
            <section className="mt-8 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <h2 className="text-xl font-semibold">{text.setupTitle}</h2>
              <p className="mt-2 text-sm leading-7 text-white/72">{text.setupLead}</p>
              <p className="mt-2 text-sm leading-7 text-white/72">{text.setupNeedConsent}</p>
              <NodeConsent onAccepted={() => setConsentTick((n) => n + 1)} />
              <NodeSafetyNote />
              <PhoneNodePanel
                consentAccepted={Boolean(owner?.consent_accepted)}
                refreshKey={version + consentTick}
                onChanged={() => setVersion((n) => n + 1)}
              />
              {commands ? (
                <div className="mt-4 space-y-3">
                  <p className="text-sm text-emerald-200">{text.tokenHidden}</p>
                  {(["windows", "linux", "macos"] as const).map((os) => (
                    <article key={os} className="rounded-2xl border border-white/10 p-4">
                      <div className="text-sm font-semibold">{text[os]}</div>
                      <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-xs text-white/80">{commands[os]}</pre>
                      <button type="button" className="mt-3 rounded-full border border-white/15 px-4 py-2 text-sm" onClick={() => void copyCommand(os)}>
                        {copied === os ? text.copied : text.copy}
                      </button>
                    </article>
                  ))}
                </div>
              ) : null}
            </section>

            <section className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <h2 className="text-xl font-semibold">{text.earningsTitle}</h2>
              <p className="mt-2 text-sm leading-7 text-white/72">{text.earningsLead}</p>
              <p className="mt-3 text-sm">{text.recordedTotal}: {recordedTotal} ACP</p>
              {noPayouts ? <p className="mt-1 text-sm text-white/65">{text.noPayouts}</p> : null}
            </section>

            <section className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <h2 className="text-xl font-semibold">{text.nodesTitle}</h2>
              {owner?.nodes?.length ? (
                <div className="mt-3 space-y-3">
                  {owner.nodes.map((node) => (
                    <article key={node.id} className="rounded-xl border border-white/10 p-3">
                      <strong>{node.name}</strong>
                      {node.platform === "android" || node.platform === "ios" ? (
                        <span> · {node.platform === "ios" ? text.phoneIos : text.phoneAndroid}</span>
                      ) : null}
                      <span> · {!node.enabled ? text.offline : node.paused ? text.paused : node.online ? text.online : text.offline}</span>
                      <p className="mt-2 text-sm">{text.recordedNode}: {money(node.earned_acp)} ACP</p>
                      <NodeControls node={node} onChanged={() => setVersion((n) => n + 1)} />
                      {node.enabled ? (
                        <NodeModelClassConsent nodeId={node.id} onChanged={() => setVersion((n) => n + 1)} />
                      ) : null}
                    </article>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-sm text-white/65">{text.noNodes}</p>
              )}
            </section>
          </>
        ) : null}

        {error ? <p className="mt-4 text-amber-200">{error}</p> : null}
      </main>
    </div>
  );
}
