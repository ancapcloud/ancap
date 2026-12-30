"use client";

import { AgencyDraft } from "./AgencyDraft";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { apiFetch } from "@/lib/api";
import { downloadWorkflowJson } from "@/lib/workflowOps";
import { aiMarket } from "@/locales/aiMarket";
import { paid } from "./paid";
import {matchesSubmittedOrder} from "./checkoutRecovery";
import {restoreWorkflowQuote,persistWorkflowQuote,clearWorkflowQuote} from "./workflowRecovery";
import { readOptimizerPlan, sameOptimizerOffer, sameOptimizerPlan, type OptimizerEvidence as Evidence, type OptimizerPlan as Plan } from "./optimizerEvidence";
import { workflowText } from "./workflowText";
import { readTeamSelection } from "./teamSelection";
import { Attachment, models } from "./ComputeTools";

type Offer = { id: string; model: string; price_eur: string };
const comparisonCopy = {
  en: { download: "Download comparison evidence", before: "Before", after: "Suggested", aiOnly: "Model calls only", probe: "Probe", sample: "paid / refunded", note: "Probe latency is not task duration. Counts and rate describe supplier order history, not model accuracy or guaranteed quality. No calls or purchases made by this comparison.", stale: "Offer price or model changed. Refresh the catalog and compare again." },
  ru: { download: "Скачать данные сравнения", before: "До", after: "Предложение", aiOnly: "Только вызовы моделей", probe: "Проверка", sample: "оплачено / возвращено", note: "Время проверки не равно времени выполнения задачи. Число и доля заказов описывают историю поставщика, а не точность модели или гарантию качества. Сравнение не запускает модели и не создаёт заказы.", stale: "Цена или модель предложения изменилась. Обновите каталог и сравните снова." },
  uk: { download: "Завантажити дані порівняння", before: "До", after: "Пропозиція", aiOnly: "Лише виклики моделей", probe: "Перевірка", sample: "оплачено / повернено", note: "Час перевірки не дорівнює часу завдання. Кількість і частка замовлень описують історію постачальника, а не точність моделі чи гарантію якості. Порівняння не запускає моделі й не створює замовлень.", stale: "Ціна або модель змінилася. Оновіть каталог та порівняйте знову." },
  de: { download: "Vergleichsdaten herunterladen", before: "Vorher", after: "Vorschlag", aiOnly: "Nur Modellaufrufe", probe: "Prüflatenz", sample: "bezahlt / erstattet", note: "Prüflatenz ist nicht die Auftragsdauer. Anzahl und Quote beschreiben die Anbieterhistorie, nicht Modellgenauigkeit oder garantierte Qualität. Der Vergleich startet keine Modelle oder Käufe.", stale: "Preis oder Modell hat sich geändert. Katalog aktualisieren und erneut vergleichen." },
  "zh-Hant": { download: "下載比較資料", before: "原方案", after: "建議方案", aiOnly: "僅模型呼叫", probe: "測試延遲", sample: "已付款 / 已退款", note: "測試延遲不是任務耗時。數量和比率反映供應商的訂單歷史，而非模型準確度或品質保證。比較不會呼叫模型或建立訂單。", stale: "方案價格或模型已變更。請重新整理目錄並再次比較。" },
} as const;

const optimizerPolicyCopy = {
  en: "Same model, no higher price per step; available calls are checked in the catalogue snapshot, not reserved. The order-history ranking smooths paid/refunded counts with two paid and one refunded prior observations. Missing probe latency is treated as 60 seconds; balanced ranking combines price, capped probe latency and smoothed history. Ties use lower price then offer ID.",
  ru: "Та же модель, цена каждого шага не выше исходной; доступные вызовы проверяются по снимку каталога, но не резервируются. Рейтинг истории сглаживает число оплаченных и возвращённых заказов, добавляя два условных оплаченных и один возвращённый. При отсутствии задержки используется 60 секунд; баланс учитывает цену, задержку до 60 секунд и сглаженную историю. При равенстве выбираются меньшая цена и ID.",
  uk: "Та сама модель, ціна кожного кроку не вища за початкову; доступні виклики перевіряються за знімком каталогу, але не резервуються. Рейтинг згладжує історію, додаючи два умовні оплачені та одне повернене замовлення. Невідома затримка дорівнює 60 секундам; баланс враховує ціну, затримку до 60 секунд і згладжену історію. За рівності — нижча ціна й ID.",
  de: "Gleiches Modell, kein höherer Preis pro Schritt; verfügbare Aufrufe werden im Katalog-Snapshot geprüft, nicht reserviert. Die Historie wird mit zwei bezahlten und einer erstatteten hypothetischen Beobachtung geglättet. Fehlende Prüflatenz wird als 60 Sekunden behandelt; die Balance kombiniert Preis, begrenzte Prüflatenz und geglättete Historie. Gleichstand: niedrigerer Preis, dann Angebots-ID.",
  "zh-Hant": "相同模型，每步價格不高於原方案；可用呼叫依目錄快照檢查，並未預留。歷史排名以兩筆假設已付款、一筆已退款記錄平滑。未知測試延遲視為 60 秒；平衡排名結合價格、上限 60 秒的測試延遲及平滑歷史。同分時按較低價格、再按方案 ID 排序。",
} as const;

