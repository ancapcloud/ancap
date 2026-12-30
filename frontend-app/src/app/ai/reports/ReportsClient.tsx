"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { ApiError, apiFetch } from "@/lib/api";
import { ReportExample } from "./ReportExample";
import { ReportReceipt } from "./ReportReceipt";
import { ReportAssessment } from "./ReportAssessment";
import { ReportGuide } from "./ReportGuide";
import { parseReportReadiness, type ReportReadiness } from "./reportReadiness";
import { inspectReportEvidence, reportEvidenceMax, reportEvidenceMin } from "./reportEvidence";

import { reportRoles as roles, type ReportRole as Role, type ReportRun as Run, validateReportRun, ReportResponseError } from "./reportRun";

const base = "/workflow-store/runs";
const primary = "rounded-xl bg-emerald-400 px-5 py-3 font-semibold text-slate-950 disabled:opacity-40";
const secondary = "rounded-xl border border-[var(--border)] px-4 py-3 disabled:opacity-40";
const path = (run: Run) => base + "/" + encodeURIComponent(run.id);
const expectedRun = (run: Run) => ({id:run.id,workflow_slug:run.workflow_slug,evidence:run.inputs.evidence});

export default function ReportsClient({ publicGuide }: {publicGuide: boolean}) {
  const { user, isLoading } = useAuth();
  const { lang } = useLanguage();
  return <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
    <Navigation />
    <Reports key={user?.id ?? "guest"} ru={lang === "ru"} member={!!user} ownerId={user?.id ?? ""} loading={isLoading} publicGuide={publicGuide}/>
  </div>;
}

