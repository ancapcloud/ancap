"use client";

import { ShareOffer } from "./ShareOffer";
import { sellerAvailability } from "./sellerAvailability";
import { offerHref } from "./sharedOffer";
import { sharedOfferCopy } from "./sharedOfferCopy";
import { SellerAvailabilityPanel } from "./SellerReadinessPanel";
import { GuestCompute, MarketBanner, SellerGuide } from "./MarketGuide";
import { formatAcp } from "./formatAcp";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState, type MutableRefObject } from "react";
import { recoverySnapshotValid, savedConnectionId, savedPrivateOffer, type SellerRecovery } from "./sellerOnboarding";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { Navigation } from "@/components/Navigation";
import { apiFetch } from "@/lib/api";
import { aiMarket } from "@/locales/aiMarket";
import { Ask, PaidOrders } from "./PaidOrders";
import { paid } from "./paid";
import { WorkflowMarket } from "./WorkflowMarket";
import { Workflow } from "./Workflow";
import { AcceptanceRehearsal } from "./AcceptanceRehearsal";
import { AcceptanceReport } from "./AcceptanceReportView";
import { LocalComparison } from "./LocalComparison";
import { OfferComparison, offerComparisonCopy } from "./OfferComparison";
import { maxComparedOffers, toggleOfferSnapshot, type OfferSnapshot } from "./offerSnapshots";
import { ComputeNodes } from "./ComputeNodes";
import { workflowText } from "./workflowText";
import { BuyerAccess } from "./BuyerAccess";
import { DataScopeControl, useScopeText, type DataScope } from "./DataScope";

type Offer = {
  paid_available?: boolean;
  demand_price_cap_acp?: number | null;
  id: string;
  model: string;
  price_eur: string;
  checked_at: string;
  latency_ms: number;
  per_request: { charge_acp: string; racp_equivalent: string; fee_acp: string; provider_acp: string };
  runtime?: "hosted" | "local";
  check_fresh?: boolean;
};
type Listing = Pick<Offer, "id" | "model" | "price_eur"> & {
  connection_model_matches?: boolean | null;
  paid_enabled?: boolean;
  calls_left?: number;
  daily_limit?: number | null;
  paid_consent_at?: string | null;
  checked_at?: string | null;
  connection_id: string;
  status: "pending" | "published" | "verified" | "failed" | "expired";
};
type Connection = { id: string; name: string; kind: string; credential_stored: boolean };
const HOSTED = ["anthropic", "openai", "perplexity"] as const;
const DEFAULT_MODELS: Record<(typeof HOSTED)[number], string> = {
  anthropic: "claude-sonnet-4-6",
  openai: "gpt-4o-mini",
  perplexity: "sonar",
};
const button = "rounded-xl border border-[var(--border)] px-4 py-2 text-sm font-semibold hover:border-emerald-500 disabled:opacity-50";
const primary = "rounded-xl bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-50";
const card = "min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5";
const muted = "text-sm leading-6 text-[var(--text-muted)]";
const field = "mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3";
const size = 12;

