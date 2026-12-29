// Display only bounded, fixed-schema data from the offline CLI. No provenance claim.
import { hasDuplicateKeys } from "./claimComparison";
export const maxReportBytes = 256 * 1024;
const prompts = {
  "shop-before": "0093761a798f5ecee0a23f3bb3785c7efe53f90227dd289083b23656a82f4493",
  "shop-after": "504846568c89ffa4d11c8d8b0274517abf4a48353928fef4c49b56fbcf990023",
  "creator-before": "b9f6229a213f2476fe97cfeb6269ec625159d45a59a81477b7580194f351e468",
  "creator-after": "0f9226f00196b2f2638fbbaf07185f2c8f4cf946a25ae6927b9069511b794881",
  "developer-before": "cdd167216f71edfcaffb7dead30dd0335c07857615f9bc7cb505cfa680491e1c",
  "developer-after": "30007c0d039e47ad4a8b905fbeec40dab3df2252bf66046783c6a727d7cf9dfb",
  "web3-before": "ad68d9df4ccdeaf3f50c3b79ec36c789d09af74702bd45a0c6d6bf91efea7484",
  "web3-after": "c1ed64acdc151e4c902ad1e9e4a993e08f2a66193494699e7307d57021b7c441"
} as const;
export const caseIds = Object.keys(prompts) as (keyof typeof prompts)[];
type CaseId = typeof caseIds[number];
type Status = "passed" | "failed" | "missing" | "unreadable";
type Currency = "EUR" | "ACP" | null;
type ObservationStatus = "matched" | "missing" | "mismatch" | "unbound";
type Observation = { status: ObservationStatus; duration: number | null; cost: number | null };
type Row = { caseId: CaseId; status: Status; observation: Observation | null };
export type Candidate = { index: number; rows: Row[]; counts: Record<Status, number>;
  observations: null | { currency: Currency; timed: number; costed: number;
    median: number | null; total: number | null; knownSubtotal: number | null } };
const statuses = ["passed", "failed", "missing", "unreadable"] as const;
const object = (x: unknown): x is Record<string, unknown> => !!x && typeof x === "object" && !Array.isArray(x);
const exactKeys = (x: unknown, keys: readonly string[]): x is Record<string, unknown> =>
  object(x) && Object.keys(x).length === keys.length && keys.every(k => Object.hasOwn(x, k));
const hash = (x: unknown) => typeof x === "string" && x.length === 64 && /^[a-f0-9]+$/.test(x);
const bounded = (x: unknown, max: number): x is number | null =>
  x === null || (typeof x === "number" && Number.isSafeInteger(x) && x >= 0 && x <= max);

export function readAcceptanceReport(raw: string): Candidate[] | null {
  if (new TextEncoder().encode(raw).length > maxReportBytes) return null;
  try {
    const report: unknown = JSON.parse(raw);
    if (hasDuplicateKeys(raw) || !object(report) || report.suite !== "marketplace-acceptance-v1" ||
        !Array.isArray(report.case_ids) || report.case_ids.length !== caseIds.length ||
        !caseIds.every((id, i) => report.case_ids instanceof Array && report.case_ids[i] === id) ||
        !exactKeys(report.prompt_sha256, caseIds) || !caseIds.every(id =>
          object(report.prompt_sha256) && report.prompt_sha256[id] === prompts[id]) ||
        !Array.isArray(report.candidates) || report.candidates.length < 1 || report.candidates.length > 5) return null;
    const measured = report.measurement_format === "marketplace-observations-v1" &&
      report.measurement_source === "operator_supplied_unverified";
    if (!measured && (Object.hasOwn(report, "measurement_format") ||
      Object.hasOwn(report, "measurement_source") || Object.hasOwn(report, "measurements_complete"))) return null;
    const out: Candidate[] = [];
    for (const [i, candidate] of report.candidates.entries()) {
      if (!object(candidate) || candidate.candidate !== i + 1 || !exactKeys(candidate.cases, caseIds)) return null;
      const measurements = candidate.measurements;
      if (measured ? !object(measurements) : Object.hasOwn(candidate, "measurements")) return null;
      const currency = measured && object(measurements) ? measurements.currency : null;
      if (currency !== null && currency !== "EUR" && currency !== "ACP") return null;
      const observationCases = object(measurements) ? measurements.cases : null;
      if (measured && !exactKeys(observationCases, caseIds)) return null;
      const rows: Row[] = [];
      const counts = { passed: 0, failed: 0, missing: 0, unreadable: 0 };
      for (const caseId of caseIds) {
        const item = candidate.cases[caseId];
        if (!object(item) || !statuses.includes(item.status as Status)) return null;
        const status = item.status as Status;
        const result = item.result;
        if (status === "passed" || status === "failed") {
          if (!object(result) || result.suite !== report.suite || result.case !== caseId ||
              result.prompt_sha256 !== prompts[caseId] ||
              result.passed !== (status === "passed") ||
              !(result.answer_sha256 === null || hash(result.answer_sha256)) ||
              (status === "passed" && !hash(result.answer_sha256))) return null;
        } else if (result !== null) return null;
        let observation: Observation | null = null;
        if (measured && object(observationCases)) {
          const obs = observationCases[caseId];
          if (!object(obs) || !["matched", "missing", "mismatch", "unbound"].includes(obs.status as string) ||
              !bounded(obs.duration_ms, 86400000) || !bounded(obs.cost_minor_units, 10**12) ||
              (currency === null && obs.cost_minor_units !== null) ||
              (obs.status !== "matched" && (obs.duration_ms !== null || obs.cost_minor_units !== null)) ||
              (obs.status === "matched" && (!object(result) || !hash(result.answer_sha256)))) return null;
          observation = {status: obs.status as ObservationStatus, duration: obs.duration_ms, cost: obs.cost_minor_units};
        }
        counts[status]++;
        rows.push({caseId, status, observation});
      }
      // Never use supplied aggregate numbers; recompute from those same eight rows.
      const durations = rows.flatMap(r => r.observation?.duration != null ? [r.observation.duration] : []).sort((a,b) => a-b);
      const costs = rows.flatMap(r => r.observation?.cost != null ? [r.observation.cost] : []);
      const sum = costs.reduce((a,b) => a+b, 0);
      out.push({index: i+1, rows, counts, observations: measured ? {
        currency, timed: durations.length, costed: costs.length,
        median: durations.length === 8 ? (durations[3] + durations[4])/2 : null,
        total: costs.length === 8 ? sum : null, knownSubtotal: costs.length ? sum : null,
      } : null});
    }
    return out;
  } catch { return null; }
}
