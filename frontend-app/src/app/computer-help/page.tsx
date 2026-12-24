"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { computerHelp } from "@/lib/api";
import { NodeJoinPanel } from "@/app/ai/models/NodeOwnerControls";

const copy = {
  ru: {
    title: "Помощь с компьютером и сервером",
    lead: "Бесплатно: полная установка ANCAP на компьютер или сервер, проверка того, что нужно для нормальной работы, очистка и краткий отчёт. На остальной платформе по-прежнему 1 EUR = 100 ACP.",
    start: "Получить бесплатные команды",
    starting: "Выдаём команды…",
    signIn: "Войти, чтобы получить команды",
    computer: "Компьютер",
    server: "Сервер",
    commands: "Ваши команды и установщики",
    commandsLead: "Команда и файл установщика уникальны для вашего аккаунта. Скачайте файл и запустите его сами. Установщик показывает план, проверяет SHA-256 и скачивает файлы ANCAP с сервера или зеркала в ~/.ancap или %LOCALAPPDATA%\\ANCAP.",
    download: "Скачать установщик",
    runFile: "Запуск",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    check: "Проверить требования",
    cleanup: "Показать безопасную очистку",
    report: "Последний отчёт",
    usage: "Использование",
    safety: "Установка сначала показывает, что будет установлено. Очистка сначала показывает список и ждёт YES. Документы и учётные данные не читаются и не удаляются. Автозапуск и удалённое управление не добавляются.",
    earn: "Подключить этот компьютер и получать доход с неиспользуемой мощности",
    earnLead: "После установки откройте существующий путь ANCAP для вычислительных узлов. Страница не обещает выплат: доход появляется только если существующий рынок запишет проверенную работу.",
    earnOpen: "Открыть подключение компьютера",
    earnPage: "Подключить и заработать",
    flags: "Текущие флаги",
    computeOn: "Платные вычислительные заказы включены.",
    computeOff: "Платные вычислительные заказы выключены: FF_COMPUTE_ORDERS = false.",
    aiOn: "Платные вызовы AI включены.",
    aiOff: "Платные вызовы AI выключены: FF_AI_PAID_CALLS = false.",
    registerOk: "Регистрация узла доступна после записанного согласия с условиями. Молчание и одна установка агента согласием не считаются. Владелец может подключить компьютер даже если платные заказы выключены.",
    terms: "Условия использования и вознаграждения узла",
    noPayout: "Выплаты не обещаются и не начисляются этой страницей.",
  },
  en: {
    title: "Computer and server help",
    lead: "Free: a full ANCAP install on a computer or server, a check of what normal operation needs, cleanup, and a short status report. The rest of the platform still uses 1 EUR = 100 ACP.",
    start: "Get free install commands",
    starting: "Issuing commands…",
    signIn: "Sign in to get commands",
    computer: "Computer",
    server: "Server",
    commands: "Your commands and installers",
    commandsLead: "The command and installer file are unique to your account. Download the file and run it yourself. The installer shows the plan, checks SHA-256, and downloads ANCAP files from the server or a listed mirror into ~/.ancap or %LOCALAPPDATA%\\ANCAP.",
    download: "Download installer",
    runFile: "Run",
    windows: "Windows",
    linux: "Linux",
    macos: "macOS",
    check: "Check requirements",
    cleanup: "Show safe cleanup",
    report: "Latest report",
    usage: "Usage",
    safety: "The install prints what will be installed first. Cleanup shows the list first and waits for YES. Documents and credentials are not read or deleted. Autostart and remote takeover are not added.",
    earn: "Connect this computer and earn from unused capacity",
    earnLead: "After install, open the existing ANCAP compute-node flow. This page does not promise payouts. Earnings appear only if the existing marketplace records verified work.",
    earnOpen: "Open computer connection",
    earnPage: "Connect and earn",
    flags: "Current flags",
    computeOn: "Paid compute orders are on.",
    computeOff: "Paid compute orders are off: FF_COMPUTE_ORDERS = false.",
    aiOn: "Paid AI calls are on.",
    aiOff: "Paid AI calls are off: FF_AI_PAID_CALLS = false.",
    registerOk: "Node registration is available after recorded consent to the terms. Silence and installing the agent alone are not consent. The owner can connect the computer even if paid orders are off.",
    terms: "User Agreement and node reward terms",
    noPayout: "This page does not invent or issue payouts.",
  },
} as const;

