"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";

type Item = {
  id: string;
  name: string;
  kind: string;
  status: string;
  last_seen_at: string | null;
  os_name?: string | null;
  detail?: string | null;
};

type Payload = {
  devices: Item[];
  ai: Item[];
  empty: boolean;
  accounting_rate: string;
};

const copy = {
  ru: {
    title: "Подключённые устройства и ИИ",
    lead: "Здесь видно то, что сервер уже сохранил: компьютеры после установщика, зарегистрированные узлы, мобильные приложения и подключённые модели. 1 EUR = 100 ACP.",
    devices: "Устройства",
    ai: "ИИ",
    empty: "Пока ничего не подключено. После установки компьютера здесь появится отчёт или активность установщика. Узел появляется после регистрации на странице моделей.",
    emptyAi: "Подключённых моделей пока нет.",
    lastSeen: "Последний сигнал",
    noSeen: "Данных нет",
    openModels: "Открыть модели и узлы",
    openHelp: "Помощь с компьютером",
    loadError: "Не удалось загрузить список подключений.",
    kinds: {
      compute_node: "Вычислительный узел",
      installed_computer: "Компьютер после установщика",
      installer_activity: "Установщик",
      mobile_device: "Мобильное приложение",
      ai_connection: "Подключение ИИ",
      marketplace_model: "Модель маркетплейса",
      local_model: "Локальная модель",
    },
    statuses: {
      installed_unregistered: "Установлен, узел не зарегистрирован",
      installer_files_downloaded: "Файлы установщика скачаны, имени компьютера нет",
      registered_never_seen: "Зарегистрирован, агент ещё не выходил на связь",
      online: "В сети",
      offline: "Нет связи",
      revoked: "Отключён",
      configured: "Настроено",
      missing_credential: "Нет ключа",
      pending: "Ожидает проверки",
      published: "Опубликовано",
      verified: "Проверено",
      failed: "Ошибка",
      expired: "Истекло",
      active: "Активно",
      inactive: "Неактивно",
      queued: "В очереди",
      running: "Загружается",
      ready: "Готово",
    },
    notes: [
      "Компьютер после установщика появляется, если помощник загрузил отчёт с именем машины.",
      "Если отчёт не дошёл, видна только загрузка установщика, без имени компьютера.",
      "Зарегистрированный узел — отдельная запись. Установщик сам узел не регистрирует.",
    ],
    details: {
      compute_node: "Зарегистрированный вычислительный узел",
      installed_computer: "Установщик завершился, отчёт сохранён. Этот компьютер ещё не зарегистрирован как узел.",
      installer_activity: "Файлы установщика скачаны. Имя компьютера не сохранено, потому что отчёт не пришёл.",
      mobile_device: "Зарегистрированное мобильное приложение",
    },
  },
  en: {
    title: "Connected devices and AI",
    lead: "This list shows what the server already stored: computers after the installer, registered nodes, mobile apps, and connected models. 1 EUR = 100 ACP.",
    devices: "Devices",
    ai: "AI",
    empty: "Nothing is connected yet. After a computer install, this list shows the status report or installer activity. A node appears after you register it on the models page.",
    emptyAi: "No connected models yet.",
    lastSeen: "Last seen",
    noSeen: "No signal",
    openModels: "Open models and nodes",
    openHelp: "Computer help",
    loadError: "Could not load connected devices and AI.",
    kinds: {
      compute_node: "Compute node",
      installed_computer: "Computer after installer",
      installer_activity: "Installer",
      mobile_device: "Mobile app",
      ai_connection: "AI connection",
      marketplace_model: "Marketplace model",
      local_model: "Local model",
    },
    statuses: {
      installed_unregistered: "Installed, node not registered",
      installer_files_downloaded: "Installer files downloaded, computer name unknown",
      registered_never_seen: "Registered, agent has not checked in",
      online: "Online",
      offline: "Offline",
      revoked: "Revoked",
      configured: "Configured",
      missing_credential: "Credential missing",
      pending: "Pending check",
      published: "Published",
      verified: "Verified",
      failed: "Failed",
      expired: "Expired",
      active: "Active",
      inactive: "Inactive",
      queued: "Queued",
      running: "Loading",
      ready: "Ready",
    },
    notes: [
      "A computer after the installer appears when the helper uploaded a status report with the machine name.",
      "If that report never arrived, only the installer download is listed, without a computer name.",
      "A registered node is a separate record. The installer does not register a node by itself.",
    ],
    details: {
      compute_node: "Registered compute node",
      installed_computer: "Installer finished and a status report was stored. This computer is not a registered compute node.",
      installer_activity: "Installer files were downloaded. No hostname was stored because no status report arrived.",
      mobile_device: "Registered mobile app",
    },
  },
} as const;

