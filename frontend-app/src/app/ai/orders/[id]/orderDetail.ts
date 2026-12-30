import { orderId } from "../../models/orderLink";
import { readStepReceipts, type StepReceipt } from "../../models/workflowStepReceipt";

const statuses = ["reserved", "review", "disputed", "paid", "refunded"] as const;
type Status = typeof statuses[number];
export type OrderDetail = {
  quote_id: string;
  status: Status;
  charge_acp: string;
  model: string;
  answer: string | null;
  answer_sha256: string | null;
  created_at: string;
  due_at: string | null;
  receipt: string | null;
  mode: string;
  steps: StepReceipt[];
};
const date = (value: unknown): value is string =>
  typeof value === "string" && value.length <= 64 && Number.isFinite(Date.parse(value));

export function readOrderDetail(value: unknown, expected: string): OrderDetail | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const row = value as Record<string, unknown>;
  if (!orderId(expected) || orderId(row.quote_id) !== orderId(expected) ||
      !statuses.includes(row.status as Status) ||
      typeof row.charge_acp !== "string" || !/^\d{1,24}(?:\.\d{1,8})?$/.test(row.charge_acp) ||
      typeof row.model !== "string" || !row.model.trim() ||
      !(row.answer === null || typeof row.answer === "string") ||
      !date(row.created_at) || !(row.due_at === null || date(row.due_at)) ||
      !(row.receipt === null || orderId(row.receipt)) ||
      typeof row.mode !== "string" || !["sequential", "parallel", "synthesis"].includes(row.mode)) return null;
  return {
    quote_id: orderId(expected)!, status: row.status as Status, charge_acp: row.charge_acp,
    model: row.model, answer: row.answer,
    answer_sha256: typeof row.answer_sha256 === "string" && /^[0-9a-f]{64}$/.test(row.answer_sha256) && row.answer !== null ? row.answer_sha256 : null,
    created_at: row.created_at, due_at: row.due_at,
    receipt: orderId(row.receipt), mode: row.mode, steps: readStepReceipts(row.step_receipts),
  };
}
