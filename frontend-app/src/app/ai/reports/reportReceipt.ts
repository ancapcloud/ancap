// Display only the allowlisted fields of the already owner-scoped run response.
// A hash here identifies a server record; it is not a locally verified file hash.
const object = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const hash = (value: unknown) => typeof value === "string" && /^[0-9a-f]{64}$/i.test(value) ? value : null;
const identifier = (value: unknown) => typeof value === "string" && /^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127}$/.test(value) ? value : null;
const oneOf = <T extends string>(value: unknown, values: readonly T[]): T | null =>
  typeof value === "string" && values.includes(value as T) ? value as T : null;

function date(value: unknown): string | null {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value)) return null;
  const parsed = new Date(value);
  return Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 19) === value.slice(0, 19) ? value : null;
}

// PaymentIntent.amount_value is Numeric(36, 18); preserve its exact decimal text.
function acpAmount(value: unknown): string | null {
  const item = object(value);
  return item.currency === "ACP" && typeof item.amount === "string" && /^\d{1,18}(?:\.\d{1,18})?$/.test(item.amount)
    ? item.amount : null;
}

export function reportReceiptSnapshot(value: unknown, ownerId: string) {
  const run = object(value);
  const status = oneOf(run.status, ["completed", "failed", "cancelled"] as const);
  // The actual API supplies owner_user_id. Never expose a receipt for a stale
  // account or an unrelated run, even if a malformed response reaches the UI.
  if (!ownerId || run.owner_user_id !== ownerId || typeof run.id !== "string" || !uuid.test(run.id)
      || !status || !oneOf(run.workflow_slug, ["agency-cart-review", "agency-lead-review"] as const)) return null;
  const proof = object(object(run.receipt).proof);
  if (proof.require_model_result !== true) return null;
  const usage = object(proof.llm_usage);
  const payment = oneOf(proof.payment_intent_status, ["reserved", "captured", "refunded"] as const);
  const amount = acpAmount(object(proof.payment_confirmation).payment_amount);
  const modelStatus = oneOf(usage.status, ["succeeded", "fallback", "failed", "disabled", "compliance_locked"] as const);
  const result = object(run.result);
  // Only new, server-owned reason codes with consistent execution evidence.
  // Historical generic reasons may also mean an invalid report format.
  const failureReason = status === "failed" && result.status === "failed"
    ? result.reason === "report_result_invalid" && modelStatus === "succeeded" && usage.fallback_used === false
      ? "report_result_invalid"
      : result.reason === "report_model_unavailable"
        && (usage.fallback_used === true || (modelStatus !== null && modelStatus !== "succeeded"))
        ? "report_model_unavailable" : null
    : null;
  return {
    id: run.id,
    status,
    payment,
    paymentAmount: payment ? amount : null,
    inputHash: hash(proof.input_hash),
    // A failed/cancelled result may only be a failure record, not a deliverable.
    resultHash: status === "completed" && Object.keys(object(run.result)).length > 0 ? hash(run.result_hash) : null,
    executedAt: date(proof.executed_at),
    provider: identifier(usage.provider),
    model: identifier(usage.model),
    modelStatus,
    failureReason,
    templateFallback: typeof usage.fallback_used === "boolean" ? usage.fallback_used : null,
  };
}