const optimizerErrorCopy = {
  en: "Comparison unavailable or inconsistent. No changes applied; refresh the catalogue and compare again.",
  ru: "Сравнение недоступно или противоречиво. Изменения не применены; обновите каталог и сравните снова.",
  uk: "Порівняння недоступне або суперечливе. Зміни не застосовано; оновіть каталог і порівняйте знову.",
  de: "Vergleich nicht verfügbar oder widersprüchlich. Keine Änderungen angewendet; Katalog aktualisieren und erneut vergleichen.",
  "zh-Hant": "比較無法使用或內容不一致。未套用任何變更；請重新整理目錄再比較。",
} as const;

const optimizerApplyCopy = {
  en: "Applying compares the same ordered offers again without model calls or charges. If the recommendation or evidence changes, your draft is kept; compare again. This does not reserve capacity.",
  ru: "Перед применением те же предложения проверяются повторно без вызовов моделей и списаний. Если рекомендация или данные изменились, черновик сохраняется: сравните снова. Вызовы не резервируются.",
  uk: "Перед застосуванням ті самі пропозиції перевіряються повторно без викликів моделей і списань. Якщо рекомендація або дані змінилися, чернетка зберігається: порівняйте знову. Виклики не резервуються.",
  de: "Beim Anwenden werden dieselben Angebote erneut verglichen, ohne Modellaufrufe oder Kosten. Ändern sich Empfehlung oder Nachweise, bleibt der Entwurf unverändert. Erneut vergleichen. Keine Kapazitätsreservierung.",
  "zh-Hant": "套用前會再次比較相同順序的方案，不呼叫模型也不扣款。若建議或資料變更，保留草稿並重新比較。這不會預留容量。",
} as const;

const teamSelectionCopy = {
  en: { load: "Use selected comparison offers", help: "Checks the current terms of every selected offer before preparing an empty parallel draft. No requests or charges. Enter the instructions and confirm the new terms separately.", replace: "Replace the current Workflow draft, including instructions and Compute selections?", unavailable: "The selected offers changed or are unavailable. Your draft was not replaced. Refresh the catalogue and select again." },
  ru: { load: "Использовать выбранные предложения", help: "Проверяет текущие условия каждого выбранного предложения перед созданием пустого параллельного черновика. Без вызовов и списаний. Введите инструкции и отдельно подтвердите новые условия.", replace: "Заменить текущий черновик Workflow, включая инструкции и выбор Compute?", unavailable: "Выбранные предложения изменились или недоступны. Черновик не заменён. Обновите каталог и выберите заново." },
  uk: { load: "Використати вибрані пропозиції", help: "Перевіряє поточні умови кожної вибраної пропозиції перед підготовкою порожньої паралельної чернетки. Без викликів і списань. Введіть інструкції та окремо підтвердьте нові умови.", replace: "Замінити поточну чернетку Workflow, включно з інструкціями та вибором Compute?", unavailable: "Вибрані пропозиції змінилися або недоступні. Чернетку не замінено. Оновіть каталог і виберіть знову." },
  de: { load: "Ausgewählte Vergleichsangebote verwenden", help: "Prüft die aktuellen Bedingungen jedes ausgewählten Angebots vor einem leeren parallelen Entwurf. Keine Aufrufe oder Abbuchungen. Anweisungen eingeben und neue Bedingungen separat bestätigen.", replace: "Aktuellen Workflow-Entwurf einschließlich Anweisungen und Compute-Auswahl ersetzen?", unavailable: "Die ausgewählten Angebote wurden geändert oder sind nicht verfügbar. Der Entwurf wurde nicht ersetzt. Katalog aktualisieren und neu auswählen." },
  "zh-Hant": { load: "使用選取的比較方案", help: "準備空白平行草稿前檢查每個方案的目前條件。不會呼叫或扣款。請輸入指示並另行確認新條件。", replace: "是否取代目前工作流程草稿、指示及運算選取項目？", unavailable: "選取方案已變更或無法使用。草稿未被取代。請重新整理目錄並選取。" },
} as const;

const field = "w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] p-2";
const blank = { offer_id: "", fallback_id: "", instruction: "" };

