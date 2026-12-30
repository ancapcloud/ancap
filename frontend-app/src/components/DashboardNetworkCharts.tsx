"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import {
  dashboardNetworkView,
  formatRam,
  sampleFromView,
  type LiveSample,
  type NetworkPublic,
} from "@/lib/dashboardNetwork";
import { dashboardNetworkByLang } from "@/locales/dashboardNetwork";
import s from "./DashboardNetworkCharts.module.css";

const POLL_MS = 20000;
const HISTORY_LIMIT = 24;

function showCount(value: number | null, unavailable: string) {
  return value === null ? unavailable : String(value);
}

function series(
  history: LiveSample[],
  key: keyof Pick<LiveSample, "online" | "idle" | "cpu_threads" | "gpus" | "free_ram_mb">,
  scale = 1,
) {
  return history
    .filter((row) => row[key] !== null)
    .map((row) => ({
      time: new Date(row.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      value: Number(((row[key] as number) / scale).toFixed(scale === 1 ? 0 : 1)),
    }));
}

function Spark({
  data,
  color,
  empty,
}: {
  data: { time: string; value: number }[];
  color: string;
  empty: string;
}) {
  if (!data.length) return <p className={s.empty}>{empty}</p>;
  return (
    <div className={s.sparkBox}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
          <XAxis dataKey="time" hide />
          <YAxis allowDecimals tick={{ fill: "var(--text-muted)", fontSize: 11 }} width={44} />
          <Tooltip
            contentStyle={{
              background: "var(--bg-card)",
              border: "1px solid var(--border)",
              borderRadius: 12,
              color: "var(--text)",
            }}
          />
          <Area type="monotone" dataKey="value" stroke={color} fill={color} fillOpacity={0.18} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DashboardNetworkCharts() {
  const { lang } = useLanguage();
  const c = dashboardNetworkByLang[lang];
  const [data, setData] = useState<NetworkPublic | null>(null);
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [history, setHistory] = useState<LiveSample[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    let fetching = false;

    async function refresh() {
      if (fetching || document.hidden) return;
      fetching = true;
      try {
        const payload = (await apiFetch("/compute/network-public", {
          cache: "no-store",
          signal: controller.signal,
        })) as NetworkPublic;
        if (controller.signal.aborted) return;
        const view = dashboardNetworkView(payload);
        setData(payload);
        setFailed(false);
        setLoaded(true);
        if (view.measured) {
          setHistory((prev) => [...prev, sampleFromView(view)].slice(-HISTORY_LIMIT));
        }
      } catch {
        if (!controller.signal.aborted) {
          setFailed(true);
          setLoaded(true);
          setData(null);
        }
      } finally {
        fetching = false;
      }
    }

    void refresh();
    const timer = window.setInterval(refresh, POLL_MS);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, []);

  const view = dashboardNetworkView(failed ? null : data);
  const reserveLabel =
    view.reserve === "sufficient"
      ? c.reserveSufficient
      : view.reserve === "thin"
        ? c.reserveThin
        : c.reserveUnknown;

  const nodeSeries = useMemo(
    () =>
      history
        .filter((row) => row.online !== null && row.idle !== null)
        .map((row) => ({
          time: new Date(row.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
          online: row.online,
          idle: row.idle,
        })),
    [history],
  );

  return (
    <section className={s.section} aria-labelledby="dashboard-network-title">
      <div className={s.header}>
        <div>
          <p className={s.eyebrow}>{c.eyebrow}</p>
          <h2 id="dashboard-network-title" className={s.title}>{c.title}</h2>
          <p className={s.lead}>{c.lead}</p>
        </div>
        <span className={failed || !view.measured ? s.badgeMuted : s.badgeLive}>
          {failed || !view.measured ? c.unavailable : c.live}
        </span>
      </div>

      {!loaded ? <p className={s.lead}>{c.loading}</p> : null}

      <ul className={s.metrics}>
        <li>
          <span>{c.online}</span>
          <strong>{showCount(view.online, c.unavailable)}</strong>
        </li>
        <li>
          <span>{c.idle}</span>
          <strong>{showCount(view.idle, c.unavailable)}</strong>
        </li>
        <li>
          <span>{c.cpu}</span>
          <strong>{showCount(view.cpu_threads, c.unavailable)}</strong>
        </li>
        <li>
          <span>{c.ram}</span>
          <strong>{view.free_ram_mb === null ? c.unavailable : formatRam(view.free_ram_mb)}</strong>
        </li>
        <li>
          <span>{c.gpus}</span>
          <strong>{showCount(view.gpus, c.unavailable)}</strong>
        </li>
        <li>
          <span>{c.reserve}</span>
          <strong>{reserveLabel}</strong>
        </li>
      </ul>

      <div className={s.charts}>
        <article className={s.chartCard}>
          <h3>{c.nodesChart}</h3>
          <p className={s.caption}>{c.history}</p>
          {nodeSeries.length ? (
            <div className={s.chartBox}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={nodeSeries} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                  <XAxis dataKey="time" tick={{ fill: "var(--text-muted)", fontSize: 11 }} minTickGap={24} />
                  <YAxis allowDecimals={false} tick={{ fill: "var(--text-muted)", fontSize: 11 }} width={32} />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border)",
                      borderRadius: 12,
                      color: "var(--text)",
                    }}
                  />
                  <Area type="monotone" dataKey="online" name={c.online} stroke="#52dfb9" fill="rgba(82,223,185,0.22)" />
                  <Area type="monotone" dataKey="idle" name={c.idle} stroke="#a69ae9" fill="rgba(166,154,233,0.18)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className={s.empty}>{c.unavailable}</p>
          )}
        </article>

        <article className={s.chartCard}>
          <h3>{c.capacityChart}</h3>
          <p className={s.caption}>{c.history}</p>
          <div className={s.sparkGrid}>
            <div>
              <p className={s.sparkLabel}>{c.cpu}: {showCount(view.cpu_threads, c.unavailable)}</p>
              <Spark data={series(history, "cpu_threads")} color="#52dfb9" empty={c.unavailable} />
            </div>
            <div>
              <p className={s.sparkLabel}>{c.gpus}: {showCount(view.gpus, c.unavailable)}</p>
              <Spark data={series(history, "gpus")} color="#a69ae9" empty={c.unavailable} />
            </div>
            <div>
              <p className={s.sparkLabel}>
                {c.ram}: {view.free_ram_mb === null ? c.unavailable : formatRam(view.free_ram_mb)}
              </p>
              <Spark data={series(history, "free_ram_mb", 1024)} color="#7dd3fc" empty={c.unavailable} />
            </div>
          </div>
        </article>
      </div>

      <p className={s.models}>
        {c.models}: {view.models.length ? view.models.join(", ") : view.measured ? c.noModels : c.unavailable}
      </p>
      <p className={s.note}>{c.rate}. {c.free}</p>
    </section>
  );
}