type Target = "computer" | "server";

export default function ComputerHelpPage() {
  const { lang } = useLanguage();
  const text = lang === "ru" ? copy.ru : copy.en;
  const { isAuthenticated, isLoading } = useAuth();
  const [target, setTarget] = useState<Target>("computer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [me, setMe] = useState<any>(null);
  const [catalog, setCatalog] = useState<any>(null);
  const [check, setCheck] = useState<any>(null);
  const [cleanup, setCleanup] = useState<any>(null);

  async function refresh() {
    setCatalog(await computerHelp.catalog());
    if (!isAuthenticated) return;
    setMe(await computerHelp.me());
  }

  useEffect(() => {
    void refresh().catch((err) => setError(err instanceof Error ? err.message : "Failed to load"));
  }, [isAuthenticated]);

  async function startHelp() {
    setBusy(true);
    setError("");
    try {
      await computerHelp.order({ target });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not issue commands");
    } finally {
      setBusy(false);
    }
  }

  const commands = me?.latest_order?.commands;
  const installers = me?.latest_order?.installers;
  const earn = me?.earn || catalog?.earn;

  async function downloadInstaller(os: "windows" | "linux" | "macos") {
    setError("");
    try {
      const file = await computerHelp.downloadInstaller(os);
      const url = URL.createObjectURL(file.blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = file.filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Installer download failed");
    }
  }

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-3xl px-4 py-10">
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">{text.title}</h1>
        <p className="mt-3 text-sm leading-7 text-white/72">{text.lead}</p>
        <p className="mt-3 text-sm text-emerald-200">{text.safety}</p>

        <div className="mt-6 flex gap-3">
          <button type="button" className={`rounded-full px-4 py-2 text-sm ${target === "computer" ? "bg-emerald-400 text-slate-950" : "border border-white/15"}`} onClick={() => setTarget("computer")}>
            {text.computer}
          </button>
          <button type="button" className={`rounded-full px-4 py-2 text-sm ${target === "server" ? "bg-emerald-400 text-slate-950" : "border border-white/15"}`} onClick={() => setTarget("server")}>
            {text.server}
          </button>
        </div>

        {!isLoading && !isAuthenticated ? (
          <Link href="/login?next=/computer-help" className="mt-6 inline-flex rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950">
            {text.signIn}
          </Link>
        ) : !commands ? (
          <button type="button" disabled={busy || isLoading} onClick={() => void startHelp()} className="mt-6 rounded-full bg-emerald-400 px-5 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-60">
            {busy ? text.starting : text.start}
          </button>
        ) : null}

        {error ? <p className="mt-4 text-amber-200">{error}</p> : null}

        {commands ? (
          <section className="mt-8 space-y-4">
            <h2 className="text-xl font-semibold">{text.commands}</h2>
            <p className="text-sm text-white/65">{text.commandsLead}</p>
            <p className="font-mono text-xs text-white/50">{commands.command_code}</p>
            {(["windows", "linux", "macos"] as const).map((os) => (
              <article key={os} className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                <div className="text-sm font-semibold">{text[os]}</div>
                {installers?.[os] ? (
                  <div className="mt-3 space-y-2">
                    <p className="font-mono text-xs text-white/70">{installers[os].filename}</p>
                    <button type="button" className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950" onClick={() => void downloadInstaller(os)}>
                      {text.download}
                    </button>
                    <p className="text-xs text-white/55">{text.runFile}: <span className="font-mono">{installers[os].run}</span></p>
                  </div>
                ) : null}
                <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-xs text-white/80">{commands[os]}</pre>
              </article>
            ))}
            <div className="flex flex-wrap gap-3">
              <button type="button" className="rounded-full border border-white/15 px-4 py-2 text-sm" onClick={() => void computerHelp.check({ target }).then(setCheck).catch((err) => setError(err.message))}>
                {text.check}
              </button>
              <button
                type="button"
                className="rounded-full border border-white/15 px-4 py-2 text-sm"
                onClick={() =>
                  void computerHelp
                    .cleanupPreview([
                      { path: "/tmp/old-cache.bin", category: "user_temp" },
                      { path: `${"/home/user/Documents/notes.txt"}`, category: "user_temp" },
                    ])
                    .then(setCleanup)
                    .catch((err) => setError(err.message))
                }
              >
                {text.cleanup}
              </button>
            </div>
          </section>
        ) : null}

        <section className="mt-8 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
          <h2 className="text-xl font-semibold">{text.earn}</h2>
          <p className="mt-2 text-sm leading-7 text-white/72">{text.earnLead}</p>
          <p className="mt-2 text-sm text-white/72">{text.registerOk}</p>
          <p className="mt-2 text-sm">
            <Link href="/legal/terms" className="underline">{text.terms}</Link>
          </p>
          <NodeJoinPanel />
          {earn ? (
            <div className="mt-3 space-y-2 text-sm">
              <p className="font-semibold">{text.flags}</p>
              <p>{earn.ff_compute_orders ? text.computeOn : text.computeOff}</p>
              <p>{earn.ff_ai_paid_calls ? text.aiOn : text.aiOff}</p>
              {(earn.blockers || []).map((item: string) => (
                <p key={item} className="text-amber-100">{item}</p>
              ))}
              <p className="text-white/65">{earn.note || text.noPayout}</p>
            </div>
          ) : (
            <p className="mt-3 text-sm text-white/65">{text.noPayout}</p>
          )}
          <div className="mt-4 flex flex-wrap gap-3">
            <Link href="/connect-earn" className="inline-flex rounded-full border border-white/15 px-4 py-2 text-sm">
              {text.earnPage}
            </Link>
            <Link href="/ai/models" className="inline-flex rounded-full border border-white/15 px-4 py-2 text-sm">
              {text.earnOpen}
            </Link>
          </div>
        </section>

        {check ? (
          <section className="mt-6 rounded-2xl border border-white/10 p-4 text-sm">
            <p>{check.summary}</p>
            <ul className="mt-2 list-disc pl-5 text-white/70">
              {(check.needed || []).map((item: { id: string; label: string }) => (
                <li key={item.id}>{item.label}</li>
              ))}
            </ul>
          </section>
        ) : null}

        {cleanup ? (
          <section className="mt-6 rounded-2xl border border-white/10 p-4 text-sm">
            <p>{cleanup.note}</p>
            <p className="mt-2 text-white/60">Confirm phrase: {cleanup.confirm_phrase}</p>
            <ul className="mt-2 list-disc pl-5">
              {(cleanup.items || []).map((item: { path: string }) => (
                <li key={item.path}>{item.path}</li>
              ))}
            </ul>
            <ul className="mt-2 list-disc pl-5 text-amber-100">
              {(cleanup.skipped || []).map((item: { path: string; reason: string }) => (
                <li key={item.path}>{item.path}: {item.reason}</li>
              ))}
            </ul>
          </section>
        ) : null}

        {me?.latest_report ? (
          <section className="mt-6 rounded-2xl border border-white/10 p-4 text-sm">
            <h2 className="font-semibold">{text.report}</h2>
            <p className="mt-2">{me.latest_report.summary}</p>
          </section>
        ) : null}

        {me?.usage?.length ? (
          <section className="mt-6 rounded-2xl border border-white/10 p-4 text-sm">
            <h2 className="font-semibold">{text.usage}</h2>
            <ul className="mt-2 space-y-1 text-white/70">
              {me.usage.slice(0, 8).map((row: { id: string; action: string; command_code?: string }) => (
                <li key={row.id}>{row.action} · {row.command_code || "—"}</li>
              ))}
            </ul>
          </section>
        ) : null}
      </main>
    </div>
  );
}