export function Workflow({ ownerId, offers: initial, done, preset, comparisonIds }: { ownerId: string; offers: Offer[]; done: () => void; preset?: (typeof blank)[]; comparisonIds?: readonly string[] }) {
  const { lang } = useLanguage();
  const t = workflowText[lang];
  const c = paid[lang];
  const [steps, setSteps] = useState(preset ?? [blank, blank]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [quoteFailed, setQuoteFailed] = useState(false);
  const [pendingQuote, setPendingQuote] = useState<string|null>(null);
  const [recoveryReady,setRecoveryReady]=useState(false);
  const [recoveryBlocked,setRecoveryBlocked]=useState(false);
  function restoreRecovery(){
    const restored=restoreWorkflowQuote(ownerId);
    setPendingQuote(restored.status==="pending"?restored.quoteId:null);
    setRecoveryBlocked(restored.status==="blocked");
    setRecoveryReady(true);
    return restored.status==="empty";
  }
  useLayoutEffect(()=>{restoreRecovery();},[ownerId]);
  // Do not execute a quote that returns after this draft was discarded.
  const active = useRef(false);
  useLayoutEffect(() => { active.current=true; return () => {active.current=false;}; }, []);
  const [approvalKey, setApprovalKey] = useState<string | null>(null);
  const setConfirmed = (value: boolean) => setApprovalKey(value ? currentApproval : null);
  const [compute,attach]=useState("");
  const ru=lang==="ru";
  const [extra,setExtra]=useState<Offer[]>([]);
  const [teamOffers,setTeamOffers]=useState<Offer[]>([]);
  const [teamLoadError,setTeamLoadError]=useState(false);
  const comparisonKey=JSON.stringify(comparisonIds??[]);
  const latestComparison=useRef(comparisonKey);
  useLayoutEffect(()=>{latestComparison.current=comparisonKey;},[comparisonKey]);
  const canLoadComparison=!!comparisonIds&&comparisonIds.length>=2&&comparisonIds.length<=5&&!preset;
  // Previously chosen public snapshots are not execution terms. A freshly
  // inspected team takes precedence over an older visible catalogue page.
  const baseOffers=[...teamOffers,...initial.filter(x=>!teamOffers.some(v=>v.id===x.id))];
  const offers=[...baseOffers,...extra.filter(x=>!baseOffers.some(v=>v.id===x.id))];
  const [plan,setPlan]=useState<Plan|null>(null);
  const [priority,setPriority]=useState("balanced");
  const [optimizationError,setOptimizationError]=useState(false);
  async function optimize(){
    setBusy(true);setError(false);setPlan(null);setOptimizationError(false);
    try{
      const data=await apiFetch("/ai-models/optimize",{method:"POST",body:JSON.stringify({offer_ids:steps.map(s=>s.offer_id),priority})});
      if(!active.current)return;
      setPlan(readOptimizerPlan(data,steps.map(s=>s.offer_id),priority,new Date().toISOString()));
    }catch{if(active.current)setOptimizationError(true)}finally{setBusy(false)}
  }
  const [mode,setMode]=useState("sequential");
  const [teamMode,setTeamMode]=useState<"parallel"|"synthesis"|null>(null);
  const [appliedTeamTask,setAppliedTeamTask]=useState("");
  const [sharedTask,setSharedTask]=useState("");
  const task=sharedTask.trim();
  const taskReady=task.length>0&&task.length<=500&&!task.includes("\0");
  const invalidMerge=mode==="synthesis"&&steps.length<3;
  const [recipe,setRecipe]=useState<{id:string;price_eur:string;author_id:string}|null>(null);
  const [recipeId,setRecipeId]=useState("");
  const [price,setPrice]=useState("0.01");
  const [model,setModel]=useState("");
  const [tail,setTail]=useState<{node_id:string;backup_id?:string;charge_acp:string}|null>(null);
  const [consent,setConsent]=useState(false);
  const taskContext = teamMode === "synthesis" ? (ru ? "Исходная задача: " : "Original task: ") + appliedTeamTask + "\n\n" : "";
  const normalized=steps.map((s,i)=>({
    ...s,
    fallback_id:s.fallback_id||null,
    instruction:(i === steps.length-1 ? taskContext : "") + s.instruction.trim(),
  }));
  const overlongTeam=!!taskContext && normalized[normalized.length-1].instruction.length>500;
  const complete=steps.every(s=>s.instruction.trim() && s.offer_id);
  async function recipeAction(create:boolean){
    if(create&&!window.confirm(ru?"Все инструкции станут доступны по ID. Не публикуйте секреты.":"Anyone with the ID can read all instructions. Do not publish secrets."))return;
    setBusy(true);setError(false);setConfirmed(false);
    try{
      if(create){
        const result=await apiFetch("/ai-models/recipes",{method:"POST",body:JSON.stringify({steps:normalized,price_eur:price,mode})});
        setRecipeId(result.id);done();
      }else{
        const result=await apiFetch("/ai-models/recipes/"+encodeURIComponent(recipeId.trim()),{cache:"no-store"});
        change(result.steps.map((s:typeof blank)=>({...s,fallback_id:s.fallback_id||""})));
        setRecipe(result);setMode(result.mode||"sequential");setTeamMode(null);
      }
    }catch{setError(true)}finally{setBusy(false)}
  }
  const selected = steps.map(s => offers.find(o => o.id === s.offer_id));
  const compareText = comparisonCopy[lang];
  const sameOffer = (a: Offer | undefined, b: Offer) =>
    !!a && a.id === b.id && a.model === b.model && Number(a.price_eur) === Number(b.price_eur);
  // A recommendation is a snapshot, not an accepted quote. Refuse to apply
  // if the displayed catalogue disagrees with either side of that snapshot.
  const stalePlan = !!plan && (
    plan.original_offers.some((o,i)=>!sameOptimizerOffer(selected[i],o)) ||
    plan.offers.some((o,i)=>o.model!==plan.original_offers[i].model ||
      (offers.some(a=>a.id===o.id) && !sameOptimizerOffer(offers.find(a=>a.id===o.id),o)))
  );
  const latestOptimizer=useRef({plan,stalePlan,steps,priority,ownerId});
  useLayoutEffect(()=>{latestOptimizer.current={plan,stalePlan,steps,priority,ownerId};},[plan,stalePlan,steps,priority,ownerId]);
  async function applyOptimization() {
    if(!plan||stalePlan||busy||!recoveryReady||recoveryBlocked||pendingQuote||!restoreRecovery())return;
    const captured=plan, originalSteps=steps, ids=steps.map(s=>s.offer_id);
    setBusy(true);setOptimizationError(false);setConfirmed(false);
    try {
      // The optimizer uses the complete current inventory and checks repeated
      // demand for the same provider. A catalogue page cannot establish that.
      const data=await apiFetch("/ai-models/optimize",{method:"POST",cache:"no-store",body:JSON.stringify({offer_ids:ids,priority})});
      if(!active.current)return;
      const current=latestOptimizer.current;
      const fresh=readOptimizerPlan(data,ids,priority,new Date().toISOString());
      if(current.plan!==captured||current.stalePlan||current.steps!==originalSteps||
         current.priority!==priority||current.ownerId!==ownerId||!sameOptimizerPlan(captured,fresh))throw Error();
      if(!restoreRecovery())return;
      setExtra(previous=>Array.from(new Map([...previous,...fresh.offers].map(o=>[o.id,o])).values()));
      change(originalSteps.map((s,i)=>({...s,offer_id:fresh.offers[i].id,fallback_id:""})));
    } catch {
      if(active.current){setPlan(null);setOptimizationError(true);}
    } finally {if(active.current)setBusy(false);}
  }
  function downloadComparison() {
    if (!plan) return;
    // Do not export workflow instructions, account data, provider credentials,
    // attached results, or opaque additional fields from the API.
    const evidence = (o: Evidence) => ({
      offer_id:o.id, model:o.model, price_eur:o.price_eur,
      probe_latency_ms:o.latency_ms, paid_order_rate_pct:o.rating,
      paid_orders:o.paid, refunded_orders:o.refunded,
    });
    downloadWorkflowJson("ancap-optimizer-comparison-v1.json", {
      schema:"ancap.optimizer-comparison.v1",
      received_at_client_utc:plan.received_at,
      priority:plan.priority,
      scope:"model_calls_only",
      catalog_comparison:stalePlan?"observed_conflict":"no_observed_conflict",
      before_eur:plan.initial_price_eur,
      suggested_eur:plan.price_eur,
      suggested_saving_acp:plan.saving_acp,
      steps:plan.offers.map((o,i)=>({
        position:i+1, before:evidence(plan.original_offers[i]), suggested:evidence(o),
      })),
      limitations:[
        "Captured recommendation, not an accepted quote or reserved capacity.",
        "Client timestamp; catalog status only compares offers visible to this builder.",
        "Probe latency is not task duration; paid/refunded counts and rate describe supplier history, not model accuracy.",
        "No full candidate inventory, provider invoice costs, recipe fees or Compute costs included.",
      ],
    });
  }
  function evidenceLine(o: Evidence) {
    return `${o.model} · ${o.id} · €${o.price_eur} · ${compareText.probe}: ${o.latency_ms==null?"—":o.latency_ms+" ms"} · ${o.rating==null?"—":o.rating+"%"} · ${o.paid}/${o.refunded} ${compareText.sample}`;
  }
  const workerCount=steps.length-(teamMode==="synthesis"?1:0);
  const teamWorkers=selected.slice(0,workerCount);
  const modelKey=(model:string)=>model.trim().toLowerCase();
  const invalidTeam=!!teamMode&&(workerCount<2||teamWorkers.some(o=>!o?.model.trim())||new Set(teamWorkers.map(o=>modelKey(o?.model||""))).size!==workerCount);
  const backups = steps.map(s => s.fallback_id ? offers.find(o => o.id === s.fallback_id) : null);
  const invalidBackup = steps.some((s,i) => !!s.fallback_id && (!backups[i] || !selected[i] ||
    s.fallback_id === s.offer_id || backups[i]?.model !== selected[i]?.model ||
    Number(backups[i]?.price_eur) !== Number(selected[i]?.price_eur)));
  const amount = selected.reduce((sum,o) => sum + Math.round(Number(o?.price_eur || 0) * 100), 0);
  const author=Math.round(Number(recipe?.price_eur||0)*100);
  const total=amount+author+Number(tail?.charge_acp||0);
  // Bind approval to the actual normalized instructions, selected catalogue
  // terms, optional recipe and Compute hand-off, not just the total.
  const publicTerm = (o: Offer | undefined | null) => o ? [o.id,o.model,Number(o.price_eur)] : null;
  const currentApproval = JSON.stringify([mode,normalized,selected.map(publicTerm),backups.map(publicTerm),
    recipe?.id,recipe?.author_id,recipe?.price_eur,model,tail?.node_id,tail?.backup_id,tail?.charge_acp,consent,compute,total]);
  const confirmed = approvalKey === currentApproval;
  useEffect(() => { setApprovalKey(null); }, [currentApproval]);
  function change(next: typeof steps) {
    setSteps(next);setPlan(null);setOptimizationError(false);setRecipe(null);setConsent(false);
    setConfirmed(false);
    setError(false);
  }
  function option(o: Offer) {
    return <option key={o.id} value={o.id}>{o.model} · €{o.price_eur} · {o.id.slice(0,8)}</option>;
  }
  function prepareTeam(next:"parallel"|"synthesis"){
    if(busy||preset||recipe||!taskReady)return;
    const draft=[...steps];
    if(next==="synthesis"&&draft.length<3)draft.push(blank);
    const synthesisInstruction=ru
      ?"Сопоставь ответы на исходную задачу. Дай общий вывод, отметь расхождения и не добавляй неподтверждённых фактов."
      :"Compare the answers to the original task. Summarize agreements, note disagreements, and do not invent facts.";
    const nextSteps=draft.map((step,i)=>({
      ...step,
      instruction:next==="synthesis"&&i===draft.length-1
        ?(mode==="synthesis"&&steps.length>=3&&step.instruction.trim()?step.instruction:synthesisInstruction)
        :task,
    }));
    if(steps.some((step,i)=>step.instruction.trim()&&step.instruction.trim()!==nextSteps[i].instruction.trim())
      &&!window.confirm(ru?"Заменить существующие инструкции новой общей задачей?":"Replace existing instructions with the new shared task?"))return;
    change(nextSteps);
    setMode(next);setTeamMode(next);setAppliedTeamTask(task);
  }
  function addStep(){
    const next={...blank,instruction:teamMode?steps[0].instruction:""};
    change(teamMode==="synthesis"?[...steps.slice(0,-1),next,steps[steps.length-1]]:[...steps,next]);
  }
  function removeStep(){
    change(teamMode==="synthesis"?[...steps.slice(0,-2),steps[steps.length-1]]:steps.slice(0,-1));
  }
  async function loadComparison(){
    if(!canLoadComparison||!comparisonIds||busy||!recoveryReady||recoveryBlocked||pendingQuote)return;
    if(!restoreRecovery())return;
    if((steps.some(s=>s.instruction.trim()||s.offer_id||s.fallback_id)||sharedTask||model||compute||recipeId)
       &&!window.confirm(teamSelectionCopy[lang].replace))return;
    const ids=[...comparisonIds], key=comparisonKey;
    setBusy(true);setTeamLoadError(false);
    try {
      const params=new URLSearchParams();
      ids.forEach(id=>params.append("offer_id",id));
      const data=await apiFetch("/ai-models/team-offers?"+params.toString(),{cache:"no-store"});
      if(!active.current)return;
      if(latestComparison.current!==key)throw Error();
      const next=readTeamSelection(ids,data);
      if(!restoreRecovery())return;
      setTeamOffers(next);setExtra([]);
      change(next.map(o=>({...blank,offer_id:o.id})));
      attach("");setMode("parallel");setTeamMode(null);setAppliedTeamTask("");setSharedTask("");
      setTail(null);setModel("");setRecipeId("");setQuoteFailed(false);
    } catch { if(active.current)setTeamLoadError(true); }
    finally { if(active.current)setBusy(false); }
  }
  function resetSubmittedDraft(){
    change(preset ?? [blank, blank]);
    setTeamOffers([]);setTeamLoadError(false);
    attach("");setMode("sequential");setTeamMode(null);setSharedTask("");setTail(null);setModel("");setRecipeId("");
    setPendingQuote(null);setQuoteFailed(false);
    document.getElementById("orders")?.scrollIntoView();
  }
  async function checkSubmission(){
    if(busy||!pendingQuote)return;
    setBusy(true);
    try{
      const order=await apiFetch("/ai-models/orders/"+encodeURIComponent(pendingQuote),{cache:"no-store"});
      if(!active.current)return;
      if(!matchesSubmittedOrder(order,pendingQuote)||!clearWorkflowQuote(ownerId,pendingQuote))throw Error();
      resetSubmittedDraft();done();
    }catch{ /* Absence or a failed read is not proof that execution never started. */ }
    finally{if(active.current)setBusy(false);}
  }
  if (!offers.length && !pendingQuote && !recoveryBlocked && !canLoadComparison) return null;
  return <details id={comparisonIds ? "comparison-workflow" : undefined} className="my-5 scroll-mt-24 rounded-2xl border border-[var(--border)] p-4">
    <summary className="cursor-pointer text-lg font-semibold">{preset ? "Workflow · " + preset.length + " · " + amount + " ACP" : "Workflow · 2–5"}</summary>
    <form className="mt-4 grid gap-4 text-sm" onSubmit={async event => {
      event.preventDefault();
      if (busy || !recoveryReady || recoveryBlocked || pendingQuote || invalidMerge || invalidTeam || invalidBackup || overlongTeam || !complete || !confirmed || (model&&(!tail||!consent)) || selected.some(o => !o)) return;
      if(!restoreRecovery()){setConfirmed(false);return;}
      setBusy(true);setError(false);setQuoteFailed(false);
      let attemptedQuote: string|null = null;
      try {
        const quote = await apiFetch("/ai-models/quotes", { method:"POST", body:JSON.stringify({
          request_id:crypto.randomUUID(), offer_ids:steps.map(s => s.offer_id),
        }) });
        if (!active.current) return;
        if (typeof quote.id !== "string" || !quote.id || quote.status !== "current" || Number(quote.estimate.charge_acp) !== amount ||
          !Array.isArray(quote.offer_terms) || quote.offer_terms.length !== selected.length ||
          !selected.every((o,i) => !!o && sameOffer(quote.offer_terms[i],o))) throw Error();
        const quoteId: string = quote.id;
        if(!persistWorkflowQuote(ownerId,quoteId)){
          if(restoreRecovery())setRecoveryBlocked(true);
          setConfirmed(false);return;
        }
        attemptedQuote = quoteId;
        setPendingQuote(quoteId);
        const order=await apiFetch("/ai-models/quotes/" + encodeURIComponent(quoteId) + "/workflow", {method:"POST",body:JSON.stringify({
          steps:normalized,...(mode==="sequential"?{}:{mode}),
          recipe_id:recipe?.id,
          compute:tail?{operation:model,node_id:tail.node_id,backup_id:tail.backup_id,charge_acp:tail.charge_acp,consent_public:consent}:undefined,
          confirmed_acp:recipe||tail?String(total):quote.estimate.charge_acp, confirm_external_review_48h:true,
          compute_order_id:compute || undefined,
        })});
        if (!active.current) return;
        if(!matchesSubmittedOrder(order,quoteId)||!clearWorkflowQuote(ownerId,quoteId))throw Error();
        resetSubmittedDraft();
      } catch {
        if (active.current) {setConfirmed(false);if(attemptedQuote)setPendingQuote(attemptedQuote);else setQuoteFailed(true);}
      } finally {
        if (active.current) setBusy(false);
        if (attemptedQuote) done();
      }
    }}>
      {canLoadComparison&&<fieldset className="grid gap-2 rounded-xl border p-3" disabled={busy||!recoveryReady||recoveryBlocked||!!pendingQuote}>
        <button type="button" className="font-semibold underline" onClick={()=>void loadComparison()}>{teamSelectionCopy[lang].load} ({comparisonIds?.length})</button>
        <p className="text-xs text-[var(--text-muted)]">{teamSelectionCopy[lang].help}</p>
        {teamLoadError&&<p role="status">{teamSelectionCopy[lang].unavailable}</p>}
      </fieldset>}
      {!preset && !recipe && <AgencyDraft ru={ru} disabled={busy || !!pendingQuote} apply={instructions => {
        if (busy || pendingQuote) return false;
        if ((steps.some(s => s.instruction.trim() || s.offer_id || s.fallback_id) || sharedTask || model || compute || recipeId) &&
            !window.confirm(ru ? "Заменить текущие шаги и сбросить выбор моделей и Compute?" : "Replace draft and clear models and Compute?")) return false;
        change(instructions.map(instruction => ({ ...blank, instruction })));
        attach(""); setMode("sequential"); setTeamMode(null); setAppliedTeamTask(""); setSharedTask("");
        setTail(null); setModel(""); setRecipeId(""); setQuoteFailed(false);
        return true;
      }} />}
      {!preset&&!recipe&&<fieldset disabled={busy} className="grid gap-3 rounded-xl border p-3">
        <legend>{ru?"Команда моделей":"Model team"}</legend>
        <label>{ru?"Общая задача для моделей":"Shared task for the models"}
          <input type="text" maxLength={500} className={field} value={sharedTask} onChange={e=>setSharedTask(e.target.value)}/>
        </label>
        <div className="flex flex-wrap gap-3">
          <button type="button" disabled={!taskReady} onClick={()=>prepareTeam("parallel")}>
            {ru?"Сравнить ответы":"Compare answers"}
          </button>
          <button type="button" disabled={!taskReady} onClick={()=>prepareTeam("synthesis")}>
            {ru?"Объединить ответы":"Combine answers"}
          </button>
        </div>
        <p>{ru?"Выбери разные модели для первых ответов. В режиме объединения последний, отдельно оплачиваемый шаг получает исходную задачу и ответы и делает вывод. Это несколько моделей в одной задаче, не объединение GPU.":"Select different models for the initial answers. In combine mode, the separately priced final step receives the original task and their answers. This is a multi-model workflow, not GPU pooling."}</p>
      </fieldset>}
      <label>{ru?"Выполнение шагов":"Step execution"}
        <select className={field} disabled={busy||!!recipe} value={mode} onChange={e=>{setMode(e.target.value);setTeamMode(null);setConfirmed(false);setConsent(false)}}>
          <option value="sequential">{ru?"Последовательно":"Sequential"}</option>
          <option value="parallel">{ru?"Параллельно, показать все ответы":"Parallel, show all answers"}</option>
          <option value="synthesis">{ru?"Параллельно, последний шаг объединяет ответы":"Parallel, last step combines answers"}</option>
        </select>
      </label>
      {invalidMerge&&<p role="status">{ru?"Добавьте третий шаг для объединения ответов.":"Add a third step to combine answers."}</p>}
      {overlongTeam&&<p role="status">{ru?"Сократите исходную задачу или итоговую инструкцию: вместе они должны уложиться в 500 символов.":"Shorten the original task or synthesis instruction: together they must fit within 500 characters."}</p>}
      {invalidBackup&&<p role="status">{compareText.stale}</p>}
      {invalidTeam&&<p role="status">{ru?"Для первых ответов нужны разные выбранные модели.":"Select different models for the initial answers."}</p>}
      {steps.map((s,i) => {
        const patch = (update: Partial<typeof blank>) => change(steps.map((item,k) => i === k ? {...item,...update} : item));
        const primary = selected[i];
        return <fieldset key={i} disabled={busy||!!recipe} className="grid min-w-0 gap-3 rounded-xl bg-[var(--bg)] p-3 sm:grid-cols-2">
          <label>{teamMode==="synthesis"&&i===steps.length-1?(ru?"Модель для итогового вывода":"Synthesis model"):`${t.step} ${i+1}`}
            <select className={field} disabled={!!preset} required value={s.offer_id} onChange={e => patch({offer_id:e.target.value,fallback_id:""})}>
              <option value="">{aiMarket[lang].choose}</option>
              {offers.map(option)}
            </select>
          </label>
          <label>{t.backup}
            <select className={field} aria-label={t.backup+" "+(i+1)} value={s.fallback_id} onChange={e => patch({fallback_id:e.target.value})}>
              <option value="">{t.none}</option>
              {offers.filter(o => o.id !== s.offer_id && o.model === primary?.model && o.price_eur === primary.price_eur).map(option)}
            </select>
          </label>
          <label className="sm:col-span-2">{teamMode==="synthesis"&&i===steps.length-1?(ru?"Инструкция для итогового вывода":"Synthesis instruction"):`${t.instruction} ${i+1}`}
            <textarea required maxLength={500} className={field} value={s.instruction} onChange={e => patch({instruction:e.target.value})}/>
          </label>
        </fieldset>;
      })}
      {!preset && !recipe && <div className="flex flex-wrap gap-4">
        {steps.length < 5 && <button type="button" disabled={busy} onClick={addStep}>+ {t.add}</button>}
        {steps.length > (teamMode==="synthesis"?3:2) && <button type="button" disabled={busy} onClick={removeStep}>− {t.remove}</button>}
      </div>}
      {!preset&&!recipe&&<fieldset disabled={busy} className="grid gap-3 rounded-xl border p-3">
        <legend>{ru?"Подбор поставщиков ИИ":"AI provider selection"}</legend>
        <select className={field} aria-label={ru?"Критерий подбора":"Selection priority"} value={priority} onChange={e=>{setPriority(e.target.value);setPlan(null);setOptimizationError(false)}}>
          <option value="balanced">{ru?"Баланс":"Balanced"}</option>
          <option value="price">{ru?"Минимальная стоимость":"Lowest cost"}</option>
          <option value="latency">{ru?"Время проверки":"Probe latency"}</option>
          <option value="reliability">{ru?"Доля успешных заказов":"Paid order rate"}</option>
        </select>
        <p className="text-xs text-[var(--text-muted)]">{optimizerPolicyCopy[lang]}</p>
        <button type="button" disabled={!selected.every(Boolean)} onClick={optimize}>{ru?"Сравнить цены той же модели":"Compare same-model offers"}</button>
        {optimizationError&&<p role="status">{optimizerErrorCopy[lang]}</p>}
        {plan&&<>
          <p>{compareText.aiOnly} · €{plan.initial_price_eur} → €{plan.price_eur}</p>
          {plan.offers.map((o,i)=><div key={i} className="break-all">
            <p>{i+1}. {compareText.before}: {evidenceLine(plan.original_offers[i])}</p>
            <p>{compareText.after}: {evidenceLine(o)}</p>
          </div>)}
          <p>{ru?"Экономия":"Savings"} · {plan.saving_acp} ACP</p>
          <p>{compareText.note}</p>
          <button type="button" onClick={downloadComparison}>{compareText.download}</button>
          {stalePlan&&<p role="status">{compareText.stale}</p>}
          <p className="text-xs text-[var(--text-muted)]">{optimizerApplyCopy[lang]}</p>
          <button type="button" disabled={stalePlan||!recoveryReady||recoveryBlocked||!!pendingQuote} onClick={()=>void applyOptimization()}>{ru?"Применить и сбросить резервных поставщиков":"Apply and clear backups"}</button>
        </>}
      </fieldset>}
      {!preset&&<fieldset disabled={busy} className="grid gap-2 rounded-xl border p-3">
        <legend>{ru?"Шаблон Workflow":"Workflow recipe"}</legend>
        <div className="flex flex-wrap gap-2">
          <input className={field} readOnly={!!recipe} aria-label="Recipe ID" placeholder="Recipe ID" value={recipeId} onChange={e=>{setRecipeId(e.target.value);setRecipe(null);setConfirmed(false)}}/>
          {recipe?<button type="button" onClick={()=>{change([blank,blank]);setRecipeId("");}}>{ru?"Закрыть шаблон":"Close recipe"}</button>:<button type="button" disabled={!recipeId} onClick={()=>void recipeAction(false)}>{ru?"Загрузить по ID":"Load by ID"}</button>}
        </div>
        {recipe?<p className="break-all">{ru?"Автор":"Author"} · {recipe.author_id} · €{recipe.price_eur}</p>:<>
          <label>{ru?"Цена автора, EUR":"Author price, EUR"}<input type="number" step="0.01" min="0.01" max="10" value={price} onChange={e=>setPrice(e.target.value)}/></label>
          <button type="button" disabled={!complete||invalidMerge||invalidTeam||overlongTeam} onClick={()=>void recipeAction(true)}>{ru?"Опубликовать по ID":"Publish by ID"}</button>
        </>}
      </fieldset>}
      <fieldset disabled={busy} className="grid gap-2 rounded-xl border p-3">
        <label>{ru?"Итоговая обработка":"Final processing"}
          <select className={field} value={model} onChange={e=>{setModel(e.target.value);setTail(null);setConfirmed(false);setConsent(false)}}>
            <option value="">{t.none}</option>
            <option value="stats">{ru?"Ответ ИИ и статистика текста на CPU":"AI answer and CPU text statistics"}</option>
            {Object.entries(models).map(([id,name])=><option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        {model&&<button type="button" onClick={async()=>{
          setBusy(true);setTail(null);setConsent(false);setConfirmed(false);setError(false);
          try{
            const next=await apiFetch("/compute/match?bundle=true&max_eur=10&operation="+model,{cache:"no-store"});
            if(!next)throw Error();
            setTail(next);
          }catch{setError(true)}finally{setBusy(false)}
        }}>{ru?"Подобрать узлы":"Find compute nodes"}</button>}
        {tail&&<>
          <p className="break-all">{tail.node_id} · {ru?"Резерв":"Backup"} · {tail.backup_id||t.none}</p>
          <label><input type="checkbox" required checked={consent} onChange={e=>{setConsent(e.target.checked);setConfirmed(false)}}/> {ru?"Разрешаю передачу публичного ответа ИИ указанным узлам, включая повтор при сбое.":"Send the public AI answer to these nodes, including retry on failure."}</label>
        </>}
        {(recipe||tail)&&<p>AI {amount} + {ru?"Автор":"Author"} {author} + Compute {tail?.charge_acp||0} = {total} ACP</p>}
      </fieldset>
      <Attachment id={compute} change={id=>{attach(id);setConfirmed(false);}} disabled={busy}/>
      <label><input disabled={busy} required type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/> {mode==="sequential"?t.share:mode==="parallel"?(ru?"Отправить каждому исполнителю только его инструкцию.":"Send each provider only its own instruction."):(ru?"Передать все ответы исполнителю последнего шага. Общий запрос до 2 000 символов.":"Forward all answers to the final provider. Combined prompt limit 2,000 characters.")} {c.confirm}</label>
      <button disabled={busy || !recoveryReady || recoveryBlocked || !!pendingQuote || invalidMerge || invalidTeam || invalidBackup || overlongTeam || !!(model&&(!tail||!consent)) || !confirmed || !selected.every(Boolean) || steps.some(s => s.instruction.length > 500 || !s.instruction.trim())} className="rounded-xl bg-emerald-400 p-3 font-semibold text-slate-950 disabled:opacity-50">
        {busy ? aiMarket[lang].loading : c.reserve + " €" + (total/100).toFixed(2) + " · " + total + " ACP"}
      </button>
      {recoveryBlocked && <p role="alert">{c.workflowRecoveryBlocked}</p>}
      {quoteFailed && <p role="alert">{c.quoteFailed}</p>}
      {pendingQuote && <div role="alert" className="grid gap-2">
        <p>{c.submissionUncertain} <span className="break-all">{pendingQuote}</span></p>
        <button type="button" disabled={busy} onClick={()=>void checkSubmission()}>{c.checkSubmission}</button>
        <a href="#orders">{c.open}</a>
      </div>}
      {error && <a role="alert" href="#orders">{aiMarket[lang].error} {c.retry}</a>}
    </form>
  </details>;
}
