"use client";

import Link from "next/link";
import { useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { parseReportHistory, reportHistoryLimit, reportNames, reportStatuses, type HistorySnapshot } from "./history";

export default function ReportHistoryPage() {
  const { user, isLoading } = useAuth();
  const { lang } = useLanguage();
  const ru = lang === "ru";
  return <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
    <Navigation />
    <main className="mx-auto max-w-3xl px-4 py-10">
      <Link href="/ai/reports" className="text-sm text-emerald-400">← {ru ? "Отчёты для бизнеса" : "Business reports"}</Link>
      <h1 className="mt-5 text-3xl font-semibold">{ru ? "Мои бизнес-отчёты" : "My business reports"}</h1>
      {isLoading ? <p role="status">{ru ? "Проверка входа…" : "Checking sign-in…"}</p> : !user?.id ?
        <Link className="mt-6 inline-block underline" href="/login?next=%2Fai%2Freports%2Fhistory">{ru ? "Войдите для просмотра истории" : "Sign in to view your history"}</Link> :
        <History key={user.id} ownerId={user.id} ru={ru}/>}
    </main>
  </div>;
}

function History({ ownerId, ru }: {ownerId: string; ru: boolean}) {
  const [snapshot, setSnapshot] = useState<HistorySnapshot | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function load() {
    if (busy) return;
    setBusy(true);
    setError(false);
    setSnapshot(null);
    try {
      const data = await apiFetch("/workflow-store/business-report-history?limit=" + reportHistoryLimit, {cache: "no-store"});
      setSnapshot(parseReportHistory(data, ownerId));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return <section className="mt-4 grid gap-4">
    <p className="text-[var(--text-muted)]">{ru ? "Последние 50 ваших заказов AI Quality Manager и AI Sales. Просмотр не запускает оплату или модель." : "Your latest 50 AI Quality Manager and AI Sales orders. Viewing history does not start payment or a model."}</p>
    <button className="w-fit rounded-xl border border-[var(--border)] px-4 py-3 disabled:opacity-40" disabled={busy} onClick={load}>{ru ? "Загрузить историю" : "Load report history"}</button>
    {busy && <p role="status">{ru ? "Загрузка…" : "Loading…"}</p>}
    {error && <p role="alert">{ru ? "История недоступна. Проверьте вход и попробуйте снова." : "History unavailable. Check your sign-in and try again."}</p>}
    {snapshot && <>
      {snapshot.items.length === 0 && <p>{ru ? "Заказов бизнес-отчётов пока нет." : "No business report orders yet."}</p>}
      {snapshot.items.map(item => <article key={item.id} className="grid gap-2 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4">
        <h2 className="font-semibold">{reportNames[item.workflow_slug]}</h2>
        <p>{reportStatuses[item.status][ru ? 1 : 0]} · <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString(ru ? "ru-RU" : "en-GB")}</time></p>
        <Link className="w-fit text-emerald-400 underline" href={"/ai/reports?run=" + encodeURIComponent(item.id)}>{ru ? "Открыть заказ" : "Open order"}</Link>
      </article>)}
      {snapshot.has_more && <p>{ru ? "Есть более ранние заказы. Здесь показаны только последние 50; для более ранних заказов используйте сохранённые ссылки." : "There are older orders. Only the latest 50 are shown here; use saved links for older orders."}</p>}
    </>}
  </section>;
}
