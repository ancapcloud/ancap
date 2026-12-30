"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { solutionPortfolio, portfolioByLang, workflowArea } from "@/lib/solutionPortfolio";
import { positioningByLang } from "@/locales/positioning";
import { aiMarket } from "@/locales/aiMarket";
import { hubGuide } from "../hubGuide";
import { Navigation } from "@/components/Navigation";
import { useLanguage } from "@/components/LanguageProvider";
import { catalogPriceLabel, type WorkflowBundle, type WorkflowTemplate } from "@/lib/workflowStore";
import { qualityContractFor, QUALITY_NOTE } from "@/lib/workflowSamples";
import { servicePriceLabel } from "@/lib/servicePrice";
import { WorkflowChoiceButtons, WorkflowDiscoveryPanel, useWorkflowShortlist } from "@/components/workflow/WorkflowDiscoveryPanel";
import w from "./WorkflowsCatalog.module.css";

const PREMIUM_SLUGS = [
  "token-launch-audit-pack",
  "exchange-listing-submission-pack",
  "kol-telegram-campaign-builder",
  "token-risk-report-pro",
  "agent-api-readiness-pack",
  "ai-iso-governance-readiness-pack",
];

export function WorkflowsCatalog({
  workflows,
  bundles,
  isFallback = false,
}: {
  workflows: WorkflowTemplate[];
  bundles: WorkflowBundle[];
  isFallback?: boolean;
}) {
  const { t, lang } = useLanguage();
  const shortlist = useWorkflowShortlist(workflows);
  const c = positioningByLang[lang];
  const p = portfolioByLang[lang];
  const params = useSearchParams();
  const [query, setQuery] = useState(params?.get("q") ?? "");
  const [tag, setTag] = useState(params?.get("tag") ?? "");
  const tags = Array.from(new Set(workflows.flatMap(item => item.tags))).filter(Boolean).sort();
  const requestedArea = params?.get("area");
  const [area, setArea] = useState(requestedArea && (requestedArea === "all" || solutionPortfolio.some(item => item.id === requestedArea)) ? requestedArea : "crypto");
  const isFiltering = Boolean(tag) || area !== "all" || query.trim().length > 0;
  const visibleWorkflows = workflows.filter(workflow => {
    const text = [workflow.title, workflow.summary, workflow.description, workflow.category, ...workflow.tags].join(" ").toLocaleLowerCase();
    return (!tag || workflow.tags.includes(tag)) && (area === "all" || workflowArea(workflow.category) === area) && text.includes(query.trim().toLocaleLowerCase());
  });
  const premiumWorkflows = workflows.filter((workflow) => PREMIUM_SLUGS.includes(workflow.slug));
  const steps = [
    [t("workflowsPage.step1Title"), t("workflowsPage.step1Text")],
    [t("workflowsPage.step2Title"), t("workflowsPage.step2Text")],
    [t("workflowsPage.step3Title"), t("workflowsPage.step3Text")],
    [t("workflowsPage.step4Title"), t("workflowsPage.step4Text")],
  ] as const;

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-[1440px] px-4 py-14 sm:px-6 lg:px-10">
        {isFallback && <p role="status" className="mb-6 rounded-xl border border-amber-300/25 bg-amber-300/5 p-4 text-sm text-[var(--text-muted)]">{{
          en: "The live catalog could not be confirmed. Reference offers are shown; confirm availability and price before paying.",
          ru: "Живой каталог не подтверждён. Показаны справочные предложения; перед оплатой проверьте доступность и цену.",
          uk: "Живий каталог не підтверджено. Показано довідкові пропозиції; перед оплатою перевірте доступність і ціну.",
          de: "Der Live-Katalog konnte nicht bestätigt werden. Referenzangebote werden angezeigt; Verfügbarkeit und Preis vor der Zahlung prüfen.",
          "zh-Hant": "無法確認即時目錄。目前顯示參考方案；付款前請確認供應情況與價格。",
        }[lang]}</p>}
        <section className="mb-10 rounded-3xl border border-white/10 bg-white/[0.03] p-6 sm:p-8">
          <div className="mb-3 inline-flex rounded-full border border-emerald-400/25 bg-emerald-400/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
            {t("workflowsPage.kicker")}
          </div>
          <h1 className="max-w-4xl text-3xl font-semibold tracking-[-0.04em] sm:text-5xl">
            {t("workflowsPage.title")}
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-7 text-white/70 sm:text-base">
            {t("workflowsPage.lead")}
          </p>
          <div className={w.heroActions}>
            <div>
              <p className={w.groupLabel}>{t("workflowsPage.actionPrimary")}</p>
              <div className={w.primaryRow}>
                <Link href="/dashboard" className={w.primary}>{t("workflowsPage.openDashboard")}</Link>
                <Link href="/dashboard/seller" className={w.secondarySoft}>{t("workflowsPage.publishWorkflow")}</Link>
              </div>
            </div>
            <div>
              <p className={w.groupLabel}>{t("workflowsPage.actionMore")}</p>
              <div className={w.secondaryRow}>
                <Link href="/ai" className={w.quiet}>ANCAP AI</Link>
                <Link href="/ai/studio" className={w.quiet}>{t("positioning.studio")}</Link>
                <Link href="/ai/models" className={w.quiet}>{aiMarket[lang].title}</Link>
                <Link href="/ai/reports" className={w.quiet}>{hubGuide[lang].reports}</Link>
                <Link href="/pricing" className={w.quiet}>{t("workflowsPage.pricing")}</Link>
                <Link href="/sample-reports/token-risk-report-pro" className={w.quiet}>{t("workflowsPage.sampleReport")}</Link>
                <a href="/api/docs" className={w.quiet}>{t("workflowsPage.apiDocs")}</a>
              </div>
            </div>
          </div>
        </section>

        <WorkflowDiscoveryPanel workflows={workflows} shortlist={shortlist} isFallback={isFallback} />
        <section className="mb-10 grid gap-4 md:grid-cols-4">
          {steps.map(([title, text]) => (
            <div key={title} className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
              <div className="text-sm font-semibold text-white/90">{title}</div>
              <p className="mt-2 text-sm leading-6 text-white/62">{text}</p>
            </div>
          ))}
        </section>

        {!isFiltering && premiumWorkflows.length > 0 && (
          <section className="mb-10 rounded-3xl border border-emerald-400/20 bg-emerald-400/[0.05] p-6">
            <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
              <div>
                <div className="text-xs uppercase tracking-[0.18em] text-emerald-200/75">{t("workflowsPage.premiumKicker")}</div>
                <h2 className="mt-2 text-2xl font-semibold tracking-[-0.03em]">{t("workflowsPage.premiumTitle")}</h2>
              </div>
              <Link href="/token-snapshot" className="rounded-full border border-emerald-400/30 px-4 py-2 text-sm font-semibold text-emerald-200 transition hover:border-emerald-300 hover:text-emerald-100">
                {t("workflowsPage.startFreeSnapshot")}
              </Link>
            </div>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {premiumWorkflows.map((workflow) => (
                <article key={workflow.slug} className="rounded-2xl border border-white/10 bg-black/15 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex flex-wrap gap-2">
                      <span className="rounded-full border border-emerald-400/25 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-200">
                        {workflow.category}
                      </span>
                      <span className="rounded-full border border-sky-300/25 bg-sky-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-sky-100">
                        {t("workflowsPage.slaMinutes").replace("{n}", String(workflow.estimated_time_minutes || 15))}
                      </span>
                      <span className="rounded-full border border-violet-300/25 bg-violet-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-violet-100">
                        {t("workflowsPage.verifiedByAncap")}
                      </span>
                    </div>
                    <span className="text-right text-sm font-semibold text-emerald-300">
                      {servicePriceLabel(workflow) || catalogPriceLabel(workflow)}
                    </span>
                  </div>
                  <h3 className="mt-4 text-xl font-semibold tracking-[-0.02em]">{workflow.title}</h3>
                  <p className="mt-3 text-sm leading-6 text-white/68">{workflow.summary}</p>
                  <div className="mt-5 flex flex-wrap gap-2">
                    <Link prefetch={false} href={`/ai/run/${workflow.slug}`} className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:opacity-90">
                      {t("workflowsPage.buyWorkflow")}
                    </Link>
                    <Link prefetch={false} href={`/sample-reports/${workflow.slug}`} className="rounded-full border border-white/15 px-4 py-2 text-sm font-semibold text-white/80 transition hover:border-white/25 hover:text-white">
                      {t("workflowsPage.sampleOutput")}
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          </section>
        )}

        <section className="mb-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="text-xs uppercase tracking-[0.18em] text-white/45">{t("workflowsPage.coreLoopKicker")}</div>
            <div className="mt-3 text-lg font-semibold">{t("workflowsPage.coreLoopTitle")}</div>
            <p className="mt-3 text-sm leading-6 text-white/65">{t("workflowsPage.coreLoopText")}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="text-xs uppercase tracking-[0.18em] text-white/45">{t("workflowsPage.buyersKicker")}</div>
            <div className="mt-3 text-lg font-semibold">{t("workflowsPage.buyersTitle")}</div>
            <p className="mt-3 text-sm leading-6 text-white/65">{t("workflowsPage.buyersText")}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="text-xs uppercase tracking-[0.18em] text-white/45">{t("workflowsPage.monetizationKicker")}</div>
            <div className="mt-3 text-lg font-semibold">{t("workflowsPage.monetizationTitle")}</div>
            <p className="mt-3 text-sm leading-6 text-white/65">{t("workflowsPage.monetizationText")}</p>
          </div>
        </section>

        {!isFiltering && bundles.length > 0 && (
          <section className="mb-10">
            <div className="mb-4 flex items-end justify-between gap-4">
              <div>
                <div className="text-xs uppercase tracking-[0.18em] text-white/45">{t("workflowsPage.bundlesKicker")}</div>
                <h2 className="mt-2 text-2xl font-semibold tracking-[-0.03em]">{t("workflowsPage.bundlesTitle")}</h2>
              </div>
              <div className="text-sm text-white/45">{t("workflowsPage.bundlesAside")}</div>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              {bundles.map((bundle) => (
                <article key={bundle.slug} className="rounded-3xl border border-emerald-400/20 bg-emerald-400/[0.06] p-6">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap gap-2">
                      <span className="rounded-full border border-emerald-400/25 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-200">
                        {bundle.category}
                      </span>
                      <span className="rounded-full border border-violet-300/25 bg-violet-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-violet-100">
                        {t("workflowsPage.verifiedByAncap")}
                      </span>
                    </div>
                    <span className="text-sm font-semibold text-emerald-300">
                      {catalogPriceLabel(bundle)} ·{" "}
                      {bundle.discount_percent > 0
                        ? t("workflowsPage.bundleDiscount").replace("{n}", String(bundle.discount_percent))
                        : t("workflowsPage.premiumPack")}
                    </span>
                  </div>
                  <h3 className="text-2xl font-semibold tracking-[-0.03em]">{bundle.title}</h3>
                  <p className="mt-3 text-sm leading-6 text-white/72">{bundle.description}</p>
                  <div className="mt-4 text-sm text-white/50">
                    {t("workflowsPage.estimatedBundle")
                      .replace("{minutes}", String(bundle.estimated_time_minutes))
                      .replace("{count}", String(bundle.workflow_slugs.length))}
                  </div>
                  <ul className="mt-4 grid gap-2 text-sm text-white/75 sm:grid-cols-2">
                    {bundle.output_items.map((item) => (
                      <li key={item} className="flex items-center gap-2">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-6 flex flex-wrap gap-3">
                    <Link prefetch={false} href={`/ai/bundles/${bundle.slug}`} className="rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:opacity-90">
                      {t("workflowsPage.openBundle")}
                    </Link>
                    <Link href="/wallet/credits" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
                      {t("workflowsPage.checkCredits")}
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          </section>
        )}

        <section>
          <div className="mb-4 flex items-end justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-white/45">{t("workflowsPage.catalogKicker")}</div>
              <h2 className="mt-2 text-2xl font-semibold tracking-[-0.03em]">{t("workflowsPage.catalogTitle")}</h2>
            </div>
            <div className="text-sm text-white/45">{t("workflowsPage.catalogAside")}</div>
          </div>

          <div className="mb-6 flex flex-wrap gap-3">
            <label className="flex min-w-0 flex-1 flex-col gap-2 text-sm text-white/70">
              {c.search}<input value={query} onChange={event => setQuery(event.target.value)} type="search" className="rounded-xl border border-white/20 bg-[var(--bg-card)] px-4 py-3 text-[var(--text)]" />
            </label>
            <label className="flex min-w-0 flex-col gap-2 text-sm text-white/70">
              {c.solutions}<select value={area} onChange={event => setArea(event.target.value)} className="max-w-full rounded-xl border border-white/20 bg-[var(--bg-card)] px-4 py-3 text-[var(--text)]">
                <option value="all">{c.all}</option>
                {solutionPortfolio.map((item, index) => <option key={item.id} value={item.id}>{p.areas[index].title}</option>)}
              </select>
            </label>
          </div>
          <div id="catalog-selection" className="mb-5 flex flex-wrap items-center gap-4">
            <label>
              {{ en: "Topic", ru: "Тема", uk: "Тема", de: "Thema", "zh-Hant": "主題" }[lang]}{" "}
              <select className="rounded-lg bg-[var(--bg-card)] p-2" value={tag} onChange={event => setTag(event.target.value)}>
                <option value="">{c.all}</option>
                {tag && !tags.includes(tag) && <option value={tag}>{tag}</option>}
                {tags.map(value => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <a className="text-emerald-300 underline" href={`?${new URLSearchParams({ area, q: query.trim(), tag })}#catalog-selection`}>
              {{ en: "Link to selection", ru: "Ссылка на подборку", uk: "Посилання на добірку", de: "Link zur Auswahl", "zh-Hant": "此選集的連結" }[lang]}
            </a>
          </div>
          {visibleWorkflows.length === 0 && <p role="status" className="py-8 text-white/70">{c.empty}</p>}
          {solutionPortfolio.map((group, index) => {
            const grouped = visibleWorkflows.filter(workflow => workflowArea(workflow.category) === group.id);
            if (grouped.length === 0) return null;
            return <section key={group.id} className="mb-10" aria-labelledby={`catalog-${group.id}`}>
              <h3 id={`catalog-${group.id}`} className="mb-4 text-xl font-semibold">{p.areas[index].title} <span className="text-sm font-normal text-white/45">({grouped.length})</span></h3>
              {group.kind !== "core" && <p className="mb-5 rounded-xl border border-white/10 p-4 text-sm leading-6 text-[var(--text-muted)]"><strong>{p.kinds[group.kind]}. </strong>{c.portfolioNote}</p>}
              <div className="grid gap-5 lg:grid-cols-2 xl:grid-cols-3">
            {grouped.map((workflow) => (
              <article key={workflow.slug} className="max-md:[content-visibility:auto] max-md:[contain-intrinsic-size:auto_560px] flex h-full flex-col rounded-3xl border border-white/10 bg-white/[0.03] p-6">
                <div className="mb-4 flex items-center justify-between gap-3">
                  <span className="rounded-full border border-white/12 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.18em] text-white/55">
                    {workflow.category}
                  </span>
                  <span className="text-sm font-semibold text-emerald-300">
                    {servicePriceLabel(workflow) || catalogPriceLabel(workflow)}
                  </span>
                </div>
                <h3 className="text-xl font-semibold tracking-[-0.02em]">{workflow.title}</h3>
                <WorkflowChoiceButtons workflow={workflow} shortlist={shortlist} />
                <p className="mt-3 flex-1 text-sm leading-6 text-white/68">{workflow.description.replace(/wACP/g, "ACP")}</p>
                {qualityContractFor(workflow.slug, workflow.output_items).length > 0 && (
                  <div className="mt-4 rounded-2xl border border-white/10 bg-black/15 p-3">
                    <div className="text-xs uppercase tracking-[0.18em] text-white/45">Quality contract</div>
                    <ul className="mt-2 space-y-1 text-sm text-white/75">
                      {qualityContractFor(workflow.slug, workflow.output_items).map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                    <p className="mt-2 text-xs leading-5 text-white/50">{QUALITY_NOTE}</p>
                  </div>
                )}
                <div className="mt-4 text-sm text-white/50">
                  {t("workflowsPage.estimatedTime").replace("{minutes}", String(workflow.estimated_time_minutes))}
                </div>
                <ul className="mt-4 space-y-2 text-sm text-white/75">
                  {workflow.output_items.map((item) => (
                    <li key={item} className="flex items-center gap-2">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-6 flex flex-wrap gap-3">
                  <Link prefetch={false} href={`/ai/run/${workflow.slug}`} className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:opacity-90">
                    {t("workflowsPage.openWorkflow")}
                  </Link>
                  <Link prefetch={false} href={`/sample-reports/${workflow.slug}`} className="rounded-full border border-white/15 px-4 py-2 text-sm font-semibold text-white/80 transition hover:border-white/25 hover:text-white">
                    {t("workflowsPage.sampleOutput")}
                  </Link>
                  <Link href="/ai/runs" className="rounded-full border border-white/15 px-4 py-2 text-sm font-semibold text-white/80 transition hover:border-white/25 hover:text-white">
                    {t("workflowsPage.viewRuns")}
                  </Link>
                </div>
              </article>
            ))}
              </div>
            </section>;
          })}
        </section>

        <section className="mt-10 rounded-3xl border border-sky-300/15 bg-sky-400/[0.055] p-6">
          <div className="text-xs uppercase tracking-[0.18em] text-sky-100/75">{t("workflowsPage.agentsKicker")}</div>
          <h2 className="mt-3 text-2xl font-semibold tracking-[-0.03em]">{t("workflowsPage.agentsTitle")}</h2>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-white/70">{t("workflowsPage.agentsLead")}</p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link href="/dashboard/seller" className="rounded-full bg-sky-300 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:opacity-90">
              {t("workflowsPage.sellerDashboard")}
            </Link>
            <a href="/agent-products.json" className="rounded-full border border-sky-300/25 px-5 py-2.5 text-sm font-semibold text-sky-100 transition hover:border-sky-200/45 hover:text-white">
              {t("workflowsPage.agentProductJson")}
            </a>
            <Link href="/proof-center" className="rounded-full border border-white/15 px-5 py-2.5 text-sm font-semibold text-white/85 transition hover:border-white/30 hover:text-white">
              {t("workflowsPage.proofCenter")}
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}
