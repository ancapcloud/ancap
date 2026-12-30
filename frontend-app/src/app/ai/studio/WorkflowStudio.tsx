"use client";
import Link from "next/link";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Navigation } from "@/components/Navigation";
import { useAuth } from "@/components/AuthProvider";
import { useLanguage } from "@/components/LanguageProvider";
import { ApiError, apiFetch } from "@/lib/api";
import { workflowOpsCopy } from "@/locales/workflowOps";
import { aiMarket } from "@/locales/aiMarket";
import { ResearchPanel } from "./ResearchPanel";
import { QualityPreview } from "./QualityPreview";
import { BatchCsvPreview, type CsvImportStatus } from "./BatchCsvPreview";
import { QualityCaseEditor } from "./QualityCaseEditor";
import { validDraftQualityCases } from "./qualityCases";
import { VersionComparison } from "./VersionComparison";
import { editorRevisionStatus } from "./editorRevisionStatus";
import { DraftCost, StepModel, useStepOffers } from "./StepModel";
import { Workflow } from "../models/Workflow";
import { PaidOrders } from "../models/PaidOrders";
import { clearStudioRun, isRejectedBeforeEnqueue, matchesStudioRun, persistStudioRun, restoreStudioRun, runRecoveryCopy, type SubmittedStudioRun } from "./runRecovery";
import { researchPacketCopy, researchClientExportCopy } from "@/locales/researchOps";
import {
  downloadWorkflowJson,
  parseWorkflowCsvBytes,
  WORKFLOW_CSV_MAX_BYTES,
  parseWorkflowPlanBytes,
  WORKFLOW_PLAN_MAX_BYTES,
  portableDraftPlan,
  starterTemplatePlan,
  quoteWorkflowPlan,
  resultSummary,
} from "@/lib/workflowOps";

type DocumentInput = { name: string; content: string };
type Project = {
  id: string;
  owner_user_id: string;
  members: Record<string, string>;
  name: string;
  context: { text?: string; documents?: DocumentInput[] };
  retention_days: number;
};
type Connection = {
  id: string;
  name: string;
  kind: string;
  config: Record<string, string>;
  credential_stored: boolean;
  allow_delivery: boolean;
};
type Definition = {
  name: string;
  project_id: string;
  steps: { slug: string; inputs: Record<string, unknown>; model_offer_id?: string }[];
  inputs: Record<string, unknown>;
  coin_ids: string[];
  require_review: boolean;
  connection_ids: string[];
  provider_connection_id: string | null;
  test_cases: { name: string; required_text: string[] }[];
};
type PlanImport = { status: "idle" | "reading" | "stale" } |
  { status: "invalid"; error: string } |
  { status: "ready"; revision: number; definition: Definition };
type Automation = {
  id: string;
  owner_user_id: string;
  project_id: string;
  name: string;
  versions: { version: number; definition: Definition; hash: string }[];
  published_version: number | null;
  enabled: boolean;
  interval_minutes: number;
  monthly_budget_acp: string;
  spent_acp: string;
  budget_month?: string | null;
};
type Operation = {
  id: string;
  owner_user_id: string;
  automation_id: string | null;
  kind: string;
  state: string;
  review_hash?: string;
  cost_acp: string;
  progress: {
    research_packets?: {version:number;hash:string;packet:unknown}[];
    research_approval?: {packet_hash:string};
    reviewed_output?: unknown;
    cursor?: number;
    output?: unknown;
    items?: {
      run_id: string;
      output: unknown;
      quality: unknown;
      row: number;
      step: number;
    }[];
    quality?: unknown;
    deliveries?: { connection_id: string; state: string; message?: string }[];
    error?: string;
  };
};
type CatalogItem = {
  slug: string;
  title: string;
  price: { amount: string; currency: string };
};
type Workspace = {
  user_id: string;
  is_operator: boolean;
  projects: Project[];
  connections: Connection[];
  automations: Automation[];
  runs: Operation[];
};
const emptyWorkspace: Workspace = {
  user_id: "",
  is_operator: false,
  projects: [],
  connections: [],
  automations: [],
  runs: [],
};
const field =
  "w-full min-w-0 rounded-xl border border-[var(--border)] bg-[var(--bg)] px-3 py-2.5 text-sm text-[var(--text)]";
const button =
  "rounded-xl border border-[var(--border)] px-4 py-2.5 text-sm font-semibold disabled:opacity-40";
const panel =
  "rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 sm:p-7";

type QualityCheck = { name?: string; passed?: boolean; missing?: string[]; found?: string[]; required_text?: string[] };
type QualityPassport = { passed?: boolean; checks?: QualityCheck[]; scope?: string };

