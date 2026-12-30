import { reportReceiptSnapshot } from "./reportReceipt";

const fields = {
  "agency-cart-review": ["findings", "risks", "retest"],
  "agency-lead-review": ["ranking", "unknowns", "draft"],
} as const;

// Reuse the server-record identity, but require a complete delivered result for
// the dedicated form. No result or decision is created by this helper.
export function assessableReport(value: unknown, ownerId: string): {id: string; hash: string} | null {
  const receipt = reportReceiptSnapshot(value, ownerId);
  if (!receipt || receipt.status !== "completed" || !receipt.resultHash || !/^[0-9a-f]{64}$/.test(receipt.resultHash))
    return null;
  const run = value as {workflow_slug: keyof typeof fields; result?: {status?: unknown; workflow_slug?: unknown; deliverable?: Record<string, unknown>; degraded_run?: unknown}};
  const result = run.result;
  if (!result || result.status !== "completed" || result.workflow_slug !== run.workflow_slug || result.degraded_run || !result.deliverable) return null;
  const keys = fields[run.workflow_slug];
  const parts = keys.map(key => result.deliverable![key]);
  if (parts.some(part => typeof part !== "string" || part.trim().length < 12) ||
      new Set(parts.map(part => (part as string).trim())).size !== keys.length) return null;
  return {id: receipt.id, hash: receipt.resultHash};
}