type Copy = (typeof copy)["en"] | (typeof copy)["ru"];

function kindLabel(text: Copy, kind: string): string {
  return (text.kinds as Record<string, string>)[kind] || kind;
}

function statusLabel(text: Copy, status: string): string {
  return (text.statuses as Record<string, string>)[status] || status;
}

function detailLabel(text: Copy, row: Item): string | null {
  const mapped = (text.details as Record<string, string>)[row.kind];
  if (mapped) return mapped;
  return row.detail || null;
}

function ItemList({
  rows,
  text,
  lang,
}: {
  rows: Item[];
  text: Copy;
  lang: string;
}) {
  return (
    <ul className="mt-3 grid gap-3">
      {rows.map((row) => (
        <li key={`${row.kind}:${row.id}`} className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <strong className="break-all">{row.name}</strong>
            <span className="text-xs text-white/60">{kindLabel(text, row.kind)}</span>
          </div>
          <p className="mt-1 text-sm text-white/75">{statusLabel(text, row.status)}</p>
          {detailLabel(text, row) ? <p className="mt-1 text-xs text-white/50">{detailLabel(text, row)}</p> : null}
          <p className="mt-1 text-xs text-white/50">
            {text.lastSeen}: {row.last_seen_at ? new Date(row.last_seen_at).toLocaleString(lang) : text.noSeen}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function CabinetConnections({ compact = false }: { compact?: boolean }) {
  const { lang } = useLanguage();
  const text = lang === "ru" ? copy.ru : copy.en;
  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/cabinet/connections", { cache: "no-store", signal: controller.signal })
      .then((payload) => {
        if (!controller.signal.aborted) setData(payload);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : text.loadError);
      });
    return () => controller.abort();
  }, [text.loadError]);

  return (
    <section className={compact ? "card" : "mt-0"} style={compact ? { marginBottom: 18 } : undefined}>
      <h2 className={compact ? undefined : "text-2xl font-semibold"} style={compact ? { fontSize: "1.25rem", fontWeight: 700, margin: 0, color: "var(--text)" } : undefined}>
        {text.title}
      </h2>
      <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>
        {text.lead}
      </p>
      {error ? <p className="mt-3 text-amber-200">{error}</p> : null}
      {!data && !error ? <p className="mt-3 text-sm" style={{ color: "var(--text-muted)" }}>…</p> : null}
      {data?.empty ? <p className="mt-3 text-sm" style={{ color: "var(--text-muted)" }}>{text.empty}</p> : null}
      {data && !data.empty ? (
        <div className="mt-4 grid gap-6 md:grid-cols-2">
          <div>
            <h3 className="text-lg font-semibold">{text.devices}</h3>
            {data.devices.length ? <ItemList rows={data.devices} text={text} lang={lang} /> : <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>{text.empty}</p>}
          </div>
          <div>
            <h3 className="text-lg font-semibold">{text.ai}</h3>
            {data.ai.length ? <ItemList rows={data.ai} text={text} lang={lang} /> : <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>{text.emptyAi}</p>}
          </div>
        </div>
      ) : null}
      <ul className="mt-4 list-disc space-y-1 pl-5 text-xs" style={{ color: "var(--text-muted)" }}>
        {text.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link href="/ai/models" className="rounded-full border border-white/15 px-4 py-2 text-sm">
          {text.openModels}
        </Link>
        <Link href="/computer-help" className="rounded-full border border-white/15 px-4 py-2 text-sm">
          {text.openHelp}
        </Link>
        {compact ? (
          <Link href="/dashboard/devices" className="rounded-full border border-white/15 px-4 py-2 text-sm">
            {text.title}
          </Link>
        ) : null}
      </div>
    </section>
  );
}