function Seller({ refreshCatalog, onOwned, owner, recoveryRef }: { refreshCatalog: () => void; onOwned: (ids: string[]) => void; owner: string; recoveryRef: MutableRefObject<SellerRecovery | null> }) {
  const { lang } = useLanguage();
  const w = workflowText[lang];
  const c = aiMarket[lang];
  const [connections, setConnections] = useState<Connection[]>([]);
  const [offers, setOffers] = useState<Listing[]>([]);
  const [revision, refresh] = useState(0);
  const [snapshot, setSnapshot] = useState<{ revision: number; receivedAt: number; recoveryValid: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [provider, setProvider] = useState<(typeof HOSTED)[number]>("anthropic");

  const [recovery, setRecovery] = useState<SellerRecovery | null>(
    () => recoveryRef.current?.owner === owner ? recoveryRef.current : null);
  const submitting = useRef(false);
  const active = useRef(false);
  const submission = useRef<AbortController | null>(null);
  useLayoutEffect(() => {
    active.current = true;
    return () => { active.current = false; submission.current?.abort(); };
  }, []);
  function remember(connectionId: string | null) {
    const next = { owner, connectionId };
    recoveryRef.current = next;
    setRecovery(next);
  }
  function forget() {
    if (recoveryRef.current?.owner === owner) recoveryRef.current = null;
    setRecovery(null);
  }

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal, cache: "no-store" as const };
    setLoading(true);
    setError(false);
    Promise.all([apiFetch("/ai-providers", options), apiFetch("/workflow-ops", options)])
      .then(([list, workspace]) => {
        if (controller.signal.aborted) return;
        const recoveryValid = recoverySnapshotValid(workspace, list, owner);
        if (!Array.isArray(list) || !Array.isArray(workspace?.connections) ||
            (workspace.user_id !== undefined && workspace.user_id !== owner) ||
            (recoveryRef.current?.owner === owner && !recoveryValid)) throw new Error("Unconfirmed seller snapshot");
        const hostedConnections = workspace.connections.filter((item: Connection) =>
          HOSTED.includes(item.kind as (typeof HOSTED)[number]) && item.credential_stored);
        const ownedIds = list.map((item: Listing) => item.id);
        setOffers(list);
        setSnapshot({ revision, receivedAt: Date.now(), recoveryValid });
        onOwned(ownedIds);
        setConnections(hostedConnections);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [revision, onOwned, owner, recoveryRef]);

  const snapshotCurrent = !loading && !busy && !error && snapshot?.revision === revision;
  async function mutate(path: string, body?: { [key: string]: unknown }) {
    if (busy || loading || submitting.current) return;
    if (path === "" && (!snapshotCurrent || (recovery && !snapshot?.recoveryValid) ||
      !connections.some(row => row.id === body?.connection_id && !offers.some(offer => offer.connection_id === row.id)))) return;
    // A previous or mismatched snapshot cannot authorize a new provider check
    // or positive call budget. Explicit revoke/stop remains available.
    const positive = path.endsWith("/checks") ||
      (path.endsWith("/budget") && body?.calls !== 0) ||
      (path.endsWith("/consent") && body?.allow_one_call !== false);
    if (positive && (!snapshotCurrent || !offers.some(row =>
      path.startsWith("/" + row.id + "/") && row.connection_model_matches === true))) return;
    submitting.current = true;
    setBusy(true);
    setError(false);
    try {
      await apiFetch("/ai-providers" + path, body
        ? { method: "POST", body: JSON.stringify(body) }
        : { method: "DELETE" });
      refresh(n => n + 1);
      refreshCatalog();
    } catch {
      setError(true);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  async function saveAndList(event: { preventDefault: () => void; currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (!snapshotCurrent || !snapshot?.recoveryValid || recoveryRef.current?.owner === owner || submitting.current) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const name = String(data.get("name") || "").trim();
    const kind = String(data.get("kind") || "anthropic");
    const hosted = HOSTED.includes(kind as (typeof HOSTED)[number]) ? kind as (typeof HOSTED)[number] : "anthropic";
    const model = String(data.get("model") || "").trim() || DEFAULT_MODELS[hosted];
    const price = String(data.get("price") || "");
    const secretInput = form.elements.namedItem("secret") as HTMLInputElement;
    const controller = new AbortController();
    submission.current = controller;
    submitting.current = true;
    remember(null);
    setSnapshot(null);
    setBusy(true);
    setError(false);
    const timeout = window.setTimeout(() => controller.abort(), 45_000);
    try {
      // Keep the secret-bearing body in this synchronous dispatch only.
      // Clear the DOM and FormData before the first network request.
      const connectionRequest = (() => {
        const body = JSON.stringify({ name, kind: hosted, secret: String(data.get("secret") || ""), config: { model }, allow_delivery: false });
        secretInput.value = "";
        data.delete("secret");
        return apiFetch("/workflow-ops/connections", {
          method: "POST", body, signal: controller.signal,
        });
      })();
      const connection = await connectionRequest;
      if (!active.current || controller.signal.aborted) return;
      const id = savedConnectionId(connection, hosted, model, name);
      if (!id || connections.some(row => row.id === id)) throw new Error("Unconfirmed connection");
      remember(id);
      const offer = await apiFetch("/ai-providers", {
        method: "POST", body: JSON.stringify({ connection_id: id, price_eur: price }), signal: controller.signal,
      });
      if (!active.current || controller.signal.aborted) return;
      if (!savedPrivateOffer(offer, id, model)) throw new Error("Unconfirmed private offer");
      forget();
      form.reset();
      refresh(n => n + 1);
      refreshCatalog();
    } catch {
      if (active.current) setError(true);
    } finally {
      window.clearTimeout(timeout);
      if (submission.current === controller) submission.current = null;
      submitting.current = false;
      if (active.current) setBusy(false);
    }
  }

  const available = connections.filter(item => !offers.some(row => row.connection_id === item.id));
  const recoveryReady = snapshotCurrent && snapshot?.recoveryValid === true;
  const recoveryListed = recoveryReady && recovery?.connectionId && offers.some(row => row.connection_id === recovery.connectionId);
  const recoverySaved = recoveryReady && recovery?.connectionId && available.some(row => row.id === recovery.connectionId);
  return <section className={card} id="offers">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-xl font-semibold">{c.mine}</h2>
      <button className={button} disabled={loading || busy} onClick={() => refresh(n => n + 1)}>{c.refresh}</button>
    </div>
    <p className={muted + " my-4"}>{c.guide}</p>
    <a className="font-semibold underline underline-offset-4" href="#offers">+ {c.connect}</a>
    {error && <p role="alert" className="mt-4">{c.error}</p>}
    {(loading || busy) && <p role="status">{c.loading}</p>}
    {recovery && !busy && <div role="status" className="mt-4 grid gap-2 rounded-xl border border-[var(--border)] p-3 text-sm">
      <p>{!recoveryReady ? c.recoveryRefresh : recoveryListed ? c.recoveryListed : recoverySaved ? c.recoverySaved : c.recoveryUnknown}</p>
      {recoveryReady && <button className={button} type="button" onClick={forget}>{c.recoveryNew}</button>}
    </div>}
    <form className="mt-5 grid gap-3" onSubmit={event => void saveAndList(event)}>
      <fieldset disabled={busy || loading || !!recovery} className="grid gap-3 min-w-0">
        <label>{c.connectionName}<input name="name" required maxLength={120} className={field} autoComplete="off" /></label>
        <label>{c.provider}
          <select name="kind" aria-label={c.provider} className={field} value={provider} onChange={event => setProvider(event.target.value as (typeof HOSTED)[number])}>
            <option value="anthropic">Anthropic</option>
            <option value="openai">OpenAI</option>
            <option value="perplexity">Perplexity</option>
          </select>
        </label>
        <label>{c.modelName}<input key={provider} name="model" defaultValue={DEFAULT_MODELS[provider]} required maxLength={100} className={field} /></label>
        <label>{provider === "openai" ? c.openaiKey : provider === "perplexity" ? c.perplexityKey : c.providerKey}<input name="secret" type="password" required maxLength={8192} className={field} autoComplete="off" /></label>
        <label>{c.price}<input name="price" type="number" step="0.01" min="0.01" max="9999999999.99" required className={field} placeholder="0.10" /></label>
        <button disabled={!snapshotCurrent || !snapshot?.recoveryValid || !!recovery} className={primary}>{c.saveAndList}</button>
      </fieldset>
    </form>
    <Link className={muted + " mt-3 inline-block underline"} href="/ai/studio?connect=anthropic">{c.studioOptional}</Link>
    {available.length > 0 && (!recovery || recoveryReady) && <form className="mt-5 grid gap-3" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void mutate("", { connection_id: data.get("connection"), price_eur: data.get("price") });
    }}>
      <label>{c.connection}
        <select key={recoverySaved ? recovery?.connectionId : ""} name="connection" className={field} required defaultValue={recoverySaved ? recovery?.connectionId ?? "" : ""}>
          <option value="" disabled>{c.choose}</option>
          {available.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <label>{c.price}<input name="price" type="number" step="0.01" min="0.01" max="9999999999.99" required className={field} placeholder="0.10" /></label>
      <button disabled={!snapshotCurrent || (!!recovery && !recoveryReady)} className={primary}>{c.add}</button>
    </form>}
    {offers.length > 0 && <p className={muted + " mt-5"}>{c.warning}</p>}
    <div aria-live="polite">
      {offers.map(row => {
        const path = "/" + row.id;
        const canAuthorize = snapshotCurrent && row.connection_model_matches === true;
        const check = (publish: boolean) => mutate(path + "/checks", {
          confirm_provider_call: true, publish_on_success: publish,
        });
        return <fieldset key={row.id} disabled={busy || loading} className="mt-5 grid min-w-0 gap-3 border-t border-[var(--border)] pt-4">
          <div className="break-all font-semibold">{row.model} · €{row.price_eur}</div>
          <div className={muted}>{connections.find(x => x.id === row.connection_id)?.name} · {c[row.status]}</div>
          <SellerAvailabilityPanel row={row} receivedAt={snapshotCurrent && snapshot ? snapshot.receivedAt : null} />
          {snapshotCurrent && sellerAvailability(row)==="ready" && <ShareOffer key={row.id+":"+snapshot?.receivedAt} id={row.id}/>}
          {row.status !== "published" && <button className={button} disabled={!canAuthorize} onClick={() => check(false)}>{c.privateCheck}</button>}
          <button className={primary} disabled={!canAuthorize} onClick={() => check(true)}>{c.publish}</button>
          {row.daily_limit && <div className="flex flex-wrap items-center gap-3">
            <strong>{c.autoRenew} {row.calls_left} / {row.daily_limit} · UTC</strong>
            <button type="button" className={button} onClick={()=>void mutate(path+"/budget",{calls:0})}>{c.stopSales}</button>
          </div>}
          {!row.daily_limit && row.status === "published" && (row.paid_enabled || row.paid_consent_at) && <>
            <p className={muted}>{w.warning}</p>
            {row.paid_consent_at ? <strong>{w.left} · {row.calls_left}</strong> :
              <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
                event.preventDefault();
                const calls = Number(new FormData(event.currentTarget).get("calls"));
                const renew_daily = new FormData(event.currentTarget).has("renew");
                const period = renew_daily ? c.dailyPeriod : "";
                if (window.confirm(w.warning + " " + w.limit + " · " + calls + period)) void mutate(path + "/budget", { calls, renew_daily });
              }}>
                <label>{w.limit}<input className={field} type="number" min="2" max="100" required name="calls" defaultValue="5"/></label>
                {["qwen2.5:3b","qwen2.5:1.5b"].includes(row.model) && <label><input type="checkbox" name="renew"/> {c.dailyQwen}</label>}
                <button className={button} disabled={!canAuthorize}>{w.grant}</button>
              </form>}
            <button className={button} disabled={!row.paid_consent_at && !canAuthorize} onClick={() => {
              if (row.paid_consent_at || window.confirm(paid[lang].warning))
                void mutate(path + "/consent", { allow_one_call: !row.paid_consent_at });
            }}>{row.paid_consent_at ? paid[lang].revoke : paid[lang].allow}</button>
          </>}
          <button className={button} onClick={() => { if (window.confirm(c.confirm)) void mutate(path); }}>{c.remove}</button>
        </fieldset>;
      })}
    </div>
  </section>;
}

export default function AIModels() {
  const { lang } = useLanguage();
  const c = aiMarket[lang];
  const { user, isLoading } = useAuth();
  const recoveryRef = useRef<SellerRecovery | null>(null);
  useLayoutEffect(() => {
    if (recoveryRef.current && recoveryRef.current.owner !== user?.id) recoveryRef.current = null;
  }, [user?.id]);
  const [scope, setScope] = useState<DataScope>("public");
  const scopeText = useScopeText();
  const allowExternal = scope === "public";
  const [updates, updateOrders] = useState(0);
  const [owned, setOwned] = useState<string[]>([]);
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const [runtimeFilter, setRuntimeFilter] = useState<"all" | "hosted" | "local">("all");
  const [searchText, setSearchText] = useState("");
  const [modelQuery, setModelQuery] = useState("");
  const [sortKey, setSortKey] = useState<"price" | "latency" | "freshness">("price");
  const [selectedOffers, setSelectedOffers] = useState<OfferSnapshot[]>([]);
  const compareText = offerComparisonCopy[lang];
  const [result, setResult] = useState<{ key: string; rows: Offer[] | null; error: boolean } | null>(null);
  const activeSearch = allowExternal ? modelQuery : "";
  const validSearchText = !!searchText.trim() && searchText.trim().length <= 80 && !/[\x00-\x1f\x7f\uD800-\uDFFF]/u.test(searchText.trim());
  const query = `/ai-models?offset=${offset}&limit=${size + 1}&runtime=${runtimeFilter}&sort=${sortKey}${activeSearch ? `&q=${encodeURIComponent(activeSearch)}` : ""}`;
  function clearSearch() {
    setSearchText(""); setModelQuery(""); setOffset(0); refresh(n => n + 1);
  }
  function changeScope(next: DataScope) {
    // Never carry search text into a restricted scope or restore a previous
    // public search when switching back. An already sent request cannot be unsent.
    if (next !== "public") clearSearch();
    setScope(next);
  }
  const resultKey = JSON.stringify([query, revision]);
  // Never render offers from the previous page/filter under new controls,
  // even in the render before the effect aborts the previous request.
  const rows = result?.key === resultKey ? result.rows : null;
  const error = result?.key === resultKey && result.error;

  useEffect(() => {
    const controller = new AbortController();
    apiFetch(query, { cache: "no-store", signal: controller.signal })
      .then(items => {
        if (!controller.signal.aborted) setResult({ key: resultKey, rows: items, error: false });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key: resultKey, rows: null, error: true });
      });
    return () => controller.abort();
  }, [query, resultKey]);

  return <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
    <Navigation />
    <main className="mx-auto max-w-6xl px-4 py-10 sm:py-14">
      <Link href="/ai/workflows" className={muted}>← {c.workflows}</Link>
      <MarketBanner />
      <Link href="/ai/reports" className="my-4 block rounded-xl border border-emerald-500/40 p-4">{lang === "ru" ? "Заказать разбор корзины или оценку заказов · €4,90" : "Get a checkout review or lead assessment · €4.90"}</Link>
      <DataScopeControl value={scope} change={changeScope} />
      {allowExternal && user && <ComputeNodes key={"compute:" + user.id} />}
      {user && <a className="mt-4 inline-block underline" href="#orders">{paid[lang].orders} ↓</a>}
      {allowExternal && user && <div className="mt-6"><BuyerAccess key={user.id} /></div>}

      <div className="mt-9 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <section id="catalog" className="min-w-0 scroll-mt-24">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">{c.public}</h2>
            <div className="flex flex-wrap items-center gap-2">
              {selectedOffers.length > 0 && <a className="text-sm underline" href="#offer-comparison">{compareText.title} ({selectedOffers.length})</a>}
              <button className={button} onClick={() => refresh(n => n + 1)}>{c.refresh}</button>
            </div>
          </div>
          <p className={muted + " mb-4"}>{c.catalogLead}</p>
          <form className="mb-4 space-y-2" onSubmit={event => {
            event.preventDefault();
            const value=searchText.trim();
            if (!allowExternal || !validSearchText) return;
            setModelQuery(value); setSearchText(value); setOffset(0); refresh(n => n + 1);
          }}>
            <label className="block text-sm">{c.modelSearch}
              <input type="text" className={field} value={searchText} maxLength={80}
                disabled={!allowExternal} autoComplete="off" onChange={event => setSearchText(event.target.value)} />
            </label>
            <p className={muted}>{allowExternal ? c.modelSearchHint : c.modelSearchBlocked}</p>
            <div className="flex flex-wrap gap-2">
              <button type="submit" className={button} disabled={!allowExternal || !validSearchText}>{c.modelSearchSubmit}</button>
              <button type="button" className={button} disabled={!allowExternal || (!activeSearch && !searchText)} onClick={clearSearch}>{c.modelSearchClear}</button>
            </div>
            {activeSearch && <p className="break-all text-sm" role="status">{c.modelSearchApplied}: {activeSearch}</p>}
          </form>
          <div className="mb-4 flex flex-wrap gap-3 text-sm">
            <label>{c.runtimeFilter} <select aria-label={c.runtimeFilter} className={field} value={runtimeFilter} onChange={event => { setOffset(0); setRuntimeFilter(event.target.value as "all" | "hosted" | "local"); refresh(n => n + 1); }}>
              <option value="all">{c.runtimeAll}</option>
              <option value="hosted">{c.runtimeHosted}</option>
              <option value="local">{c.runtimeLocal}</option>
            </select></label>
            <label>{c.sortBy} <select aria-label={c.sortBy} className={field} value={sortKey} onChange={event => { setOffset(0); setSortKey(event.target.value as "price" | "latency" | "freshness"); refresh(n => n + 1); }}>
              <option value="price">{c.sortPrice}</option>
              <option value="latency">{c.sortLatency}</option>
              <option value="freshness">{c.sortFreshness}</option>
            </select></label>
          </div>
          <p className={muted + " mb-4"}>{c.catalogFilterHint}</p>
          {error ? <p role="alert">{c.error}</p> : !rows ? <p role="status">{c.loading}</p> :
            !rows.length ? <div className={card}>
              <p>{activeSearch && offset === 0 ? c.modelSearchNone : runtimeFilter !== "all" && offset === 0 ? c.catalogNoMatch : c.empty}</p>
              <p className={muted + " mt-2"}>{activeSearch && offset === 0 ? c.modelSearchReset : runtimeFilter !== "all" && offset === 0 ? c.catalogResetHint : c.emptyHint}</p>
              {!user && <Link className={primary + " mt-4 inline-block"} href="/login?next=%2Fai%2Fmodels">{c.login}</Link>}
            </div> :
            <div className="grid gap-4 sm:grid-cols-2">
              {rows.slice(0, size).map(row => {
                const cost = row.per_request;
                const stale = row.check_fresh === false;
                const inComparison = selectedOffers.some(item => item.id === row.id);
                const orderable = Boolean(allowExternal && row.paid_available && !stale);
                return <article className={card} key={row.id}>
                  <h3 className="break-all text-lg font-semibold">{row.model}</h3>
                  <p className={muted}>{(row.runtime || "hosted") === "local" ? c.runtimeLocal : c.runtimeHosted}</p>
                  <span className={orderable ? "text-sm text-teal-500" : muted}>
                    {!allowExternal ? scopeText.unavailable : stale ? c.checkExpired : orderable ? c.available : c.estimateOnly}
                  </span>
                  <p className="mt-4 text-3xl font-semibold tabular-nums">€{row.price_eur}</p>
                  <p className={muted}>{c.price} · {formatAcp(cost.charge_acp)} ACP</p>
                  {row.demand_price_cap_acp != null && <p className={muted}>{c.demandLead} {row.demand_price_cap_acp} {c.demandTail}</p>}
                  <p className={muted}>{c.equiv} · {formatAcp(cost.racp_equivalent)} rACP</p>
                  <dl className="my-4 space-y-2 border-y border-[var(--border)] py-4 text-sm">
                    <div className="flex flex-wrap justify-between gap-1"><dt>{c.fee}</dt><dd>{formatAcp(cost.fee_acp)} ACP</dd></div>
                    <div className="flex flex-wrap justify-between gap-1"><dt>{c.share}</dt><dd>{formatAcp(cost.provider_acp)} ACP</dd></div>
                  </dl>
                  <p className={muted}>{c.checked} · {row.latency_ms} {c.ms}<br />{new Date(row.checked_at).toLocaleString(lang)}</p>
                  <button type="button" className={button + " mt-3"} aria-pressed={inComparison}
                    disabled={!inComparison && selectedOffers.length >= maxComparedOffers}
                    onClick={() => {
                      const selectedAt = new Date().toISOString();
                      setSelectedOffers(items => toggleOfferSnapshot(items, row, selectedAt));
                    }}>{inComparison ? compareText.remove : compareText.add}</button>
                  {orderable && row.check_fresh===true && offerHref(row.id) && <Link className={button+" mt-3 inline-block"} href={offerHref(row.id)!}>{sharedOfferCopy[lang].open}</Link>}
                  {allowExternal && !user && orderable && <Link className={primary + " mt-4 inline-block"} href="/login?next=%2Fai%2Fmodels%23catalog">{c.loginOrder}</Link>}
                  {user && owned.includes(row.id) && <p className={muted + " mt-4"}>{c.ownOffer}</p>}
                  {user && !owned.includes(row.id) && !orderable && <p className={muted + " mt-4"}>{stale ? c.checkExpired : c.notOpen}</p>}
                  {allowExternal && user && orderable && !owned.includes(row.id) && <Ask key={"ask:" + user.id + ":" + row.id} id={row.id} model={row.model} price={row.price_eur} amount={cost.charge_acp} done={() => updateOrders(n => n + 1)} />}
                </article>;
              })}
            </div>}
          <div className="mt-4 flex gap-3">
            {offset > 0 && <button className={button} onClick={() => { setOffset(offset - size); refresh(n => n + 1); }}>{c.prev}</button>}
            {rows && rows.length > size && <button className={button} onClick={() => { setOffset(offset + size); refresh(n => n + 1); }}>{c.next}</button>}
          </div>
          <OfferComparison selected={selectedOffers}
            remove={id => setSelectedOffers(items => items.filter(item => item.id !== id))}
            clear={() => setSelectedOffers([])} />
          {allowExternal && user && rows && <Workflow ownerId={user.id} key={"workflow:" + user.id} offers={rows.slice(0,size).filter(row => row.paid_available && row.check_fresh !== false && !owned.includes(row.id))} comparisonIds={selectedOffers.map(o=>o.id)} done={() => updateOrders(n => n + 1)} />}
          <LocalComparison key={"comparison:" + (user?.id || "guest")} />
          <AcceptanceRehearsal key={"rehearsal:" + (user?.id || "guest")} />
          <AcceptanceReport key={"acceptance:" + (user?.id || "guest")} />
        </section>
        {allowExternal && (user ? <Seller key={user.id} owner={user.id} recoveryRef={recoveryRef} onOwned={setOwned} refreshCatalog={() => { setOffset(0); refresh(n => n + 1); }} /> :
          !isLoading && <div className="grid gap-3">
            <Link className={primary} href="/login?next=%2Fai%2Fmodels%23catalog">{c.loginOrder}</Link>
            <Link className={button} href="/login?next=%2Fai%2Fmodels">{c.login}</Link>
          </div>)}
      </div>
      {allowExternal && !user && !isLoading && <GuestCompute />}
      {allowExternal && <><SellerGuide signed={!!user} />
      <div id="recipes" className="scroll-mt-24">
        <WorkflowMarket key={user?.id||"guest"} signed={!!user} revision={updates} changed={()=>updateOrders(n=>n+1)}/>
      </div></>}
      {user && <PaidOrders key={"orders:" + user.id} revision={updates} />}
    </main>
  </div>;
}
