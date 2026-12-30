import { orderId } from "./orderLink";

export type ReviewTerms = Readonly<{
  id: string;
  amount: string;
  cents: string;
  created: string;
  due: string;
  model: string;
  answer: string | null;
}>;
export type DecisionAction = "accept" | "dispute";
export type ClosedReview = "paid" | "disputed" | "refunded";
export type ReadStatus = "review" | ClosedReview;
export type DecisionState = Readonly<{
  terms: ReviewTerms;
  action: DecisionAction;
  reason?: string;
  phase: "sending" | "checking" | "unknown" | "review" | "resolved";
  observed?: ClosedReview;
}>;

function row(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

function cents(value: unknown): string | null {
  if (typeof value !== "string" || !/^\d{1,22}(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  const units = BigInt(whole + fraction.padEnd(2, "0"));
  return units > 0n ? units.toString() : null;
}

const date = (value: unknown): value is string =>
  typeof value === "string" && value.length <= 64 && Number.isFinite(Date.parse(value));

export function reviewTerms(value: unknown): ReviewTerms | null {
  const r = row(value);
  if (!r || r.status !== "review") return null;
  const id = orderId(r.quote_id), amount = cents(r.charge_acp);
  if (!id || !amount || !date(r.created_at) || !date(r.due_at)
      || typeof r.model !== "string" || !r.model.trim()
      || !(r.answer === null || typeof r.answer === "string")) return null;
  return { id, amount: r.charge_acp as string, cents: amount, created: r.created_at,
    due: r.due_at, model: r.model, answer: r.answer };
}

function exact(value: unknown, terms: ReviewTerms): Record<string, unknown> | null {
  const r = row(value);
  return r && orderId(r.quote_id) === terms.id && cents(r.charge_acp) === terms.cents
    && r.created_at === terms.created ? r : null;
}

export function sameDecisionOrder(value: unknown, terms: ReviewTerms): boolean { return exact(value, terms) !== null; }

function closed(r: Record<string, unknown>): ClosedReview | null {
  return r.due_at === null && (r.status === "paid" || r.status === "disputed" || r.status === "refunded")
    ? r.status : null;
}

// A successful decision reply must confirm the same order, amount and creation
// time, and the expected transition. Anything else needs an exact owner GET.
export function decisionReply(value: unknown, terms: ReviewTerms, action: DecisionAction): ClosedReview | null {
  const r = exact(value, terms);
  if (!r) return null;
  const status = closed(r);
  return status === (action === "accept" ? "paid" : "disputed") ? status : null;
}

// An exact read describes current state, not proof that our attempted action
// caused it. Only a strictly identical outstanding review may enable an
// explicit repeat of the original action; never the opposite action.
export function decisionRead(value: unknown, terms: ReviewTerms): ReadStatus | null {
  const r = exact(value, terms);
  if (!r || typeof r.model !== "string" || !r.model.trim()
      || !(r.answer === null || typeof r.answer === "string")) return null;
  if (r.status === "review") {
    return r.due_at === terms.due && r.model === terms.model && r.answer === terms.answer ? "review" : null;
  }
  return closed(r);
}

// A slow list refresh must not restore a review that the exact endpoint
// already confirmed closed. A dispute may subsequently resolve.
export function advanceObserved(value: unknown, state: DecisionState): ClosedReview | null {
  if (state.phase !== "resolved" || state.observed !== "disputed") return null;
  const status = decisionRead(value, state.terms);
  return status === "paid" || status === "refunded" ? status : null;
}
