"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { NodeJoinPanel } from "../ai/models/NodeOwnerControls";

type ModelRow = {
  id: string;
  name: string;
  source?: string | null;
  status?: string | null;
};

type Item = {
  id: string;
  name: string;
  kind: string;
  status: string;
  last_seen_at: string | null;
  os_name?: string | null;
  detail?: string | null;
  hostname?: string | null;
  latency_ms?: number | null;
  disk_free_gb?: number | null;
  memory_mb?: number | null;
  memory_used_mb?: number | null;
  models?: ModelRow[];
  earned_acp?: string | null;
  estimated_acp?: string | null;
  verified_jobs?: number | null;
  start_command?: string | null;
  details_href?: string | null;
  dropped?: boolean | null;
  drop_reason?: string | null;
  continues_on_remaining_nodes?: boolean | null;
  actions?: string[];
};

type Payload = {
  devices: Item[];
  ai: Item[];
  empty: boolean;
  accounting_rate: string;
  continues_on_remaining_nodes?: boolean;
  coordinator_available?: boolean;
  remaining_nodes?: number | null;
};

const copy = {
  ru: {
    title: "Подключённые устройства и ИИ",
    lead: "Здесь видно то, что сервер уже сохранил или измерил: имя компьютера, систему, статус, последний сигнал, задержку, диск, память, модели и доход. Если сигнала нет, поле показано как неизвестно. 1 EUR = 100 ACP.",
    devices: "Устройства",
    ai: "ИИ",
    empty: "Пока ничего не подключено. После установки компьютера здесь появится отчёт или активность установщика. Узел появляется после регистрации на странице моделей.",
    emptyAi: "Подключённых моделей пока нет.",
    lastSeen: "Последний сигнал",
    unknown: "неизвестно",
    hostname: "Имя компьютера",
    os: "Система",
    latency: "Задержка",
    disk: "Свободный диск",
    memory: "Память",
    gb: "ГБ",
    mb: "МБ",
    models: "Модели",
    earnings: "Доход с оплаченной работы",
    estimated: "Оценка проверенных задач",
    verified: "Проверенные задачи",
    openDetails: "Открыть подробности",
    copyStart: "Скопировать команду запуска",
    copied: "Скопировано",
    register: "Зарегистрировать узел",
    revoke: "Остановить и отозвать доступ",
    revokeConfirm: "Отозвать доступ этого узла?",
    openModels: "Открыть модели и узлы",
    openHelp: "Помощь с компьютером",
    openEarn: "Подключить и заработать",
    loadError: "Не удалось загрузить список подключений.",
    actionError: "Не удалось выполнить действие.",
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
      paused: "Пауза",
      dropped: "Выпал",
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
      available: "Доступна",
      offered: "Предложена",
    },
    notes: [
      "Компьютер после установщика появляется, если помощник загрузил отчёт с именем машины.",
      "Если отчёт не дошёл, видна только загрузка установщика, без имени компьютера.",
      "Зарегистрированный узел — отдельная запись. Установщик сам узел не регистрирует.",
      "Задержка появляется только после проверки узла. Доход появляется только после оплаченной проверенной работы.",
      "Если узел выпал или стоит на паузе, система продолжает работу на оставшихся вступивших узлах.",
    ],
    continues: "Система продолжает работу на оставшихся узлах.",
    coordinatorDown: "Координатор недоступен. Новая работа не назначается, пока координатор не восстановлен.",
    details: {
      compute_node: "Зарегистрированный вычислительный узел",
      installed_computer: "Установщик завершился, отчёт сохранён. Этот компьютер ещё не зарегистрирован как узел.",
      installer_activity: "Файлы установщика скачаны. Имя компьютера не сохранено, потому что отчёт не пришёл.",
      mobile_device: "Зарегистрированное мобильное приложение",
    },
  },
  en: {
    title: "Connected devices and AI",
    lead: "This list shows what the server already stored or measured: hostname, OS, status, last seen, latency, disk, memory, models, and earnings. A missing signal is shown as unknown. 1 EUR = 100 ACP.",
    devices: "Devices",
    ai: "AI",
    empty: "Nothing is connected yet. After a computer install, this list shows the status report or installer activity. A node appears after you register it on the models page.",
    emptyAi: "No connected models yet.",
    lastSeen: "Last seen",
    unknown: "unknown",
    hostname: "Hostname",
    os: "OS",
    latency: "Latency",
    disk: "Free disk",
    memory: "Memory",
    gb: "GB",
    mb: "MB",
    models: "Models",
    earnings: "Earnings from paid work",
    estimated: "Verified-job estimate",
    verified: "Verified jobs",
    openDetails: "Open details",
    copyStart: "Copy start command",
    copied: "Copied",
    register: "Register node",
    revoke: "Stop and revoke access",
    revokeConfirm: "Revoke access for this node?",
    openModels: "Open models and nodes",
    openHelp: "Computer help",
    openEarn: "Connect and earn",
    loadError: "Could not load connected devices and AI.",
    actionError: "Could not complete that action.",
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
      paused: "Paused",
      dropped: "Dropped",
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
      available: "Available",
      offered: "Offered",
    },
    notes: [
      "A computer after the installer appears when the helper uploaded a status report with the machine name.",
      "If that report never arrived, only the installer download is listed, without a computer name.",
      "A registered node is a separate record. The installer does not register a node by itself.",
      "Latency appears only after a node benchmark. Earnings appear only after paid verified work.",
      "If a node dropped or is paused, the system continues on the remaining joined nodes.",
    ],
    continues: "The system continues on the remaining nodes.",
    coordinatorDown: "The coordinator is unavailable. No new work is assigned until the coordinator is restored.",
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

