"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { Navigation } from "@/components/Navigation";
import { DashboardNetworkCharts } from "@/components/DashboardNetworkCharts";
import { agents, strategies, runs } from "@/lib/api";
import { pageCount } from "@/lib/dashboardNetwork";
import { dashboardNetworkByLang } from "@/locales/dashboardNetwork";
import { CabinetConnections } from "./CabinetConnections";
import s from "./page.module.css";

type Stat = { count: number; more: boolean } | null;

const GROUPS: Array<{ id: "workspace" | "market" | "money" | "community"; keys: string[] }> = [
  { id: "workspace", keys: ["devices", "agents", "strategies", "flows", "runs", "onboarding"] },
  { id: "market", keys: ["marketplace", "listings", "orders", "access", "seller", "contracts"] },
  { id: "money", keys: ["billing", "credits", "ledger", "pools", "funds", "analytics", "growth"] },
  { id: "community", keys: ["feed", "notifications", "leaderboards", "reputation", "verticals"] },
];

const HREFS: Record<string, string> = {
  devices: "/dashboard/devices",
  onboarding: "/onboarding",
  feed: "/feed",
  notifications: "/notifications",
  leaderboards: "/leaderboards",
  analytics: "/dashboard/analytics",
  growth: "/growth",
  agents: "/agents",
  strategies: "/strategies",
  verticals: "/verticals",
  pools: "/pools",
  funds: "/funds",
  ledger: "/ledger",
  reputation: "/reputation",
  marketplace: "/marketplace",
  billing: "/billing",
  credits: "/wallet/credits",
  listings: "/listings",
  orders: "/orders",
  access: "/access",
  seller: "/dashboard/seller",
  flows: "/flows",
  runs: "/runs",
  contracts: "/contracts",
};

function formatStat(stat: Stat, unavailable: string, more: string) {
  if (!stat) return unavailable;
  return `${stat.count}${stat.more ? more : ""}`;
}

export default function DashboardPage() {
  const { t, lang } = useLanguage();
  const copy = dashboardNetworkByLang[lang];
  const { isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  const [stats, setStats] = useState<{ agents: Stat; strategies: Stat; runs: Stat; loading: boolean }>({
    agents: null,
    strategies: null,
    runs: null,
    loading: true,
  });

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.push("/login?next=/dashboard");
    }
  }, [isAuthenticated, isLoading, router]);

  useEffect(() => {
    if (isAuthenticated) {
      void loadStats();
    }
  }, [isAuthenticated]);

  const loadStats = async () => {
    try {
      const [agentsData, strategiesData, runsData] = await Promise.all([
        agents.listMine(50),
        strategies.list(50),
        runs.list(50),
      ]);
      setStats({
        agents: pageCount(agentsData),
        strategies: pageCount(strategiesData),
        runs: pageCount(runsData),
        loading: false,
      });
    } catch {
      setStats({ agents: null, strategies: null, runs: null, loading: false });
    }
  };

  if (isLoading || !isAuthenticated) {
    return null;
  }

  return (
    <div className={s.page}>
      <Navigation />
      <div className={`container ${s.shell}`}>
        <header className={s.hero}>
          <div>
            <h1>{t("nav.dashboard")}</h1>
            <p>{copy.overviewLead}</p>
          </div>
        </header>

        <DashboardNetworkCharts />

        <section className={s.stats} aria-label={copy.overview}>
          <div className={s.stat}>
            <span>{t("dashboard.agents")}</span>
            <strong>{stats.loading ? "…" : formatStat(stats.agents, copy.statsUnavailable, copy.more)}</strong>
          </div>
          <div className={s.stat}>
            <span>{t("dashboard.activeStrategies")}</span>
            <strong>{stats.loading ? "…" : formatStat(stats.strategies, copy.statsUnavailable, copy.more)}</strong>
          </div>
          <div className={s.stat}>
            <span>{t("dashboard.runs")}</span>
            <strong>{stats.loading ? "…" : formatStat(stats.runs, copy.statsUnavailable, copy.more)}</strong>
          </div>
        </section>

        <CabinetConnections compact />

        <section className={s.panel}>
          <h2>{copy.shortcuts}</h2>
          <p>{copy.shortcutsLead}</p>
          <div className={s.groups}>
            {GROUPS.map((group) => (
              <div key={group.id} className={s.group}>
                <h3>{copy[group.id]}</h3>
                <div className={s.links}>
                  {group.keys.map((key) => (
                    <a key={key} href={HREFS[key]} className={s.link}>
                      <strong>{t(`dashboardHub.shortcuts.${key}.label`)}</strong>
                      <span>{t(`dashboardHub.shortcuts.${key}.description`) || t("dashboardHub.openFallback")}</span>
                    </a>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className={s.panel}>
          <h2>{t("dashboard.recentActivity")}</h2>
          <p>{t("dashboard.noActivity")}</p>
        </section>
      </div>
    </div>
  );
}
