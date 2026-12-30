import { evidenceTrimmedCount, evidenceCodePointCount, reportEvidenceMax } from "./reportEvidence";

export const reportRoles = {
  "agency-cart-review": "AI Quality Manager",
  "agency-lead-review": "AI Sales",
} as const;
export type ReportRole = keyof typeof reportRoles;
export type ReportRun = {
  id: string;
  owner_user_id: string;
  workflow_slug: ReportRole;
  status: "quoted" | "paid" | "queued" | "running" | "completed" | "failed" | "cancelled";
  inputs: { evidence: string };
  price: { amount: string; currency: string };
  receipt: { proof: { require_model_result: boolean; pricing_basis: { amount: string; currency: string }; payment_intent_status?: string } };
  result?: { deliverable?: Record<string, string> } | null;
};

const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const statuses = ["quoted", "paid", "queued", "running", "completed", "failed", "cancelled"];
const record = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;

// Do not carry an unvalidated response into UI state or into a paid operation.
export class ReportResponseError extends Error {
  constructor() { super("Report response unavailable"); }
}

type ExpectedReport = {
  id?: string;
  workflow_slug?: ReportRole;
  evidence?: string;
};

export function validateReportRun(value: unknown, ownerId: string, expected: ExpectedReport = {}): ReportRun {
  const run = record(value);
  const inputs = record(run?.inputs);
  const proof = record(record(run?.receipt)?.proof);
  const price = record(run?.price);
  const basis = record(proof?.pricing_basis);
  const result = run?.result;
  const deliverable = record(result)?.deliverable;
  if (!ownerId || !run || run.owner_user_id !== ownerId
    || typeof run.id !== "string" || !uuid.test(run.id) || (expected.id !== undefined && run.id !== expected.id)
    || typeof run.workflow_slug !== "string" || !Object.hasOwn(reportRoles, run.workflow_slug)
    || (expected.workflow_slug !== undefined && run.workflow_slug !== expected.workflow_slug)
    || typeof run.status !== "string" || !statuses.includes(run.status)
    || !inputs || Object.keys(inputs).length !== 1 || typeof inputs.evidence !== "string"
    || evidenceTrimmedCount(inputs.evidence) === 0 || evidenceCodePointCount(inputs.evidence) > reportEvidenceMax || inputs.evidence.includes("\0")
    || (expected.evidence !== undefined && inputs.evidence !== expected.evidence)
    || proof?.require_model_result !== true || price?.currency !== "ACP"
    || typeof price.amount !== "string" || !/^490(?:\.0{1,18})?$/.test(price.amount)
    || basis?.currency !== "EUR" || typeof basis.amount !== "string" || !/^4\.90{0,17}$/.test(basis.amount)
    || (result != null && !record(result))
    || (deliverable !== undefined && !record(deliverable)))
    throw new ReportResponseError();
  return run as ReportRun;
}
