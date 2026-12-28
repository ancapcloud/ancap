// The request key is generated once per paid submission. An absent/malformed
// GET reply is not evidence that the earlier POST failed.
export type SubmittedStudioRun = {
  requestId: string;
  ownerId: string;
  automationId: string;
  kind: "manual" | "batch";
  version: number;
  rows: number;
  maxCost: string;
};

// Compare decimal text without rounding two distinct ACP caps to the same
// JavaScript number. Preserve scientific notation accepted by number inputs.
function canonicalAmount(value: string): string | null {
  if (value.length > 100) return null;
  const match = /^(?:([0-9]+)(?:\.([0-9]*))?|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?$/.exec(value);
  if (!match) return null;
  const fraction = match[2] ?? match[3] ?? "";
  let exponent = Number(match[4] ?? "0") - fraction.length;
  if (!Number.isSafeInteger(exponent) || Math.abs(exponent) > 100) return null;
  let digits = ((match[1] ?? "") + fraction).replace(/^0+/, "");
  if (!digits) return "0";
  const trimmed = digits.replace(/0+$/, "");
  exponent += digits.length - trimmed.length;
  return trimmed + "e" + exponent;
}

const recoveryKeyPrefix = "ancap-studio-submitted-run-v1:";
type RunStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;
type StorageSource = () => RunStorage;
const browserStorage: StorageSource = () => window.sessionStorage;
type RestoredRun = {status: "empty" | "blocked"} | {status: "pending"; run: SubmittedStudioRun};

function validRun(value: unknown, ownerId: string): value is SubmittedStudioRun {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  const uuid = (id: unknown) => typeof id === "string" &&
    /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id);
  return Object.keys(r).length === 7 && r.ownerId === ownerId &&
    uuid(ownerId) && uuid(r.requestId) && uuid(r.automationId) &&
    (r.kind === "manual" || r.kind === "batch") &&
    typeof r.version === "number" && Number.isSafeInteger(r.version) && r.version > 0 &&
    typeof r.rows === "number" && Number.isSafeInteger(r.rows) && r.rows > 0 &&
    (r.kind !== "manual" || r.rows === 1) &&
    typeof r.maxCost === "string" && canonicalAmount(r.maxCost) !== null;
}

function readStoredRun(storage: RunStorage, ownerId: string): RestoredRun {
  const raw = storage.getItem(recoveryKeyPrefix + ownerId);
  if (raw === null) return {status: "empty"};
  if (raw.length > 1024) return {status: "blocked"};
  const value: unknown = JSON.parse(raw);
  return validRun(value, ownerId) ? {status: "pending", run: value} : {status: "blocked"};
}

// Only submission metadata lives in this tab's session storage. Never store
// CSV rows, prompts, project data, authentication, or an answer here.
export function restoreStudioRun(ownerId: string, source: StorageSource = browserStorage): RestoredRun {
  try { return readStoredRun(source(), ownerId); }
  catch { return {status: "blocked"}; }
}

export function persistStudioRun(run: SubmittedStudioRun, source: StorageSource = browserStorage): boolean {
  try {
    const storage = source();
    if (!validRun(run, run.ownerId) || readStoredRun(storage, run.ownerId).status !== "empty") return false;
    const { requestId, ownerId, automationId, kind, version, rows, maxCost } = run;
    storage.setItem(recoveryKeyPrefix + ownerId, JSON.stringify({requestId, ownerId, automationId, kind, version, rows, maxCost}));
    return true;
  } catch { return false; }
}

export function clearStudioRun(run: SubmittedStudioRun, source: StorageSource = browserStorage): boolean {
  try {
    const storage = source();
    const found = readStoredRun(storage, run.ownerId);
    if (found.status === "empty") return true;
    if (found.status !== "pending") return false;
    const r = found.run;
    if (r.requestId !== run.requestId || r.ownerId !== run.ownerId || r.automationId !== run.automationId ||
        r.kind !== run.kind || r.version !== run.version || r.rows !== run.rows || r.maxCost !== run.maxCost) return false;
    storage.removeItem(recoveryKeyPrefix + run.ownerId);
    return true;
  } catch { return false; }
}