function known(value: string | number | null | undefined, text: Copy, suffix = ""): string {
  if (value === null || value === undefined || value === "") return text.unknown;
  return `${value}${suffix}`;
}

function memoryLabel(row: Item, text: Copy): string {
  if (row.memory_mb == null) return text.unknown;
  if (row.memory_used_mb == null) return `${row.memory_mb} ${text.mb}`;
  return `${row.memory_used_mb} / ${row.memory_mb} ${text.mb}`;
}

function isComputer(kind: string): boolean {
  return kind === "compute_node" || kind === "installed_computer" || kind === "installer_activity";
}

function browserOs(): "windows" | "macos" | "linux" {
  if (typeof navigator === "undefined") return "linux";
  const ua = navigator.userAgent.toLowerCase();
  if (ua.includes("win")) return "windows";
  if (ua.includes("mac")) return "macos";
  return "linux";
}

function startCommandFor(row: Item): string | null {
  if (!row.start_command) return null;
  if (row.kind !== "compute_node" || row.os_name) return row.start_command;
  const nodeId = row.id;
  const os = browserOs();
  if (os === "windows") {
    return [
      '$env:ANCAP_API="https://ancap.cloud"',
      `$env:ANCAP_NODE_ID="${nodeId}"`,
      "# Paste ANCAP_NODE_TOKEN saved at registration. The cabinet does not store it.",
      'powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\\ANCAP\\start-agent.ps1"',
    ].join("\n");
  }
  return [
    'export ANCAP_API="https://ancap.cloud"',
    `export ANCAP_NODE_ID="${nodeId}"`,
    "# Paste ANCAP_NODE_TOKEN saved at registration. The cabinet does not store it.",
    'bash "$HOME/.ancap/start-agent.sh"',
  ].join("\n");
}

function ComputerFacts({ row, text, lang }: { row: Item; text: Copy; lang: string }) {
  const models = row.models || [];
  return (
    <dl className="mt-3 grid gap-1 text-xs text-white/70 sm:grid-cols-2">
      <div>{text.hostname}: {known(row.hostname, text)}</div>
      <div>{text.os}: {known(row.os_name, text)}</div>
      <div>{text.lastSeen}: {row.last_seen_at ? new Date(row.last_seen_at).toLocaleString(lang) : text.unknown}</div>
      <div>{text.latency}: {row.latency_ms == null ? text.unknown : `${row.latency_ms} ms`}</div>
      <div>{text.disk}: {row.disk_free_gb == null ? text.unknown : `${row.disk_free_gb} ${text.gb}`}</div>
      <div>{text.memory}: {memoryLabel(row, text)}</div>
      <div>{text.earnings}: {row.earned_acp == null ? "0.00 ACP" : `${row.earned_acp} ACP`}</div>
      <div>{text.estimated}: {row.estimated_acp == null ? text.unknown : `${row.estimated_acp} ACP`}</div>
      <div className="sm:col-span-2">{text.verified}: {row.verified_jobs == null ? text.unknown : String(row.verified_jobs)}</div>
      <div className="sm:col-span-2">
        {text.models}: {models.length ? models.map((model) => `${model.name}${model.status ? ` · ${statusLabel(text, model.status)}` : ""}`).join(", ") : text.unknown}
      </div>
    </dl>
  );
}