function Reports({ ru, member, ownerId, loading, publicGuide }: {ru:boolean; member:boolean; ownerId:string; loading:boolean; publicGuide:boolean}) {
  const t = (a:string, b:string) => ru ? a : b;
  const [role, setRole] = useState<Role>("agency-cart-review");
  const [input, edit] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [agreed, agree] = useState(false);
  const [returnPath, setReturnPath] = useState("/ai/reports");
  const [restore, recover] = useState("");
  const [readiness, setReadiness] = useState<ReportReadiness>("checking");
  const [readinessRevision, refreshReadiness] = useState(0);
  const [configurationRejected, setConfigurationRejected] = useState(false);
  const readinessGeneration = useRef(0);
  const active = useRef(true);
  const lock = useRef(false);
  const key = useRef("");
  const current = run?.workflow_slug ?? role;
  const cart = current === "agency-cart-review";
  const terms = t("Один отчёт · €4,90 · 490 ACP · без подписки", "One report · €4.90 · 490 ACP · no subscription");
  const invalid = t("Не удалось подтвердить принадлежность или данные отчёта. Загрузите статус заказа.", "The report response could not be verified. Load the order status.");
  const availableToQuote = readiness === "configured";
  const evidenceCheck = inspectReportEvidence(run?.inputs.evidence ?? input);
  const evidenceWarning = {
    invalid_characters: t("Удалите недопустимые управляющие символы или повреждённые символы Unicode.", "Remove unsupported control characters or invalid Unicode."),
    too_short: t("Добавьте не менее 20 символов текста без учёта пробелов по краям.", "Enter at least 20 characters excluding surrounding whitespace."),
    too_long: t("Сократите исходные данные до 4000 символов. Текст не был обрезан.", "Shorten evidence to 4000 characters. Your text was not truncated."),
  }[evidenceCheck.issue ?? "too_short"];
  const readinessMessage = {
    checking: t("Проверяем настройки отчётов…", "Checking report configuration…"),
    configured: t("Настройки позволяют запросить отчёт. Модель не проверялась: доступность, лимиты и качество ответа не гарантированы.", "Report configuration permits a quote. No model was contacted: availability, quota and result quality are not verified."),
    provider_not_configured: t("Выполнение отчётов сейчас не настроено. Новый заказ или резерв недоступны; бесплатный пример остаётся доступен.", "Report execution is not configured. New orders and reservations are unavailable; the free example is still available."),
    eur_pricing_unavailable: t("Расчёт цены в EUR сейчас недоступен. Новый заказ или резерв недоступны.", "EUR pricing is unavailable. New orders and reservations are unavailable."),
    unknown: t("Не удалось проверить настройки. Обновите доступность перед новым заказом или резервом.", "Configuration could not be verified. Refresh availability before a new order or reservation."),
  }[readiness];
  const retry = t("Проверьте статус заказа перед повтором.", "Check the order status before retrying.");
  function show(next: Run | null) {
    setRun(next); agree(false); recover(""); fail(""); setConfigurationRejected(false);
    window.history.replaceState(window.history.state, "", next ? "?run=" + encodeURIComponent(next.id) : "/ai/reports");
  }
  useEffect(() => {
    active.current = true;
    const id = new URLSearchParams(location.search).get("run");
    if (id && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id)) {
      if (member) recover(id);
      else setReturnPath("/ai/reports?run=" + id);
    }
    return () => { active.current = false; };
  }, [member]);
  useEffect(() => {
    const controller = new AbortController();
    const generation = ++readinessGeneration.current;
    setReadiness("checking");
    const timeout = window.setTimeout(() => {
      if (generation === readinessGeneration.current) setReadiness("unknown");
      controller.abort();
    }, 10_000);
    apiFetch("/workflow-store/business-report-readiness", {cache:"no-store", signal:controller.signal})
      .then(data => {
        if (!controller.signal.aborted && generation === readinessGeneration.current) setReadiness(parseReportReadiness(data));
      })
      .catch(() => {
        if (!controller.signal.aborted && generation === readinessGeneration.current) setReadiness("unknown");
      })
      .finally(() => window.clearTimeout(timeout));
    return () => { window.clearTimeout(timeout); controller.abort(); };
  }, [readinessRevision]);
  function checkReadiness() {
    // A configuration rejection is an authoritative no-new-reservation result.
    // Other errors still require loading the order status.
    if (configurationRejected) { fail(""); setConfigurationRejected(false); }
    agree(false);
    readinessGeneration.current++;
    setReadiness("checking");
    refreshReadiness(n => n+1);
  }
  async function action(kind:"quote"|"pay"|"execute"|"cancel"|"refresh") {
    if (lock.current || !member || ((kind === "quote" || kind === "pay") && (!availableToQuote || evidenceCheck.issue))) return;
    lock.current = true;
    setBusy(true); fail(""); agree(false);
    try {
      if (kind === "quote") {
        key.current ||= crypto.randomUUID();
        const data = validateReportRun(await apiFetch(base, {
          method:"POST", headers:{"Idempotency-Key":key.current},
          body:JSON.stringify({workflow_slug:role, require_model_result:true, payment_currency:"ACP", inputs:{evidence:input}}),
        }), ownerId, {workflow_slug:role,evidence:input});
        if (active.current) show(data);
      } else if (kind === "refresh") {
        const id = restore || run?.id;
        if (!id) return;
        const data = validateReportRun(await apiFetch(base + "/" + encodeURIComponent(id), {cache:"no-store"}),ownerId,run ? expectedRun(run) : {id});
        if (active.current) show(data);
      } else if (run) {
        if (kind === "cancel") {
          const data = await apiFetch(path(run)+"/status",{method:"POST",body:JSON.stringify({status:"cancelled"})});
          if (active.current) show(validateReportRun(data?.item,ownerId,expectedRun(run)));
          return;
        }
        if (kind === "pay") {
          if (!agreed || run.status !== "quoted") return;
          const payment = await apiFetch(path(run)+"/payment-intents",{
            method:"POST",headers:{"Idempotency-Key":"report-"+run.id},body:JSON.stringify({payment_method:"credits"}),
          });
          const paid = validateReportRun(payment?.run,ownerId,expectedRun(run));
          if (payment?.reserved !== true || paid.status !== "paid") throw new ReportResponseError();
          if (!active.current) return;
          show(paid);
        } else if (run.status !== "paid") return;
        const data = await apiFetch(path(run)+"/execute",{method:"POST",signal:AbortSignal.timeout(210000)});
        if (active.current) show(validateReportRun(data?.item,ownerId,expectedRun(run)));
      }
    } catch (e) {
      if (active.current && (kind === "quote" || kind === "pay") &&
          e instanceof ApiError && e.status === 503 && e.code === "BUSINESS_REPORT_UNAVAILABLE") {
        readinessGeneration.current++;
        setReadiness("unknown");
        setConfigurationRejected(true);
        fail(t("Настройки изменились. Новый заказ или резерв не создавался. Проверьте доступность.", "Configuration changed. No new quote or reservation was created. Refresh availability."));
      } else if (active.current && (kind === "quote" || kind === "pay") &&
          e instanceof ApiError && e.status === 422 && e.code === "BUSINESS_REPORT_INVALID_EVIDENCE") {
        fail(t("Исходные данные не прошли проверку. Новый заказ или резерв не создавался.", "Evidence failed validation. No new quote or reservation was created."));
      } else if (active.current && (e instanceof ReportResponseError || e instanceof SyntaxError || (e instanceof ApiError && [401,403,404].includes(e.status)))) {
        // Remember the requested ID, not an ID supplied by the rejected response.
        // Leave the existing quote idempotency key intact if there is no known order.
        setRun(null);
        recover(restore || run?.id || "");
        fail(kind === "quote" ? t("Не удалось подтвердить цену. Оплата не запускалась.", "Quote unavailable. Payment was not started.") : invalid);
      } else if (active.current) fail(e instanceof ApiError && e.status === 402
        ? t("Недостаточно ACP. Пополните баланс и обновите статус.", "Insufficient ACP. Add credits and refresh status.")
        : kind === "quote" ? t("Не удалось подтвердить цену. Оплата не запускалась.", "Quote unavailable. Payment was not started.") : retry);
    } finally { lock.current = false; if (active.current) setBusy(false); }
  }
  return <main className="mx-auto max-w-3xl px-4 py-10">
    <Link href="/ai" className="text-sm text-emerald-400">← ANCAP AI</Link>
    <h1 className="mt-5 text-3xl font-semibold">{t("Отчёты для бизнеса","Business reports")}</h1>
    <p className="mb-4 mt-2 text-[var(--text-muted)]">{terms}</p>
    {!busy && <Link className="mb-6 inline-block underline text-emerald-400" href="/ai/reports/history">{t("Мои бизнес-отчёты", "My business reports")}</Link>}
    <fieldset disabled={busy || loading} className="grid gap-5 rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5">
      {!run && !restore && <div className="grid grid-cols-2 gap-2">
        {(Object.keys(roles) as Role[]).map(id => <button key={id} className={secondary+" aria-pressed:border-emerald-400 aria-pressed:text-emerald-400"} aria-pressed={id===role}
          onClick={()=>{setRole(id); edit(""); key.current=""; fail("");}} disabled={role===id}>{roles[id]}</button>)}
      </div>}
      {restore ? <p>{t("Восстановить заказ","Recover order")} · {restore}</p> : <>
        {run && <p className="break-all font-semibold">{roles[current]} · {run.status} · {run.id}</p>}
        <p>{cart
          ? t("Вставьте наблюдения о корзине и размерах экрана. Получите разбор сбоев, рисков и план повторной проверки. Сайт не посещается.", "Paste checkout observations and screen sizes for findings, risks and retest steps. No site visit.")
          : t("Укажите профиль компании и заказы с источниками. Получите приоритеты, вопросы и черновик письма. Поиска и рассылки нет.", "Provide a company profile and sourced leads for ranking, questions and an unsent draft. No browsing or outreach.")}</p>
        {!run && <ReportExample key={role} slug={role} ru={ru}/>}
        {(!run || run.status === "quoted") && <section aria-label={t("Доступность отчёта","Report availability")} className="grid gap-2 rounded-xl border border-[var(--border)] p-3 text-sm">
          <p role="status">{readinessMessage}</p>
          <button type="button" className={secondary} disabled={readiness === "checking"} onClick={checkReadiness}>{t("Обновить доступность","Refresh availability")}</button>
        </section>}
        {!member ? <Link className={primary} href={"/login?next=" + encodeURIComponent(returnPath)}>{t("Войти для заказа","Sign in to order")}</Link> :
          !run ? <>
            <label>{t("Только публичные данные без секретов и личной информации","Public data only. No secrets or personal information")}
              <textarea rows={7} value={input} aria-invalid={input.length>0 && !!evidenceCheck.issue} aria-describedby="report-evidence-length" onChange={e=>{edit(e.target.value);key.current="";fail("");}}
                className="mt-2 w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3"
                placeholder={cart ? "Chromium viewport 360x800 failed checkout, 1366x768 passed" : t("Монтаж до 50 км. Лот A — 12 км, лот B — 70 км…","Installation within 50 km. Lot A 12 km, lot B 70 km…")}/>
              <span id="report-evidence-length" className="text-sm">{evidenceCheck.count} / {reportEvidenceMax} · {t("минимум","minimum")} {reportEvidenceMin}</span>
            </label>
            {input.length>0 && evidenceCheck.issue && <p role="status" className="text-amber-400 text-sm">{evidenceWarning}</p>}
            <button disabled={!!evidenceCheck.issue || !availableToQuote} className={primary} onClick={()=>action("quote")}>{t("Проверить цену без оплаты","Review quote without payment")}</button>
          </> : <>
            <details open={run.status==="quoted"}><summary>{t("Исходные данные","Input")}</summary><p className="whitespace-pre-wrap break-words">{run.inputs.evidence}</p></details>
            {run.status==="quoted" && <>
              {evidenceCheck.issue && <p role="status" className="text-amber-400 text-sm">{evidenceWarning} {t("Отмените этот заказ и создайте новый.", "Cancel this quote and create a new one.")}</p>}
              <label><input type="checkbox" checked={agreed} disabled={!availableToQuote || !!evidenceCheck.issue} onChange={e=>agree(e.target.checked)}/> {t("Разрешаю передачу данных провайдеру ИИ и резерв 490 ACP (€4,90). При недоступности модели или неполном формате отчёта резерв возвращается.", "I approve AI processing and a 490 ACP (€4.90) reservation. Model failure or incomplete report format releases the reservation.")}</label>
              <button className={primary} disabled={!agreed || !!error || !availableToQuote || !!evidenceCheck.issue} onClick={()=>action("pay")}>{t("Оплатить и запустить за €4,90","Pay and run for €4.90")}</button>
              <Link className="underline" href="/buy-acp">{t("Пополнить баланс","Add credits")}</Link>
            </>}
            {run.status==="paid" && <button className={primary} disabled={!!error} onClick={()=>action("execute")}>{t("Выполнить из резерва","Run with reserved credits")}</button>}
            {["quoted","paid","queued","running"].includes(run.status) && <button className={secondary} onClick={()=>action("cancel")}>{t("Отменить заказ","Cancel order")}</button>}
            {run.receipt.proof.payment_intent_status==="refunded" && <p>{t("Резерв возвращён","Reservation refunded")}</p>}
            {["completed","failed","cancelled"].includes(run.status) && <ReportReceipt run={run} ownerId={ownerId} ru={ru}/>}
            {run.status==="completed" && <>
              {Object.entries(run.result?.deliverable ?? {}).filter(([,v])=>typeof v==="string").map(([k,v])=><article key={k}><h2 className="font-semibold capitalize text-emerald-400">{k}</h2><p className="whitespace-pre-wrap break-words">{v}</p></article>)}
              <p>{t("Проверьте выводы модели по первоисточникам.","Check the model’s conclusions against the sources.")}</p>
              <button className={secondary} onClick={()=>window.print()}>{t("Печать / PDF","Print / PDF")}</button>
              <ReportAssessment run={run} ownerId={ownerId} ru={ru}/>
            </>}
          </>}
      </>}
      {busy && <p role="status">{t("Обрабатываем запрос…","Processing…")}</p>}
      {error && <p role="alert">{error}</p>}
      {(restore || run) && <button className={secondary} onClick={()=>action("refresh")}>{t("Загрузить статус","Load status")}</button>}
      {(restore || (run && ["completed","failed","cancelled"].includes(run.status))) && <button className={secondary} onClick={()=>{key.current=""; edit(""); show(null);}}>{t("Новый отчёт","New report")}</button>}
    </fieldset>
    {publicGuide && !run && !restore && <ReportGuide ru={ru}/>}
  </main>;
}