function QualityChecks({ quality, note, title }: { quality: unknown; note: string; title: string }) {
  const passport = quality as QualityPassport;
  const checks = Array.isArray(passport?.checks) ? passport.checks : [];
  return (
    <details className="mt-4" open>
      <summary>{title}{passport?.passed === false ? " · failed" : passport?.passed ? " · passed" : ""}</summary>
      <p className="mt-2 text-xs leading-6 text-[var(--text-muted)]">{note}</p>
      <ul className="mt-3 space-y-2 text-sm">
        {checks.map((check, index) => (
          <li key={`${check.name || "check"}-${index}`} className="rounded-xl border border-[var(--border)] p-3">
            <div className="font-medium">{check.name || "check"} · {check.passed ? "passed" : "failed"}</div>
            {check.found?.length ? <div className="mt-1 text-xs">Found: {check.found.join(", ")}</div> : null}
            {check.missing?.length ? <div className="mt-1 text-xs">Missing: {check.missing.join(", ")}</div> : null}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function WorkflowStudio() {
  const { lang } = useLanguage();
  const c = workflowOpsCopy[lang];
  const { isAuthenticated, isLoading, user } = useAuth();
  const [tab, setTab] = useState("trial"),
    [data, setData] = useState<Workspace>(emptyWorkspace),
    [catalog, setCatalog] = useState<CatalogItem[]>([]),
    [studioTemplates, setStudioTemplates] = useState<{ id: string; title: string; summary: string; steps: { slug: string }[]; test_cases: { name?: string; required_text: string[] }[]; note?: string; sellable?: boolean; executes?: boolean }[]>([]),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  // Scope pending metadata to the authenticated buyer and this tab session.
  // Restore before allowing a paid POST; storage failures must fail closed.
  const pendingRunsRef = useRef(new Map<string, SubmittedStudioRun>());
  const [pendingRuns, setPendingRuns] = useState<Record<string, SubmittedStudioRun>>({});
  const [storageState, setStorageState] = useState<{ownerId: string; blocked: boolean} | null>(null);
  const ownerId = isAuthenticated ? user?.id : undefined;
  const pendingRun = ownerId ? pendingRuns[ownerId] : undefined;
  const storageReady = !!ownerId && storageState?.ownerId === ownerId && !storageState.blocked;
  const recovery = runRecoveryCopy[lang];
  useEffect(() => {
    if (!ownerId) { setStorageState(null); return; }
    const restored = restoreStudioRun(ownerId);
    if (restored.status === "pending") {
      // Preserve object identity for an already active submission.
      if (!pendingRunsRef.current.has(ownerId)) pendingRunsRef.current.set(ownerId, restored.run);
      setPendingRuns(Object.fromEntries(pendingRunsRef.current));
    }
    setStorageState({ownerId, blocked: restored.status === "blocked"});
  }, [ownerId]);
  function rememberRun(submitted: SubmittedStudioRun): boolean {
    if (!persistStudioRun(submitted)) {
      setStorageState({ownerId: submitted.ownerId, blocked: true});
      return false;
    }
    pendingRunsRef.current.set(submitted.ownerId, submitted);
    setPendingRuns(Object.fromEntries(pendingRunsRef.current));
    return true;
  }
  function forgetRun(submitted: SubmittedStudioRun): boolean {
    if (pendingRunsRef.current.get(submitted.ownerId) !== submitted || !clearStudioRun(submitted)) return false;
    pendingRunsRef.current.delete(submitted.ownerId);
    setPendingRuns(Object.fromEntries(pendingRunsRef.current));
    return true;
  }
  const offers = useStepOffers(tab === "builder", user?.id);
  const [stepModels, setStepModels] = useState<string[]>([""]);
  const [paidRevision, setPaidRevision] = useState(0);
  const [projectId, setProjectId] = useState(""),
    [projectName, setProjectName] = useState(""),
    [context, setContext] = useState(""),
    [documents, setDocuments] = useState<DocumentInput[]>([]),
    [retention, setRetention] = useState(30),
    [inviteEmail, setInviteEmail] = useState(""),
    [inviteRole, setInviteRole] = useState("viewer");
  const [connectionName, setConnectionName] = useState(""),
    [kind, setKind] = useState("webhook"),
    [target, setTarget] = useState(""),
    [targetRange, setTargetRange] = useState("Sheet1!A:D"),
    [credential, setCredential] = useState(""),
    [deliveryConsent, setDeliveryConsent] = useState(false);
  const [automationId, setAutomationId] = useState(""),
    [autoName, setAutoName] = useState(""),
    [steps, setSteps] = useState<string[]>(["token-listing-pack"]),
    [stepInputs, setStepInputs] = useState<Record<string, unknown>[]>([{}]),
    [extraInputs, setExtraInputs] = useState<Record<string, unknown>>({}),
    [task, setTask] = useState(""),
    [reportLanguage, setReportLanguage] = useState<string>(lang),
    [assets, setAssets] = useState(""),
    [testCases, setTestCases] = useState<Definition["test_cases"]>([]),
    [previewRevision, setPreviewRevision] = useState(0),
    [requireReview, setRequireReview] = useState(true),
    [connectionIds, setConnectionIds] = useState<string[]>([]),
    [providerId, setProviderId] = useState(""),
    [version, setVersion] = useState(1),
    [loadedEditorLanguage, setLoadedEditorLanguage] = useState<string>(lang);
  const [interval, setIntervalMinutes] = useState(1440),
    [budget, setBudget] = useState(""),
    [confirmedSchedule, setConfirmedSchedule] = useState<string | null>(null),
    [maxCost, setMaxCost] = useState(""),
    [confirmedRun, setConfirmedRun] = useState<string | null>(null),
    [batchRows, setBatchRows] = useState<Record<string, string>[]>([]),
    [csvStatus, setCsvStatus] = useState<CsvImportStatus>("ready"),
    [csvError, setCsvError] = useState(""),
    [trialName, setTrialName] = useState(""),
    [trialDescription, setTrialDescription] = useState(""),
    [reviewNotes, setReviewNotes] = useState<Record<string, string>>({}),
    [editedResults, setEditedResults] = useState<Record<string, string>>({}),
    [economics, setEconomics] = useState<Record<string, unknown> | null>(null);
  const csvImportRevision = useRef(0);
  const planImportRevision = useRef(0);
  const [planImport, setPlanImport] = useState<PlanImport>({status: "idle"});
  const project = data.projects.find((p) => p.id === projectId);
  const automation = data.automations.find((a) => a.id === automationId);
  const isOwner = !automation || automation.owner_user_id === data.user_id;
  const paidOffers = offers?.external.filter(o => o.paid_available) ?? [];
  const paidSteps = steps.map((slug, i) => ({
    offer_id: stepModels[i],
    fallback_id: "",
    instruction: [catalog.find(t => t.slug === slug)?.title || slug, i === 0 ? task : ""].filter(Boolean).join("\n"),
  }));
  const paidReady = isOwner && !batchRows.length && !offers?.failed && steps.length >= 2 && steps.length <= 5 &&
    paidSteps.every(s => paidOffers.some(o => o.id === s.offer_id));
  const canEditProject =
    !project ||
    project.owner_user_id === data.user_id ||
    project.members?.[data.user_id] === "editor";
  const published = automation?.versions.find(v => v.version === automation.published_version);
  const selectedRevision = automation?.versions.find(v => v.version === version);
  // Manual/batch runs use the saved published revision, not the editor draft.
  const runConsentKey = csvStatus === "ready" && published && automation ? JSON.stringify([
    data.user_id, automation.id, published.version, published.hash, maxCost, batchRows,
  ]) : null;
  const spendConsent = runConsentKey !== null && confirmedRun === runConsentKey;
  useEffect(() => { setConfirmedRun(null); }, [runConsentKey]);
  const scheduleConsentKey = published && automation && !automation.enabled &&
    Number.isInteger(interval) && interval >= 60 && interval <= 43200 &&
    !!budget && Number.isFinite(Number(budget)) && Number(budget) > 0 && Number(budget) <= 210000000
    ? JSON.stringify([data.user_id, automation.id, published.version, published.hash, interval, budget, automation.interval_minutes, automation.monthly_budget_acp, automation.budget_month])
    : null;
  const scheduleConsent = scheduleConsentKey !== null && confirmedSchedule === scheduleConsentKey;
  useEffect(() => { setConfirmedSchedule(null); }, [scheduleConsentKey]);
  // The scheduler or another tab can change the stored schedule while this
  // builder is open. Keep edits on spend-only refreshes, but never restore
  // stale terms when a previously enabled schedule is paused remotely.
  const savedScheduleId = automation?.id;
  const savedScheduleEnabled = automation?.enabled;
  const savedScheduleInterval = automation?.interval_minutes;
  const savedScheduleBudget = automation?.monthly_budget_acp;
  useEffect(() => {
    if (!savedScheduleId || savedScheduleInterval === undefined || savedScheduleBudget === undefined) return;
    setIntervalMinutes(savedScheduleInterval);
    setBudget(Number(savedScheduleBudget) === 0 ? "" : savedScheduleBudget);
    setConfirmedSchedule(null);
  }, [savedScheduleId, savedScheduleEnabled, savedScheduleInterval, savedScheduleBudget]);
  const estimate = csvStatus === "ready" ? quoteWorkflowPlan(
    (published?.definition.steps || []).map(({slug}) => catalog.find((t) => t.slug === slug)?.price.amount || "invalid",
    ),
    Math.max(1, batchRows.length),
  ) : null;
  const workspaceRequest = useRef(0);
  const load = useCallback(async () => {
    if (!isAuthenticated) return;
    const sequence = ++workspaceRequest.current;
    const next = await apiFetch("/workflow-ops");
    if (sequence === workspaceRequest.current) setData(next);
  }, [isAuthenticated, user?.id]);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("connect") === "anthropic") {
      setTab("connections");
      setKind("anthropic");
      setTarget("claude-sonnet-4-6");
    }
  }, []);
  useEffect(() => {
    Promise.all([
      apiFetch("/workflow-store/templates"),
      apiFetch("/workflow-ops/capabilities"),
      apiFetch("/workflow-ops/templates"),
    ])
      .then(([templates, cap, starters]) => {
        setCatalog(
          templates.items.filter((x: CatalogItem) =>
            cap.workflow_slugs.includes(x.slug),
          ),
        );
        setStudioTemplates(starters.items || []);
      })
      .catch((e) => setNotice(String(e.message)));
  }, []);
  useEffect(() => {
    if (!isAuthenticated) {
      setData(emptyWorkspace);
      return;
    }
    void load().catch((e) => setNotice(e.message));
    const timer = window.setInterval(() => void load().catch(() => {}), 10000);
    return () => { clearInterval(timer); ++workspaceRequest.current; };
  }, [isAuthenticated, load]);
  async function action(job: () => Promise<unknown>) {
    setBusy(true);
    setNotice("");
    try {
      await job();
      await load();
      setNotice(c.done);
    } catch (e) {
      setNotice(`${c.error}: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }
  const request = (path: string, body: unknown, method = "POST") =>
    apiFetch(`/workflow-ops${path}`, { method, body: JSON.stringify(body) });
  function selectProject(id: string) {
    setProjectId(id);
    const p = data.projects.find((x) => x.id === id);
    setProjectName(p?.name || "");
    setContext(p?.context.text || "");
    setDocuments(p?.context.documents || []);
    setRetention(p?.retention_days || 30);
  }
  function clearBatchCsv() {
    ++csvImportRevision.current;
    setBatchRows([]);
    setCsvStatus("ready");
    setCsvError("");
    setConfirmedRun(null);
  }
  async function importBatchCsv(file: File) {
    const revision = ++csvImportRevision.current;
    setConfirmedRun(null);
    setCsvStatus("reading");
    setCsvError("");
    try {
      if (file.size > WORKFLOW_CSV_MAX_BYTES) throw new Error("CSV exceeds 64 KB");
      const rows = parseWorkflowCsvBytes(new Uint8Array(await file.arrayBuffer()));
      if (revision !== csvImportRevision.current) return;
      setBatchRows(rows);
      setCsvStatus("ready");
    } catch (e) {
      if (revision !== csvImportRevision.current) return;
      setCsvError(e instanceof Error ? e.message : String(e));
      setCsvStatus("invalid");
    }
  }
  // An account change must invalidate the local file and any pending read.
  useEffect(() => {
    ++csvImportRevision.current;
    setBatchRows([]);
    setCsvStatus("ready");
    setCsvError("");
    setConfirmedRun(null);
    return () => { ++csvImportRevision.current; };
  }, [ownerId]);
  // File reads and preview confirmation belong to one exact local editor.
  // Invalidate before paint when the user edits or switches project, version,
  // account or run inputs; a delayed file cannot restore an older draft.
  useLayoutEffect(() => {
    ++planImportRevision.current;
    setPlanImport(current => current.status === "reading" || current.status === "ready"
      ? {status: "stale"} : current);
    return () => { ++planImportRevision.current; };
  }, [ownerId, data.user_id, tab, projectId, project?.name, projectName, context, documents, retention,
    automationId, version, selectedRevision?.hash, published?.hash, isOwner, autoName,
    steps, stepInputs, stepModels, extraInputs, task, reportLanguage, assets, testCases,
    requireReview, connectionIds, providerId, previewRevision, lang, catalog,
    interval, budget, maxCost, batchRows, csvStatus, confirmedRun, confirmedSchedule, busy]);

  function discardPlanImport() {
    ++planImportRevision.current;
    setPlanImport({status: "idle"});
  }

  async function inspectPlanImport(file: File) {
    const revision = ++planImportRevision.current;
    setPlanImport({status: "reading"});
    try {
      if (file.size > WORKFLOW_PLAN_MAX_BYTES) throw new Error("Plan exceeds limit");
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (revision !== planImportRevision.current) return;
      const {definition: incoming} = parseWorkflowPlanBytes(bytes, catalog.map(t => t.slug));
      // Retain only the fields used by the local editor. Never display or
      // retain imported project, provider, delivery or model bindings.
      const definition: Definition = {
        name: incoming.name, project_id: projectId,
        steps: incoming.steps.map(({slug, inputs}) => ({slug, inputs})),
        inputs: {...incoming.inputs, project_name: project?.name || "",
          task_description: incoming.inputs.task_description ?? "",
          language: incoming.inputs.language ?? lang},
        coin_ids: incoming.coin_ids, test_cases: incoming.test_cases,
        connection_ids: [], provider_connection_id: null, require_review: true,
      };
      setPlanImport({status: "ready", revision, definition});
    } catch (e) {
      if (revision !== planImportRevision.current) return;
      setPlanImport({status: "invalid", error: e instanceof Error ? e.message : String(e)});
    }
  }

  function acceptPlanImport() {
    if (busy || planImport.status !== "ready" || planImport.revision !== planImportRevision.current) return;
    const incoming = planImport.definition;
    discardPlanImport();
    applyDefinition(incoming);
  }
  function resetRunDraft() {
    setMaxCost("");
    clearBatchCsv();
    setConfirmedSchedule(null);
  }
  function applyDefinition(d: Definition, id = "") {
    // Switching plans must never carry an earlier plan's CSV or spend cap.
    // Selecting another revision of the same saved plan keeps those inputs
    // but clears the confirmation below.
    if (!id || id !== automationId) {
      resetRunDraft();
      setVersion(1);
      setBudget("");
      setIntervalMinutes(1440);
    }
    setAutomationId(id);
    setAutoName(d.name);
    selectProject(d.project_id);
    setSteps(d.steps.map((s) => s.slug));
    setStepInputs(d.steps.map((s) => s.inputs || {}));
    setStepModels(d.steps.map(s => id ? s.model_offer_id || "" : ""));
    setExtraInputs(d.inputs || {});
    setTask(String(d.inputs?.task_description || ""));
    setReportLanguage(typeof d.inputs?.language === "string" && d.inputs.language ? d.inputs.language : lang);
    setLoadedEditorLanguage(lang);
    setAssets(d.coin_ids.join(", "));
    setRequireReview(d.require_review);
    setConnectionIds(id ? d.connection_ids : []);
    setProviderId(id ? d.provider_connection_id || "" : "");
    setTestCases(d.test_cases);
    setPreviewRevision(n => n + 1);
    setConfirmedRun(null);
    setConfirmedSchedule(null);
  }
  function selectAutomation(a: Automation) {
    applyDefinition(
      (
        a.versions.find((v) => v.version === a.published_version) ||
        a.versions[a.versions.length - 1]
      ).definition,
      a.id,
    );
    setVersion(
      a.published_version || a.versions[a.versions.length - 1].version,
    );
    setBudget(a.monthly_budget_acp === "0" ? "" : a.monthly_budget_acp);
    setIntervalMinutes(a.interval_minutes);
    setTab("builder");
  }
  const definition = (): Definition => ({
    name: autoName,
    project_id: projectId,
    steps: steps.map((slug, i) => ({
      slug, inputs: stepInputs[i] || {},
      ...(stepModels[i] ? { model_offer_id: stepModels[i] } : {}),
    })),
    inputs: {
      ...extraInputs,
      project_name: project?.name || projectName,
      task_description: task,
      language: reportLanguage,
    },
    coin_ids: assets
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    require_review: requireReview,
    connection_ids: connectionIds,
    provider_connection_id: providerId || null,
    test_cases: testCases,
  });
  const editorStatus = automationId ? editorRevisionStatus(definition(), selectedRevision?.definition, loadedEditorLanguage) : "new";
  function canReview(run: Operation) {
    if (run.owner_user_id === data.user_id) return true;
    const a = data.automations.find((a) => a.id === run.automation_id);
    const p = data.projects.find((p) => p.id === a?.project_id);
    return (
      p?.owner_user_id === data.user_id || p?.members[data.user_id] === "editor"
    );
  }
  async function uploadDocuments(files: FileList | null) {
    if (!files) return;
    const next = [...documents];
    for (const f of Array.from(files)) {
      if (f.size > 64000 || !/^.*\.(txt|md|csv)$/i.test(f.name))
        throw new Error("TXT/MD/CSV, maximum 64 KB per file");
      const content = await f.text();
      if (content.length > 16000)
        throw new Error("Document exceeds 16000 characters");
      next.push({ name: f.name, content });
    }
    if (next.length > 10) throw new Error("Maximum 10 documents");
    setDocuments(next);
  }
  async function queue(mode: "manual" | "test" | "batch") {
    const expectedVersion = mode === "test" ? automation?.versions.at(-1)?.version : published?.version;
    if (!expectedVersion || (mode !== "test" && (csvStatus !== "ready" || !spendConsent))) return;
    const ownerId = user?.id;
    if (!ownerId || !isAuthenticated || ownerId !== data.user_id ||
        (mode !== "test" && (!storageReady || pendingRunsRef.current.has(ownerId)))) return;
    const requestId = crypto.randomUUID();
    const submitted: SubmittedStudioRun | null = mode === "test" ? null : {
      requestId, ownerId, automationId, kind: mode, version: expectedVersion,
      rows: Math.max(1, batchRows.length), maxCost,
    };
    setConfirmedRun(null);
    if (submitted && !rememberRun(submitted)) throw new Error(recovery.blocked);
    try {
      const response = await request(`/automations/${automationId}/runs`, {
        idempotency_key: requestId,
        max_cost_acp: mode === "test" ? "0" : maxCost,
        kind: mode,
        expected_version: expectedVersion,
        inputs: {},
        rows: mode === "batch" ? batchRows : [],
      });
      if (submitted && !matchesStudioRun(response, submitted)) throw new Error(recovery.unresolved);
    } catch (error) {
      // A transport error can occur after enqueue committed. Never create
      // another request key until the original has been confirmed by GET.
      if (submitted) {
        if (error instanceof ApiError && isRejectedBeforeEnqueue(error.status, error.detail)) forgetRun(submitted);
        else throw new Error(recovery.unresolved);
      }
      throw error;
    }
    if (submitted && !forgetRun(submitted)) throw new Error(recovery.unresolved);
    setTab("runs");
  }
  async function recoverRun() {
    if (!pendingRun || user?.id !== pendingRun.ownerId || data.user_id !== pendingRun.ownerId ||
        pendingRunsRef.current.get(pendingRun.ownerId) !== pendingRun) return;
    const response = await apiFetch(
      `/workflow-ops/automations/${encodeURIComponent(pendingRun.automationId)}/runs/by-request/${encodeURIComponent(pendingRun.requestId)}`,
      { cache: "no-store" },
    ).catch(() => null);
    if (!matchesStudioRun(response, pendingRun)) throw new Error(recovery.unresolved);
    if (!forgetRun(pendingRun)) throw new Error(recovery.unresolved);
    setConfirmedRun(null);
    setTab("runs");
  }
  function label(text: string, control: React.ReactNode) {
    return (
      <label className="block space-y-2 text-sm">
        <span className="font-medium">{text}</span>
        {control}
      </label>
    );
  }
  const tabs = [
    "trial",
    "projects",
    "connections",
    "builder",
    "runs",
    ...(data.is_operator ? ["economics"] : []),
  ];
  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <Navigation />
      <main className="mx-auto max-w-6xl px-4 py-10 sm:py-14">
        <header className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-widest text-[var(--accent)]">
            ANCAP
          </p>
          <h1 className="mt-3 text-3xl font-semibold sm:text-5xl">{c.title}</h1>
          <p className="mt-4 leading-7 text-[var(--text-muted)]">{c.lead}</p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link href="/ai/workflows" className={button}>
              {c.steps}
            </Link>
            <Link href="/ai/models" className={button}>{aiMarket[lang].title}</Link>
            <Link href="/docs/workflow-operations" className={button}>
              {c.config}
            </Link>
            <button
              className={button}
              onClick={() =>
                action(async () =>
                  downloadWorkflowJson(
                    "ancap-private-profile.json",
                    await apiFetch("/workflow-ops/private-profile"),
                  ),
                )
              }
              disabled={!isAuthenticated || busy}
            >
              {c.privateProfile}
            </button>
          </div>
          <p className="mt-3 text-xs leading-6 text-[var(--text-muted)]">
            {c.privateNote}
          </p>
        </header>
        <nav aria-label={c.title} className="my-8 flex flex-wrap gap-2">
          {tabs.map((t) => (
            <button
              key={t}
              aria-pressed={tab === t}
              className={`${button} ${tab === t ? "bg-[var(--accent)] text-slate-950" : ""}`}
              onClick={() => {
                setTab(t);
                if (t === "economics")
                  void action(async () =>
                    setEconomics(
                      await apiFetch("/workflow-ops/admin/economics"),
                    ),
                  );
              }}
            >
              {c[t as keyof typeof c]}
            </button>
          ))}
        </nav>
        {notice && (
          <p
            role="status"
            className="mb-5 break-words rounded-xl border border-[var(--border)] p-4"
          >
            {notice}
          </p>
        )}
        {ownerId && storageState?.ownerId === ownerId && storageState.blocked && (
          <p role="status" className="mb-5 break-words rounded-xl border border-[var(--border)] p-4">{recovery.blocked}</p>
        )}
        {pendingRun && isAuthenticated && (
          <section className="mb-5 break-words rounded-xl border border-[var(--border)] p-4" aria-label={recovery.pending}>
            <p role="status">{recovery.pending}</p>
            <p className="mt-2 text-sm tabular-nums">{pendingRun.requestId}</p>
            <button type="button" className={`${button} mt-3`} disabled={busy || data.user_id !== pendingRun.ownerId}
              onClick={() => action(recoverRun)}>{recovery.check}</button>
          </section>
        )}
        {!isLoading && !isAuthenticated && (
          <div className="mb-6 rounded-xl border border-[var(--border)] p-5">
            <Link
              href="/login?next=%2Fai%2Fstudio"
              className="font-semibold text-[var(--accent)]"
            >
              {c.login} →
            </Link>
          </div>
        )}
        <section className={`${panel} mb-6`}>
          <h2 className="text-2xl font-semibold">{c.templatesTitle}</h2>
          <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">{c.templatesLead}</p>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            {studioTemplates.map((item) => (
              <article key={item.id} className="rounded-xl border border-[var(--border)] p-4">
                <h3 className="font-semibold">{item.title}</h3>
                <p className="mt-2 text-sm text-[var(--text-muted)]">{item.summary}</p>
                <p className="mt-2 text-xs text-[var(--text-muted)]">Steps: {item.steps.map((step) => step.slug).join(", ")}</p>
                <p className="mt-2 text-xs text-[var(--text-muted)]">Required text: {item.test_cases.flatMap((testCase) => testCase.required_text).join(", ")}</p>
                <p className="mt-2 text-xs text-[var(--text-muted)]">{item.note || c.templatesLead}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="button" className={button} disabled={busy}
                    onClick={() => {
                      setNotice("");
                      try {
                        const plan = starterTemplatePlan(item, catalog.map(t => t.slug), lang);
                        downloadWorkflowJson("ancap-starter-plan.json", plan);
                      } catch (e) {
                        setNotice(`${c.error}: ${e instanceof Error ? e.message : String(e)}`);
                      }
                    }}>{c.downloadStarter}</button>
                  <button type="button" className={button} disabled={busy}
                    onClick={() => {
                      setNotice("");
                      try {
                        const plan = starterTemplatePlan(item, catalog.map(t => t.slug), lang);
                        // Explicitly acknowledge replacing the current editor (not a saved revision).
                        if (!window.confirm(c.previewStarterConfirm)) return;
                        applyDefinition(plan.definition);
                        setTab("builder");
                      } catch (e) {
                        setNotice(`${c.error}: ${e instanceof Error ? e.message : String(e)}`);
                      }
                    }}>{c.previewStarter}</button>
                </div>
                <p className="mt-2 text-xs leading-6 text-[var(--text-muted)]">{c.localStarterNote}</p>
                {isAuthenticated ? (
                  <button
                    className={`${button} mt-3`}
                    disabled={busy}
                    onClick={() =>
                      action(async () => {
                        const draft = await request(`/templates/${item.id}/draft`, {});
                        await load();
                        const version = draft.versions[draft.versions.length - 1];
                        applyDefinition(version.definition, draft.id);
                        setVersion(version.version);
                        setBudget(draft.monthly_budget_acp === "0" ? "" : draft.monthly_budget_acp);
                        setIntervalMinutes(draft.interval_minutes);
                        setTab("builder");
                      })
                    }
                  >
                    {c.takeDraft}
                  </button>
                ) : (
                  <Link href="/login?next=%2Fai%2Fstudio" className={`${button} mt-3 inline-block`}>
                    {c.templateGuest}
                  </Link>
                )}
              </article>
            ))}
          </div>
        </section>
        {tab === "trial" && (
          <section className={`${panel} max-w-3xl`}>
            <h2 className="text-2xl font-semibold">{c.trial}</h2>
            <p className="my-4 text-sm leading-7 text-[var(--text-muted)]">
              {c.trialNote}
            </p>
            <div className="space-y-4">
              {label(
                c.trialName,
                <input
                  className={field}
                  value={trialName}
                  onChange={(e) => setTrialName(e.target.value)}
                  maxLength={120}
                />,
              )}
              {label(
                c.trialDescription,
                <textarea
                  className={field}
                  value={trialDescription}
                  onChange={(e) => setTrialDescription(e.target.value)}
                  maxLength={2000}
                  rows={5}
                />,
              )}
              <button
                className={button}
                disabled={
                  !isAuthenticated ||
                  busy ||
                  trialName.length < 2 ||
                  trialDescription.length < 10
                }
                onClick={() =>
                  action(async () => {
                    await request("/trial", {
                      project_name: trialName,
                      description: trialDescription,
                      language: lang,
                    });
                    setTab("runs");
                  })
                }
              >
                {c.runTrial}
              </button>
            </div>
          </section>
        )}
        {tab === "projects" && (
          <div className="grid gap-6 lg:grid-cols-[1fr_2fr]">
            <section className={panel}>
              <h2 className="mb-4 text-xl font-semibold">{c.projects}</h2>
              <button className={button} onClick={() => selectProject("")}>
                {c.create}
              </button>
              <ul className="mt-4 space-y-3">
                {data.projects.map((p) => (
                  <li key={p.id}>
                    <button
                      className="text-left text-[var(--accent)]"
                      onClick={() => selectProject(p.id)}
                    >
                      {p.name}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
            <section className={panel}>
              <div className="space-y-4">
                {label(
                  c.name,
                  <input
                    className={field}
                    value={projectName}
                    onChange={(e) => setProjectName(e.target.value)}
                    maxLength={120}
                    disabled={!canEditProject}
                  />,
                )}
                {label(
                  c.context,
                  <textarea
                    className={field}
                    value={context}
                    onChange={(e) => setContext(e.target.value)}
                    rows={6}
                    maxLength={16000}
                    disabled={!canEditProject}
                  />,
                )}
                {label(
                  c.docs,
                  <input
                    className={field}
                    type="file"
                    accept=".txt,.md,.csv"
                    multiple
                    disabled={!canEditProject}
                    onChange={(e) =>
                      void action(() => uploadDocuments(e.target.files))
                    }
                  />,
                )}
                <ul className="space-y-2">
                  {documents.map((d, i) => (
                    <li
                      key={`${d.name}-${i}`}
                      className="flex items-center justify-between gap-3 text-sm"
                    >
                      <span className="break-all">{d.name}</span>
                      <button
                        className={button}
                        disabled={!canEditProject}
                        onClick={() =>
                          setDocuments((ds) => ds.filter((_, j) => j !== i))
                        }
                      >
                        {c.remove}
                      </button>
                    </li>
                  ))}
                </ul>
                {label(
                  c.retention,
                  <input
                    className={field}
                    type="number"
                    value={retention}
                    min={1}
                    max={365}
                    disabled={!canEditProject}
                    onChange={(e) => setRetention(Number(e.target.value))}
                  />,
                )}
                <div className="flex flex-wrap gap-3">
                  <button
                    className={button}
                    disabled={
                      busy ||
                      !isAuthenticated ||
                      !projectName ||
                      !canEditProject
                    }
                    onClick={() =>
                      action(async () => {
                        const p = await request(
                          projectId ? `/projects/${projectId}` : "/projects",
                          {
                            name: projectName,
                            context,
                            documents,
                            retention_days: retention,
                          },
                          projectId ? "PUT" : "POST",
                        );
                        setProjectId(p.id);
                      })
                    }
                  >
                    {c.save}
                  </button>
                  {project?.owner_user_id === data.user_id && (
                    <button
                      className={button}
                      disabled={busy}
                      onClick={() =>
                        action(async () => {
                          await apiFetch(
                            `/workflow-ops/projects/${projectId}`,
                            { method: "DELETE" },
                          );
                          selectProject("");
                        })
                      }
                    >
                      {c.delete}
                    </button>
                  )}
                </div>
                {project?.owner_user_id === data.user_id && (
                  <fieldset className="space-y-3 border-t border-[var(--border)] pt-5">
                    <legend className="pt-5 font-semibold">{c.share}</legend>
                    {label(
                      c.invite,
                      <input
                        className={field}
                        type="email"
                        value={inviteEmail}
                        onChange={(e) => setInviteEmail(e.target.value)}
                      />,
                    )}
                    {label(
                      c.role,
                      <select
                        className={field}
                        value={inviteRole}
                        onChange={(e) => setInviteRole(e.target.value)}
                      >
                        <option value="viewer">{c.viewer}</option>
                        <option value="editor">{c.editor}</option>
                        <option value="remove">{c.remove}</option>
                      </select>,
                    )}
                    <button
                      className={button}
                      disabled={busy || !inviteEmail}
                      onClick={() =>
                        action(() =>
                          request(`/projects/${projectId}/members`, {
                            email: inviteEmail,
                            role: inviteRole,
                          }),
                        )
                      }
                    >
                      {c.share}
                    </button>
                  </fieldset>
                )}
              </div>
            </section>
          </div>
        )}
        {tab === "projects" && projectId && <ResearchPanel key={projectId} projectId={projectId} canEdit={canEditProject} onPacket={load} reviewableRuns={data.runs.filter(run=>run.state==="awaiting_review" && run.review_hash && data.automations.some(automation=>automation.id===run.automation_id && automation.project_id===projectId)).map(run=>({id:run.id,review_hash:run.review_hash!}))} />}
        {tab === "connections" && (
          <div className="grid gap-6 lg:grid-cols-2">
            <section className={panel}>
              <h2 className="mb-5 text-xl font-semibold">{c.connections}</h2>
              <div className="space-y-4">
                {label(
                  c.name,
                  <input
                    className={field}
                    value={connectionName}
                    maxLength={120}
                    onChange={(e) => setConnectionName(e.target.value)}
                  />,
                )}
                {label(
                  c.integrations,
                  <select
                    className={field}
                    value={kind}
                    onChange={(e) => {
                      setKind(e.target.value);
                      setTarget(
                        e.target.value === "anthropic"
                          ? "claude-sonnet-4-6"
                          : "",
                      );
                      setCredential("");
                      setDeliveryConsent(false);
                    }}
                  >
                    {[
                      "webhook",
                      "telegram",
                      "google_sheets",
                      "hubspot",
                      "anthropic",
                    ].map((k) => (
                      <option key={k} value={k}>
                        {
                          (
                            {
                              webhook: "HTTPS webhook",
                              telegram: "Telegram",
                              google_sheets: "Google Sheets",
                              hubspot: "HubSpot notes",
                              anthropic: "Anthropic BYOK",
                            } as Record<string, string>
                          )[k]
                        }
                      </option>
                    ))}
                  </select>,
                )}
                {kind !== "hubspot" &&
                  label(
                    (
                      {
                        webhook: "HTTPS URL",
                        telegram: "Telegram chat ID",
                        google_sheets: "Spreadsheet ID",
                        anthropic: "Model",
                      } as Record<string, string>
                    )[kind],
                    <input
                      className={field}
                      value={target}
                      onChange={(e) => setTarget(e.target.value)}
                    />,
                  )}
                {kind === "google_sheets" &&
                  label(
                    c.config,
                    <input
                      className={field}
                      value={targetRange}
                      onChange={(e) => setTargetRange(e.target.value)}
                    />,
                  )}
                {label(
                  c.creds,
                  <input
                    className={field}
                    type="password"
                    autoComplete="off"
                    value={credential}
                    onChange={(e) => setCredential(e.target.value)}
                  />,
                )}
                {kind !== "anthropic" && (
                  <label className="flex items-start gap-3 text-sm">
                    <input
                      type="checkbox"
                      checked={deliveryConsent}
                      onChange={(e) => setDeliveryConsent(e.target.checked)}
                    />
                    {c.consent}
                  </label>
                )}
                <p className="text-xs leading-6 text-[var(--text-muted)]">
                  {c.byokNote}
                </p>
                <button
                  className={button}
                  disabled={
                    busy ||
                    !isAuthenticated ||
                    !connectionName ||
                    !credential ||
                    (kind !== "anthropic" && !deliveryConsent)
                  }
                  onClick={() =>
                    action(async () => {
                      const config =
                        kind === "webhook"
                          ? { url: target }
                          : kind === "telegram"
                            ? { chat_id: target }
                            : kind === "google_sheets"
                              ? { spreadsheet_id: target, range: targetRange }
                              : kind === "anthropic"
                                ? { model: target }
                                : {};
                      await request("/connections", {
                        name: connectionName,
                        kind,
                        config,
                        secret: credential,
                        allow_delivery: deliveryConsent,
                      });
                      setCredential("");
                    })
                  }
                >
                  {c.save}
                </button>
              </div>
            </section>
            <section className={panel}>
              <ul className="space-y-5">
                {data.connections.map((connection) => (
                  <li
                    key={connection.id}
                    className="border-b border-[var(--border)] pb-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span>
                        {connection.name} · {connection.kind}
                      </span>
                      <button
                        className={button}
                        disabled={busy}
                        onClick={() =>
                          action(() =>
                            apiFetch(
                              `/workflow-ops/connections/${connection.id}`,
                              { method: "DELETE" },
                            ),
                          )
                        }
                      >
                        {c.delete}
                      </button>
                    </div>
                    <p className="mt-3 text-xs text-[var(--text-muted)]">
                      {c.connectionNote}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
        {tab === "builder" && (
          <div className="space-y-6">
            <section className={panel}>
              <div className="flex flex-wrap items-center gap-3">
                <button
                  className={button}
                  disabled={busy}
                  onClick={() => {
                    setAutomationId("");
                    setAutoName("");
                    setSteps(["token-listing-pack"]);
                    setStepInputs([{}]);
                    setStepModels([""]);
                    setExtraInputs({});
                    setTask("");
                    setAssets("");
                    setReportLanguage(lang);
                    setRequireReview(true);
                    setVersion(1);
                    setBudget("");
                    setIntervalMinutes(1440);
                    setTestCases([]);
                    setPreviewRevision(n => n + 1);
                    setConnectionIds([]);
                    setProviderId("");
                    resetRunDraft();
                  }}
                >
                  {c.builder} +
                </button>
                {data.automations.map((a) => (
                  <button
                    key={a.id}
                    className={button}
                    aria-pressed={a.id === automationId}
                    disabled={busy}
                    onClick={() => selectAutomation(a)}
                  >
                    {a.name}
                  </button>
                ))}
              </div>
            </section>
            <section className={panel}>
              <div className="grid gap-4 sm:grid-cols-2">
                {label(
                  c.autoName,
                  <input
                    className={field}
                    value={autoName}
                    maxLength={120}
                    onChange={(e) => setAutoName(e.target.value)}
                    disabled={!isOwner}
                  />,
                )}
                {label(
                  c.project,
                  <select
                    aria-label={c.project}
                    className={field}
                    value={projectId}
                    onChange={(e) => selectProject(e.target.value)}
                    disabled={!!automationId}
                  >
                    <option value="">{c.selectProject}</option>
                    {data.projects.map((p) => (
                      <option value={p.id} key={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>,
                )}
              </div>
              <h3 className="mb-3 mt-6 font-semibold">{c.steps}</h3>
              <ol className="space-y-3">
                {steps.map((slug, i) => (
                  <li
                    key={i}
                    className="flex flex-wrap items-center gap-3 rounded-xl border border-[var(--border)] p-3"
                  >
                    <span className="text-sm">{i + 1} →</span>
                    <select
                      aria-label={`${c.steps} ${i + 1}`}
                      className={`${field} flex-1`}
                      value={slug}
                      disabled={!isOwner}
                      onChange={(e) => {
                        const next = e.target.value;
                        if (next === slug) return;
                        setSteps((s) => s.map((v, j) => j === i ? next : v));
                        // Imported inputs belong to the old template, not this position.
                        setStepInputs((values) => values.map((v, j) => j === i ? {} : v));
                      }}
                    >
                      {catalog.map((t) => (
                        <option key={t.slug} value={t.slug}>
                          {t.title} · {t.price.amount} {t.price.currency}
                        </option>
                      ))}
                    </select>
                    <button
                      className={button}
                      aria-label={`↑ ${i + 1}`}
                      disabled={!isOwner || i === 0}
                      onClick={() => {
                        setStepInputs((values) => {
                          const n = [...values];
                          [n[i - 1], n[i]] = [n[i], n[i - 1]];
                          return n;
                        });
                        setStepModels((values) => {
                          const n = [...values];
                          [n[i - 1], n[i]] = [n[i], n[i - 1]];
                          return n;
                        });
                        setSteps((s) => {
                          const n = [...s];
                          [n[i - 1], n[i]] = [n[i], n[i - 1]];
                          return n;
                        });
                      }}
                    >
                      ↑
                    </button>
                    <button
                      className={button}
                      disabled={!isOwner || steps.length === 1}
                      onClick={() => {
                        setStepInputs((s) => s.filter((_, j) => j !== i));
                        setStepModels((s) => s.filter((_, j) => j !== i));
                        setSteps((s) => s.filter((_, j) => j !== i));
                      }}
                    >
                      {c.remove}
                    </button>
                    <StepModel choices={offers} connections={data.connections} index={i}
                      disabled={!isOwner} value={stepModels[i] || ""}
                      update={(id) => setStepModels(values => values.map((v, j) => j === i ? id : v))} />
                    {isOwner && Object.keys(stepInputs[i] || {}).length > 0 && (
                      <details className="w-full text-sm">
                        <summary className="cursor-pointer">{c.stepOverrides} {i + 1}</summary>
                        <p className="my-2 text-xs text-[var(--text-muted)]">{c.stepOverridesNote}</p>
                        <pre className="whitespace-pre-wrap break-all rounded border border-[var(--border)] p-2 text-xs">{JSON.stringify(stepInputs[i], null, 2)}</pre>
                        <button className={button} disabled={busy} onClick={() =>
                          setStepInputs(values => values.map((v, j) => j === i ? {} : v))
                        }>{c.clearStepOverrides} {i + 1}</button>
                      </details>
                    )}
                  </li>
                ))}
              </ol>
              <button
                className={`${button} mt-3`}
                disabled={!isOwner || steps.length >= 5}
                onClick={() => {
                  setSteps((s) => [...s, "token-listing-pack"]);
                  setStepInputs((s) => [...s, {}]);
                  setStepModels((s) => [...s, ""]);
                }}
              >
                {c.addStep}
              </button>
              <DraftCost choices={offers} ids={stepModels} rows={Math.max(1, batchRows.length)} />
              {paidReady && user && <Workflow ownerId={user.id} key={JSON.stringify([user?.id,automationId,paidSteps])} offers={paidOffers}
                preset={paidSteps} done={() => setPaidRevision(n => n + 1)} />}
              {(paidReady || paidRevision > 0) && user && <PaidOrders key={user.id} revision={paidRevision} />}
              <div className="mt-5 space-y-4">
                {label(
                  c.inputs,
                  <textarea
                    className={field}
                    rows={4}
                    value={task}
                    onChange={(e) => setTask(e.target.value)}
                    maxLength={12000}
                    disabled={!isOwner}
                  />,
                )}
                {label(
                  c.reportLanguage,
                  <select className={field} value={reportLanguage} disabled={!isOwner}
                    onChange={(e) => setReportLanguage(e.target.value)}>
                    <option value="en">English</option>
                    <option value="ru">Русский</option>
                    <option value="uk">Українська</option>
                    <option value="de">Deutsch</option>
                    <option value="zh-Hant">繁體中文</option>
                    {!["en", "ru", "uk", "de", "zh-Hant"].includes(reportLanguage) &&
                      <option value={reportLanguage}>{reportLanguage}</option>}
                  </select>,
                )}
                {label(
                  c.assets,
                  <input
                    className={field}
                    placeholder="bitcoin, ethereum"
                    value={assets}
                    onChange={(e) => setAssets(e.target.value)}
                    disabled={!isOwner}
                  />,
                )}
                <QualityCaseEditor lang={lang} cases={testCases} onChange={setTestCases} disabled={!isOwner} />
                <QualityPreview key={JSON.stringify([ownerId, projectId, previewRevision])} lang={lang} cases={testCases} />
                <p className="text-xs leading-6 text-[var(--text-muted)]">
                  {c.qualityNote}
                </p>
                <label className="flex items-center gap-3 text-sm">
                  <input
                    type="checkbox"
                    checked={requireReview}
                    onChange={(e) => setRequireReview(e.target.checked)}
                    disabled={!isOwner}
                  />
                  {c.review}
                </label>
                <fieldset>
                  <legend className="mb-2 text-sm font-medium">
                    {c.delivery}
                  </legend>
                  <div className="flex flex-wrap gap-4">
                    {data.connections
                      .filter(
                        (conn) =>
                          !["anthropic", "openai", "perplexity"].includes(conn.kind) &&
                          conn.allow_delivery,
                      )
                      .map((conn) => (
                        <label
                          key={conn.id}
                          className="flex items-center gap-2 text-sm"
                        >
                          <input
                            type="checkbox"
                            checked={connectionIds.includes(conn.id)}
                            disabled={!isOwner}
                            onChange={(e) =>
                              setConnectionIds((ids) =>
                                e.target.checked
                                  ? [...ids, conn.id]
                                  : ids.filter((id) => id !== conn.id),
                              )
                            }
                          />
                          {conn.name}
                        </label>
                      ))}
                  </div>
                </fieldset>
                {label(
                  c.provider,
                  <select
                    className={field}
                    value={providerId}
                    disabled={!isOwner}
                    onChange={(e) => setProviderId(e.target.value)}
                  >
                    <option value="">ANCAP</option>
                    {data.connections
                      .filter((conn) => conn.kind === "anthropic")
                      .map((conn) => (
                        <option key={conn.id} value={conn.id}>
                          {conn.name}
                        </option>
                      ))}
                  </select>,
                )}
                {providerId && (
                  <p className="text-xs leading-6">{c.byokNote}</p>
                )}
                <div id="studio-editor-status" role="status" className={`mt-4 rounded-xl border p-3 text-sm ${editorStatus === "same" ? "border-[var(--border)]" : "border-amber-500/60"}`}>
                  <p className="font-semibold">{editorStatus === "new" ? c.editorNew : editorStatus === "same" ? `${c.editorSaved} ${version}` : editorStatus === "changed" ? c.editorChanged : c.editorUnknown}</p>
                  <p className="mt-1 text-xs leading-6 text-[var(--text-muted)]">{editorStatus === "new" ? c.editorNewNote : c.editorSavedNote}</p>
                </div>
                <div className="flex flex-wrap gap-3">
                  <button
                    className={button}
                    disabled={
                      busy ||
                      !isAuthenticated ||
                      !isOwner ||
                      !autoName ||
                      !validDraftQualityCases(testCases) ||
                      !projectId
                    }
                    onClick={() =>
                      action(async () => {
                        const a = await request(
                          automationId
                            ? `/automations/${automationId}/versions`
                            : "/automations",
                          definition(),
                        );
                        setAutomationId(a.id);
                        setVersion(a.versions[a.versions.length - 1].version);
                      })
                    }
                  >
                    {c.save}
                  </button>
                  <button
                    className={button}
                    type="button"
                    disabled={busy || !isAuthenticated || !isOwner || data.user_id !== ownerId || !autoName.trim() || !validDraftQualityCases(testCases)}
                    onClick={() => {
                      setNotice("");
                      try {
                        downloadWorkflowJson("ancap-workflow-draft.json", portableDraftPlan(definition()));
                      } catch (e) {
                        setNotice(`${c.error}: ${e instanceof Error ? e.message : String(e)}`);
                      }
                    }}
                  >{c.exportDraft}</button>
                  {automation && (
                    <>
                      <select
                        aria-label={c.version}
                        className={`${field} w-28`}
                        value={version}
                        disabled={busy}
                        onChange={(e) => {
                          const selectedVersion = Number(e.target.value);
                          const revision = automation.versions.find(
                            (v) => v.version === selectedVersion,
                          );
                          if (revision)
                            applyDefinition(revision.definition, automationId);
                          setVersion(selectedVersion);
                        }}
                      >
                        {automation.versions.map((v) => (
                          <option value={v.version} key={v.version}>
                            {c.version} {v.version}
                          </option>
                        ))}
                      </select>
                      <button
                        className={button}
                        disabled={busy || !isOwner}
                        onClick={() =>
                          action(() =>
                            request(`/automations/${automationId}/publish`, {
                              version,
                            }),
                          )
                        }
                      >
                        {c.publish} / {c.rollback}
                      </button>
                      <button
                        className={button}
                        disabled={busy || !isOwner}
                        onClick={() =>
                          action(async () =>
                            downloadWorkflowJson(
                              `ancap-workflow-plan-v${version}.json`,
                              await apiFetch(
                                `/workflow-ops/automations/${automationId}/export?version=${version}`,
                              ),
                            ),
                          )
                        }
                      >
                        {c.export}
                      </button>
                    </>
                  )}
                </div>
                <p className="text-xs leading-6 text-[var(--text-muted)]">{c.exportDraftNote}</p>
                {published && selectedRevision && <VersionComparison published={published} selected={selectedRevision} />}
                {label(
                  c.loadPlan,
                  <input
                    className={field}
                    type="file"
                    accept=".json"
                    disabled={busy}
                    onChange={(e) => {
                      const f = e.currentTarget.files?.[0];
                      e.currentTarget.value = "";
                      if (!f) return;
                      void inspectPlanImport(f);
                    }}
                  />,
                )}
                {planImport.status !== "idle" && (
                  <section id="studio-plan-import" className="min-w-0 space-y-3 rounded-xl border border-[var(--border)] p-3">
                    <p role="status" className="text-sm break-words">
                      {planImport.status === "reading" ? c.planImportReading :
                        planImport.status === "stale" ? c.planImportStale :
                          planImport.status === "invalid" ? `${c.error}: ${planImport.error}` : c.planImportReview}
                    </p>
                    {planImport.status === "ready" && (
                      <>
                        <p className="font-semibold break-all">{planImport.definition.name}</p>
                        <p className="text-xs text-[var(--text-muted)]">{c.planImportNotice}</p>
                        <p className="text-sm break-all">{c.project}: {project?.name || c.selectProject}</p>
                        <ol className="list-decimal space-y-1 pl-5 text-sm">
                          {planImport.definition.steps.map((step, index) => (
                            <li key={index} className="break-all">{catalog.find(t => t.slug === step.slug)?.title || step.slug}</li>
                          ))}
                        </ol>
                        <details>
                          <summary className="cursor-pointer text-sm">{c.planImportDetails}</summary>
                          <pre className="max-h-80 overflow-y-auto whitespace-pre-wrap break-all rounded border border-[var(--border)] p-2 text-xs">
                            {JSON.stringify({name: planImport.definition.name, steps: planImport.definition.steps,
                              inputs: planImport.definition.inputs, coin_ids: planImport.definition.coin_ids,
                              test_cases: planImport.definition.test_cases, require_review: true})}
                          </pre>
                        </details>
                        <button className={button} disabled={busy} onClick={acceptPlanImport}>{c.planImportApply}</button>
                      </>
                    )}
                    <button className={button} onClick={discardPlanImport}>{c.planImportDiscard}</button>
                  </section>
                )}
              </div>
            </section>
            {automation && isOwner && (
              <section className={panel}>
                <h2 className="mb-4 text-xl font-semibold">{c.schedule}</h2>
                <p className="mb-5 text-sm leading-7 text-[var(--text-muted)]">
                  {c.scheduleNote}
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  {label(
                    c.interval,
                    <input
                      className={field}
                      type="number"
                      value={automation.enabled ? automation.interval_minutes : interval}
                      disabled={busy || automation.enabled}
                      min={60}
                      max={43200}
                      onChange={(e) =>
                        setIntervalMinutes(Number(e.target.value))
                      }
                    />,
                  )}
                  {label(
                    c.budget,
                    <input
                      className={field}
                      type="number"
                      min="0.01"
                      max="210000000"
                      value={automation.enabled ? automation.monthly_budget_acp : budget}
                      disabled={busy || automation.enabled}
                      onChange={(e) => setBudget(e.target.value)}
                    />,
                  )}
                </div>
                <p className="my-4 text-sm">
                  {c.scheduleRecordedSpend} ({automation.budget_month || "—"}): {automation.spent_acp} ACP ·{" "}
                  {c.scheduleSavedCap}: {automation.monthly_budget_acp} ACP ·{" "}
                  {automation.enabled ? c.scheduleActive : c.paused}
                </p>
                <p className="my-3 text-sm">{c.scheduleVersion} {published?.version ?? "—"}</p>
                {!automation.enabled && (
                  <label className="my-4 flex items-start gap-3 text-sm">
                    <input type="checkbox" checked={scheduleConsent}
                      disabled={busy || !scheduleConsentKey}
                      onChange={(e) => setConfirmedSchedule(e.target.checked ? scheduleConsentKey : null)} />
                    {c.confirmSchedule}
                  </label>
                )}
                <button
                  className={button}
                  disabled={busy || (!automation.enabled && !scheduleConsent)}
                  onClick={() => action(async () => {
                    if (!automation.enabled && (!scheduleConsent || !published)) return;
                    setConfirmedSchedule(null);
                    if (automation.enabled) {
                      const paused = await request(`/automations/${automationId}/pause`, {});
                      setBudget(paused.monthly_budget_acp === "0" ? "" : paused.monthly_budget_acp);
                      setIntervalMinutes(paused.interval_minutes);
                    } else {
                      await request(`/automations/${automationId}/schedule`, {
                        enabled:true, interval_minutes:interval, monthly_budget_acp:budget, expected_version:published?.version,
                      }, "PUT");
                    }
                  })}
                >
                  {automation.enabled ? c.pause : c.enabled}
                </button>
              </section>
            )}
            {automation && isOwner && (
              <section className={panel}>
                <h2 className="mb-5 text-xl font-semibold">{c.run}</h2>
                <p className="mb-4 text-sm">
                  {c.publishedRun} {published?.version ?? "—"} · {c.estimated}: {estimate ?? "—"} ACP · {batchRows.length || 1}{" "}
                  {c.rows}
                </p>
                <div className="space-y-4">
                  {label(
                    c.maxCost,
                    <input
                      className={field}
                      type="number"
                      value={maxCost}
                      min="0.01"
                      max="210000000"
                      onChange={(e) => {
                        setMaxCost(e.target.value);
                        setConfirmedRun(null);
                      }}
                    />,
                  )}
                  {label(
                    c.batch,
                    <input
                      className={field}
                      type="file"
                      accept=".csv"
                      key={automationId}
                      disabled={busy}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        e.target.value = "";
                        if (f) void importBatchCsv(f);
                      }}
                    />,
                  )}
                  <BatchCsvPreview lang={lang} rows={batchRows} status={csvStatus} error={csvError}
                    onClear={clearBatchCsv} removeLabel={c.remove} />
                  <label className="flex items-start gap-3 text-sm leading-6">
                    <input
                      type="checkbox"
                      checked={spendConsent}
                      disabled={csvStatus !== "ready" || !published || !storageReady || !!pendingRun}
                      onChange={(e) => setConfirmedRun(e.target.checked ? runConsentKey : null)}
                    />
                    {c.confirmSpend}
                  </label>
                  <div className="flex flex-wrap gap-3">
                    <button
                      className={button}
                      disabled={
                        busy ||
                        !storageReady ||
                        !!pendingRun ||
                        !spendConsent ||
                        !maxCost ||
                        !published
                      }
                      onClick={() =>
                        action(() =>
                          queue(batchRows.length ? "batch" : "manual"),
                        )
                      }
                    >
                      {batchRows.length ? c.batch : c.run}
                    </button>
                    <button
                      className={button}
                      disabled={busy || !automationId}
                      onClick={() => action(() => queue("test"))}
                    >
                      {c.test} · {c.version}{" "}
                      {automation?.versions.at(-1)?.version ?? "—"}
                    </button>
                    <p className="text-xs leading-6 text-[var(--text-muted)]">{c.qualityNote}</p>
                    <a
                      className={button}
                      href="/workflow-integrations/ancap-workflow-example.py"
                      download
                    >
                      {c.downloadSdk}
                    </a>
                    <a
                      className={button}
                      href="/workflow-integrations/ancap-workflow-n8n.json"
                      download
                    >
                      {c.downloadN8n}
                    </a>
                  </div>
                </div>
              </section>
            )}
          </div>
        )}
        {tab === "runs" && (
          <section className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-2xl font-semibold">{c.runs}</h2>
              <button
                className={button}
                disabled={busy || !isAuthenticated}
                onClick={() => action(load)}
              >
                {c.refresh}
              </button>
            </div>
            {data.runs.map((run) => (
              <article key={run.id} className={panel}>
                <header className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold">
                      {c.progress}:{" "}
                      {c[run.state as keyof typeof c] || run.state}
                    </p>
                    <p className="mt-2 break-all text-xs text-[var(--text-muted)]">
                      {run.id} · {run.kind} · {run.cost_acp} ACP
                    </p>
                  </div>
                  <button
                    className={button}
                    onClick={() =>
                      downloadWorkflowJson(
                        `ancap-operation-${run.id}.json`,
                        run,
                      )
                    }
                  >
                    {c.export}
                  </button>
                </header>
                {run.progress.error && (
                  <p role="alert" className="mt-4 text-sm">
                    {run.progress.error}
                  </p>
                )}
                {run.progress.output != null && (
                  <p className="mt-5 whitespace-pre-wrap break-words text-sm">
                    {resultSummary(run.progress.output)}
                  </p>
                )}
                {run.progress.research_packets?.map(packet=><details className="mt-4" key={`${packet.version}:${packet.hash}`} open>
                  <summary>{researchPacketCopy[lang].title} · {packet.version}</summary>
                  <p className="my-2 text-sm">{researchPacketCopy[lang].info}</p>
                  <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(packet.packet,null,2)}</pre>
                </details>)}
                {run.progress.research_approval && <p className="mt-3 break-all text-xs">{researchPacketCopy[lang].title}: {run.progress.research_approval.packet_hash}</p>}
                {run.progress.research_approval && run.progress.reviewed_output != null && <button className={`${button} mt-3`} onClick={()=>downloadWorkflowJson(`research-client-packet-${run.progress.research_approval!.packet_hash.slice(0,12)}.json`,run.progress.reviewed_output)}>{researchClientExportCopy[lang]}</button>}
                {run.progress.quality != null && (
                  <QualityChecks quality={run.progress.quality} note={c.qualityNote} title={c.quality} />
                )}
                {run.progress.items?.map((item, i) => (
                  <section
                    key={item.run_id}
                    className="mt-5 border-t border-[var(--border)] pt-4"
                  >
                    <h3 className="font-semibold">
                      {c.output} {i + 1}
                    </h3>
                    <p className="mt-3 whitespace-pre-wrap break-words text-sm">
                      {resultSummary(item.output)}
                    </p>
                    <QualityChecks quality={item.quality} note={c.qualityNote} title={`${c.quality} / ${c.output}`} />
                  </section>
                ))}
                {run.state === "queued" &&
                  run.owner_user_id === data.user_id && (
                    <button
                      className={`${button} mt-4`}
                      disabled={busy}
                      onClick={() =>
                        action(() => request(`/runs/${run.id}/cancel`, {}))
                      }
                    >
                      {c.cancel}
                    </button>
                  )}
                {run.state === "awaiting_review" && canReview(run) && (
                  <div className="mt-5 space-y-4">
                    {label(
                      c.note,
                      <textarea
                        className={field}
                        value={reviewNotes[run.id] || ""}
                        onChange={(e) =>
                          setReviewNotes((notes) => ({
                            ...notes,
                            [run.id]: e.target.value,
                          }))
                        }
                        rows={2}
                      />,
                    )}
                    {label(
                      c.edited,
                      <textarea
                        className={field}
                        value={editedResults[run.id] || ""}
                        onChange={(e) =>
                          setEditedResults((results) => ({
                            ...results,
                            [run.id]: e.target.value,
                          }))
                        }
                        rows={3}
                      />,
                    )}
                    <div className="flex flex-wrap gap-3">
                      {["approve", "reject"].map((decision) => (
                        <button
                          className={button}
                          key={decision}
                          disabled={busy}
                          onClick={() =>
                            action(async () => {
                              await request(`/runs/${run.id}/review`, {
                                decision,
                                expected_review_hash: run.review_hash,
                                note: reviewNotes[run.id] || "",
                                edited_output: editedResults[run.id]
                                  ? JSON.parse(editedResults[run.id])
                                  : null,
                              });
                              setEditedResults((results) => ({
                                ...results,
                                [run.id]: "",
                              }));
                              setReviewNotes((notes) => ({
                                ...notes,
                                [run.id]: "",
                              }));
                            })
                          }
                        >
                          {decision === "approve" ? c.approve : c.reject}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {run.progress.deliveries?.map((d) => (
                  <div key={d.connection_id} className="mt-4 text-sm">
                    <p>
                      {c.delivery}:{" "}
                      {d.state === "delivered"
                        ? c.delivered
                        : c.deliveryUnknown}
                    </p>
                    {d.state === "unknown_or_failed" &&
                      run.state === "completed" &&
                      run.owner_user_id === data.user_id && (
                        <button
                          className={`${button} mt-2`}
                          disabled={busy}
                          onClick={() =>
                            action(() =>
                              request(`/runs/${run.id}/retry-delivery`, {
                                connection_id: d.connection_id,
                                confirm_retry: true,
                              }),
                            )
                          }
                        >
                          {c.retryDelivery}
                        </button>
                      )}
                  </div>
                ))}
              </article>
            ))}
          </section>
        )}
        {tab === "economics" && data.is_operator && (
          <section className={panel}>
            <h2 className="text-2xl font-semibold">{c.economics}</h2>
            <p className="my-5 text-sm leading-7 text-[var(--text-muted)]">
              {c.economicsNote}
            </p>
            {economics && (
              <dl className="grid gap-5 sm:grid-cols-3">
                {[
                  [c.paidRuns, economics.paid_operations],
                  [c.paidUsers, economics.paid_users],
                  [c.repeatUsers, economics.repeat_users],
                  [c.capturedCredits, economics.captured_platform_credits_acp],
                  [c.trial, economics.trial_operations],
                  [c.test, economics.test_operations],
                ].map(([name, value], i) => (
                  <div key={i} className="border-t border-[var(--border)] pt-4">
                    <dt className="text-sm text-[var(--text-muted)]">
                      {String(name)}
                    </dt>
                    <dd className="mt-2 break-all text-xl font-semibold">
                      {String(value)}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
