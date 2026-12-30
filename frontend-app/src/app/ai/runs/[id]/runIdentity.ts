const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const statuses = ["quoted", "paid", "queued", "running", "completed", "failed", "cancelled"];
export const validRunId = (value: string) => value.length === 36 && uuid.test(value);
export const responseMismatch = "WORKFLOW_RUN_RESPONSE_MISMATCH";

export class RunResponseError extends Error {
  constructor() { super(responseMismatch); }
}

// The private API is owner-scoped. Independently bind every result to the
// account and request that the view is actually displaying.
export function checkOwnedRun(value: unknown, ownerId: string, runId?: string) {
  if (!ownerId || !record(value) || value.owner_user_id !== ownerId
    || typeof value.id !== "string" || !validRunId(value.id)
    || (runId !== undefined && value.id !== runId)
    || typeof value.status !== "string" || !statuses.includes(value.status)
    || typeof value.workflow_slug !== "string" || !value.workflow_slug
    || !record(value.price) || typeof value.price.amount !== "string" || typeof value.price.currency !== "string"
    || !record(value.inputs) || !record(value.preview) || !record(value.receipt) || !record(value.receipt.proof))
    throw new RunResponseError();
  return value.id;
}

export function checkRunArtifacts(trail: unknown, bundle: unknown, ownerId: string, runId: string) {
  if (!record(trail) || trail.workflow_run_id !== runId || !Array.isArray(trail.chain_receipts)
    || !record(bundle) || bundle.workflow_run_id !== runId || !Array.isArray(bundle.chain_receipts)
    || !record(bundle.summary) || typeof bundle.proof_hash !== "string")
    throw new RunResponseError();
  checkOwnedRun(bundle.run,ownerId,runId);
}

export function checkRunRefund(value: unknown, ownerId: string, paymentId: string) {
  if (!record(value) || value.user_id !== ownerId || value.payment_intent_id !== paymentId)
    throw new RunResponseError();
}
