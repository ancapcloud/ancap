"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { aiMarket } from "@/locales/aiMarket";
import { apiFetch } from "@/lib/api";
import { paid } from "../../models/paid";
import { orderId } from "../../models/orderLink";
import { WorkflowStepReceipt } from "../../models/WorkflowStepReceipt";
import { readOrderDetail, type OrderDetail } from "./orderDetail";
import { AnswerEvidence } from "./AnswerEvidence";

const labels = {
  en: { title: "AI order", signIn: "Sign in to view this order", unavailable: "This order is unavailable. Check your account and try again.", invalid: "Invalid order link.", readOnly: "Read-only order detail. Opening it does not reserve funds, accept a result or submit an order.", charge: "Order amount", receipt: "Receipt reference", noAnswer: "No answer recorded.", back: "All orders" },
  ru: { title: "Заказ ИИ", signIn: "Войдите для просмотра заказа", unavailable: "Заказ недоступен. Проверьте аккаунт и попробуйте снова.", invalid: "Неверная ссылка на заказ.", readOnly: "Просмотр заказа не резервирует средства, не принимает результат и не создаёт новый заказ.", charge: "Сумма заказа", receipt: "Номер квитанции", noAnswer: "Ответ не записан.", back: "Все заказы" },
  uk: { title: "Замовлення ШІ", signIn: "Увійдіть для перегляду замовлення", unavailable: "Замовлення недоступне. Перевірте обліковий запис і спробуйте ще раз.", invalid: "Некоректне посилання на замовлення.", readOnly: "Перегляд не резервує кошти, не приймає результат і не створює замовлення.", charge: "Сума замовлення", receipt: "Номер квитанції", noAnswer: "Відповідь не записано.", back: "Усі замовлення" },
  de: { title: "KI-Auftrag", signIn: "Anmelden, um den Auftrag zu sehen", unavailable: "Auftrag nicht verfügbar. Prüfen Sie Ihr Konto und versuchen Sie es erneut.", invalid: "Ungültiger Auftragslink.", readOnly: "Diese Ansicht reserviert kein Guthaben, nimmt kein Ergebnis an und erstellt keinen Auftrag.", charge: "Auftragsbetrag", receipt: "Belegreferenz", noAnswer: "Keine Antwort gespeichert.", back: "Alle Aufträge" },
  "zh-Hant": { title: "AI 訂單", signIn: "登入以查看此訂單", unavailable: "無法查看此訂單。請確認帳戶後再試。", invalid: "無效的訂單連結。", readOnly: "此唯讀畫面不預留資金、不接受結果，也不建立訂單。", charge: "訂單金額", receipt: "收據編號", noAnswer: "尚無已記錄的回覆。", back: "所有訂單" },
};

export default function OrderPage() {
  const { lang } = useLanguage();
  const t = labels[lang];
  const { user, isLoading } = useAuth();
  const params = useParams<{ id: string }>();
  const id = orderId(params?.id);
  return <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
    <Navigation />
    <main className="mx-auto max-w-3xl px-4 py-10">
      <Link href="/ai/models#orders" className="underline">{t.back}</Link>
      <h1 className="mt-5 text-3xl font-semibold">{t.title}</h1>
      {!id ? <p role="alert">{t.invalid}</p> : isLoading ? <p role="status">{aiMarket[lang].loading}</p> :
        !user?.id ? <Link className="underline" href={"/login?next=" + encodeURIComponent("/ai/orders/" + id)}>{t.signIn}</Link> :
        <PrivateOrder key={JSON.stringify([user.id, id])} id={id}/>}
    </main>
  </div>;
}

function PrivateOrder({ id }: { id: string }) {
  const { lang } = useLanguage();
  const t = labels[lang], p = paid[lang], c = aiMarket[lang];
  const [snapshot, setSnapshot] = useState<OrderDetail | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      controller.abort();
      setError(true);
      setLoading(false);
    }, 15_000);
    setSnapshot(null);
    setError(false);
    setLoading(true);
    apiFetch("/ai-models/orders/" + id, { cache: "no-store", signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return;
        const exact = readOrderDetail(data, id);
        if (!exact) throw new Error("Invalid order response");
        setSnapshot(exact);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); })
      .finally(() => {
        window.clearTimeout(timer);
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [id, revision]);

  return <section className="mt-4 grid gap-4">
    <p className="text-sm text-[var(--text-muted)]">{t.readOnly}</p>
    <p className="break-all text-xs">{id}</p>
    <button className="w-fit rounded-xl border border-[var(--border)] px-4 py-3 disabled:opacity-40" disabled={loading} onClick={() => {
      setSnapshot(null); setLoading(true); setError(false); setRevision(n => n + 1);
    }}>{c.refresh}</button>
    {loading && <p role="status">{c.loading}</p>}
    {error && <p role="alert">{t.unavailable}</p>}
    {snapshot && <article className="grid gap-3 rounded-xl border border-[var(--border)] p-5">
      <h2 className="text-xl break-words font-semibold">{snapshot.steps.length ? "Workflow" : snapshot.model} · {p[snapshot.status]}</h2>
      <p>{t.charge}: {snapshot.charge_acp} ACP</p>
      <time dateTime={snapshot.created_at}>{new Date(snapshot.created_at).toLocaleString(lang)}</time>
      {snapshot.status === "review" && snapshot.due_at && <p>{p.deadline} <time dateTime={snapshot.due_at}>{new Date(snapshot.due_at).toLocaleString(lang)}</time></p>}
      <WorkflowStepReceipt rows={snapshot.steps} mode={snapshot.mode} lang={lang}/>
      {snapshot.receipt && <p className="break-all">{t.receipt}: {snapshot.receipt}</p>}
      {snapshot.answer !== null ? <p className="whitespace-pre-wrap break-words rounded-xl bg-[var(--card)] p-4">{snapshot.answer}</p> : <p>{t.noAnswer}</p>}
      <AnswerEvidence order={snapshot}/>
    </article>}
  </section>;
}
