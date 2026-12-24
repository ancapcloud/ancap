"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { publicPowerView, type NetworkPublic } from "@/lib/homeNetworkPower";
import { homeNetworkPowerByLang } from "@/locales/homeNetworkPower";
import s from "./HomeNetworkPower.module.css";

function formatRam(mb: number) {
  if (mb >= 1024) return `${(mb / 1024).toFixed(mb % 1024 === 0 ? 0 : 1)} GiB`;
  return `${mb} MiB`;
}

export function HomeNetworkPower() {
  const { lang } = useLanguage();
  const c = homeNetworkPowerByLang[lang];
  const [data, setData] = useState<NetworkPublic | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/compute/network-public", { cache: "no-store", signal: controller.signal })
      .then((payload) => {
        if (!controller.signal.aborted) setData(payload as NetworkPublic);
      })
      .catch(() => {
        if (!controller.signal.aborted) setData(null);
      });
    return () => controller.abort();
  }, []);

  const view = publicPowerView(data);
  const show = (value: number | null) => (value === null ? c.unknown : String(value));
  const reserveLabel =
    view.reserve === "sufficient"
      ? c.reserveSufficient
      : view.reserve === "thin"
        ? c.reserveThin
        : c.reserveUnknown;

  return (
    <section className={s.section} id="network-power" aria-labelledby="network-power-title">
      <div className={s.card}>
        <p className={s.eyebrow}>ANCAP</p>
        <h2 id="network-power-title" className={s.title}>{c.title}</h2>
        <p className={s.lead}>{c.lead}</p>
        <ul className={s.grid}>
          <li><span>{c.online}</span><strong>{show(view.online)}</strong></li>
          <li><span>{c.idle}</span><strong>{show(view.idle)}</strong></li>
          <li><span>{c.cpu}</span><strong>{show(view.cpu_threads)}</strong></li>
          <li><span>{c.ram}</span><strong>{view.free_ram_mb === null ? c.unknown : formatRam(view.free_ram_mb)}</strong></li>
          <li><span>{c.gpus}</span><strong>{show(view.gpus)}</strong></li>
          <li><span>{c.reserve}</span><strong>{reserveLabel}</strong></li>
        </ul>
        <p className={s.models}>
          {c.models}: {view.models.length ? view.models.join(", ") : view.measured ? c.noModels : c.unknown}
        </p>
        <p className={s.note}>{c.rate}. {c.free}</p>
      </div>
    </section>
  );
}