function ItemList({
  rows,
  text,
  lang,
  computers,
  onRevoke,
  busyId,
}: {
  rows: Item[];
  text: Copy;
  lang: string;
  computers: boolean;
  onRevoke: (id: string) => void;
  busyId: string | null;
}) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  async function copyStart(row: Item) {
    const command = startCommandFor(row);
    if (!command) return;
    try {
      await navigator.clipboard.writeText(command);
      setCopiedId(row.id);
    } catch {
      setCopiedId(null);
    }
  }

  return (
    <ul className="mt-3 grid gap-3">
      {rows.map((row) => (
        <li key={`${row.kind}:${row.id}`} className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <strong className="break-all">{row.name}</strong>
            <span className="text-xs text-white/60">{kindLabel(text, row.kind)}</span>
          </div>
          <p className="mt-1 text-sm text-white/75">{statusLabel(text, row.status)}</p>
          {row.kind === "compute_node" && (row.status === "dropped" || row.status === "paused" || row.dropped) ? (
            <p className="mt-1 text-xs text-white/60" role="status">{text.continues}</p>
          ) : null}
          {detailLabel(text, row) ? <p className="mt-1 text-xs text-white/50">{detailLabel(text, row)}</p> : null}
          {computers && isComputer(row.kind) ? (
            <ComputerFacts row={row} text={text} lang={lang} />
          ) : (
            <p className="mt-1 text-xs text-white/50">
              {text.lastSeen}: {row.last_seen_at ? new Date(row.last_seen_at).toLocaleString(lang) : text.unknown}
            </p>
          )}
          {computers && isComputer(row.kind) ? (
            <div className="mt-3 flex flex-wrap gap-2">
              {row.details_href ? (
                <Link href={row.details_href} className="rounded-full border border-white/15 px-3 py-1.5 text-xs">
                  {text.openDetails}
                </Link>
              ) : null}
              {row.actions?.includes("copy_start") && row.start_command ? (
                <button type="button" className="rounded-full border border-white/15 px-3 py-1.5 text-xs" onClick={() => void copyStart(row)}>
                  {copiedId === row.id ? text.copied : text.copyStart}
                </button>
              ) : null}
              {row.actions?.includes("register") ? (
                <Link href="/ai/models#compute" className="rounded-full border border-white/15 px-3 py-1.5 text-xs">
                  {text.register}
                </Link>
              ) : null}
              {row.actions?.includes("revoke") ? (
                <button
                  type="button"
                  className="rounded-full border border-white/15 px-3 py-1.5 text-xs"
                  disabled={busyId === row.id}
                  onClick={() => {
                    if (window.confirm(text.revokeConfirm)) onRevoke(row.id);
                  }}
                >
                  {text.revoke}
                </button>
              ) : null}
            </div>
          ) : null}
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
  const [busyId, setBusyId] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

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
  }, [text.loadError, reload]);

  async function revokeNode(id: string) {
    setBusyId(id);
    setError("");
    try {
      await apiFetch(`/compute/nodes/${id}`, { method: "DELETE" });
      setReload((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : text.actionError);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className={compact ? "card" : "mt-0"} style={compact ? { marginBottom: 18 } : undefined}>
      <h2 className={compact ? undefined : "text-2xl font-semibold"} style={compact ? { fontSize: "1.25rem", fontWeight: 700, margin: 0, color: "var(--text)" } : undefined}>
        {text.title}
      </h2>
      <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>
        {text.lead}
      </p>
      <NodeJoinPanel />
      {error ? <p className="mt-3 text-amber-200">{error}</p> : null}
      {data && data.coordinator_available === false ? (
        <p className="mt-3 text-sm text-amber-200" role="status">{text.coordinatorDown}</p>
      ) : null}
      {data && data.devices.some((row) => row.kind === "compute_node" && (row.status === "dropped" || row.status === "paused" || row.dropped)) ? (
        <p className="mt-3 text-sm" style={{ color: "var(--text-muted)" }} role="status">{text.continues}</p>
      ) : null}
      {!data && !error ? <p className="mt-3 text-sm" style={{ color: "var(--text-muted)" }}>…</p> : null}
      {data?.empty ? <p className="mt-3 text-sm" style={{ color: "var(--text-muted)" }}>{text.empty}</p> : null}
      {data && !data.empty ? (
        <div className="mt-4 grid gap-6 md:grid-cols-2">
          <div>
            <h3 className="text-lg font-semibold">{text.devices}</h3>
            {data.devices.length ? (
              <ItemList rows={data.devices} text={text} lang={lang} computers onRevoke={(id) => void revokeNode(id)} busyId={busyId} />
            ) : (
              <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>{text.empty}</p>
            )}
          </div>
          <div>
            <h3 className="text-lg font-semibold">{text.ai}</h3>
            {data.ai.length ? (
              <ItemList rows={data.ai} text={text} lang={lang} computers={false} onRevoke={() => undefined} busyId={busyId} />
            ) : (
              <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>{text.emptyAi}</p>
            )}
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
        <Link href="/connect-earn" className="rounded-full border border-white/15 px-4 py-2 text-sm">
          {text.openEarn}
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