// Only explicit pre-enqueue rejections from the application can release the
// guard without a GET. A lost/network/5xx/ambiguous response cannot.
export function isRejectedBeforeEnqueue(status: number, detail: unknown): boolean {
  if (status === 422) return (Array.isArray(detail) && detail.length > 0) ||
    detail === "Payload exceeds workflow limits" || detail === "Invalid JSON";
  if (status === 429) {
    if (detail === "Wait for queued work to complete") return true;
    if (!detail || typeof detail !== "object") return false;
    const rate = detail as Record<string, unknown>;
    return rate.code === "RATE_LIMITED" &&
      rate.message === "Too many requests. Try again later." &&
      typeof rate.retry_after_seconds === "number" &&
      Number.isSafeInteger(rate.retry_after_seconds) && rate.retry_after_seconds > 0;
  }
  if (status !== 409) return false;
  return detail === "Publish a version before running" ||
    detail === "Model offer unavailable or expired. Refresh verification or change the step." ||
    detail === "Third-party offers are available for draft comparison only" ||
    detail === "Workflow version changed; refresh and confirm again" ||
    (!!detail && typeof detail === "object" &&
      (detail as {message?:unknown}).message === "Maximum cost below current quote");
}

export function matchesStudioRun(value: unknown, expected: SubmittedStudioRun): boolean {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  const cap = canonicalAmount(expected.maxCost);
  return typeof row.id === "string" && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(row.id) &&
    row.request_id === expected.requestId && row.owner_user_id === expected.ownerId &&
    row.automation_id === expected.automationId && row.kind === expected.kind &&
    row.version === expected.version && row.rows === expected.rows &&
    typeof row.max_cost_acp === "string" && cap !== null && canonicalAmount(row.max_cost_acp) === cap &&
    typeof row.state === "string" &&
    ["queued", "awaiting_review", "approved", "completed", "failed", "cancelled", "rejected"].includes(row.state);
}

export const runRecoveryCopy = {
  en: {blocked: "This tab cannot safely restore or save paid run submissions. Paid manual and CSV runs are disabled here.", pending: "The paid run submission is unconfirmed. Do not send it again. Check the original request; a missing result does not mean it failed.", check: "Check submitted run", unresolved: "The original run is not confirmed yet. No new run was sent."},
  ru: {blocked: "В этой вкладке нельзя безопасно восстановить или сохранить отправку платного запуска. Ручные и CSV-запуски отключены.", pending: "Отправка платного заказа не подтверждена. Не отправляйте его повторно. Проверьте исходный запрос: отсутствие результата не означает отказ.", check: "Проверить отправленный запуск", unresolved: "Исходный запуск пока не подтверждён. Новый заказ не отправлен."},
  uk: {blocked: "У цій вкладці неможливо безпечно відновити або зберегти надсилання платного запуску. Ручні та CSV-запуски вимкнено.", pending: "Надсилання платного замовлення не підтверджено. Не надсилайте його повторно. Перевірте початковий запит: відсутність результату не означає відмову.", check: "Перевірити надісланий запуск", unresolved: "Початковий запуск ще не підтверджено. Нове замовлення не надіслано."},
  de: {blocked: "Dieser Tab kann bezahlte Übermittlungen nicht sicher speichern oder wiederherstellen. Manuelle und CSV-Läufe sind hier deaktiviert.", pending: "Die Übermittlung des bezahlten Laufs ist unbestätigt. Nicht erneut absenden. Prüfen Sie die ursprüngliche Anfrage; ein fehlendes Ergebnis bedeutet keine Ablehnung.", check: "Übermittelten Lauf prüfen", unresolved: "Der ursprüngliche Lauf ist noch unbestätigt. Es wurde kein neuer Lauf gesendet."},
  "zh-Hant": {blocked: "此分頁無法安全儲存或還原付費執行的提交，因此已停用手動與 CSV 執行。", pending: "付費執行的提交尚未確認。請勿重送。請查詢原始請求；查無結果並不代表失敗。", check: "查詢已提交的執行", unresolved: "原始執行尚未確認。未提交新的執行。"},
};
