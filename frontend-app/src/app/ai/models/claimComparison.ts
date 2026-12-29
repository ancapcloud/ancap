/** Local structural agreement check. Deliberately does NOT verify factual truth. */
export type Claim = { value: string | null; sources: string[] };
export type ComparisonRow = {
  field: string;
  status: "agreement" | "unknown" | "conflict";
  answers: Claim[];
};
type ErrorCode = "configuration" | "answer-count" | "invalid-json" | "invalid-schema" | "duplicate-key" |
  "unknown-field" | "duplicate-field" | "missing-field" | "invalid-sources" | "too-long";
export type Comparison = { ok: true; rows: ComparisonRow[] } | { ok: false; code: ErrorCode; answer?: number };

export const maxAnswerLength = 16000;
const validId = (id: string) => id.length >= 1 && id.length <= 64 && !/[^A-Za-z0-9._-]/.test(id);

function validIds(ids: string[], max: number) {
  return ids.length > 0 && ids.length <= max && ids.every(validId) &&
    new Set(ids).size === ids.length;
}

// JSON.parse silently accepts duplicate object properties. Detect them in the
// validated JSON token stream, including equivalent escaped property names.
export function hasDuplicateKeys(raw: string): boolean {
  const tokens = raw.match(/"(?:\\[\s\S]|[^"\\])*"|[{}\[\]:,]/g) || [];
  const stack: (Set<string> | null)[] = [];
  for (let i = 0; i < tokens.length; i++) {
    const token = tokens[i];
    if (token === "{") stack.push(new Set());
    else if (token === "[") stack.push(null);
    else if (token === "}" || token === "]") stack.pop();
    else if (token.startsWith('"') && tokens[i + 1] === ":") {
      const keys = stack[stack.length - 1];
      if (keys) {
        const key: string = JSON.parse(token);
        if (keys.has(key)) return true;
        keys.add(key);
      }
    }
  }
  return false;
}

export function compareClaims(fields: string[], allowedSources: string[], inputs: string[]): Comparison {
  if (!validIds(fields, 20) || !validIds(allowedSources, 50)) return { ok: false, code: "configuration" };
  if (inputs.length < 2 || inputs.length > 5) return { ok: false, code: "answer-count" };
  const expected = new Set(fields), sourceIds = new Set(allowedSources);
  const parsed: Map<string, Claim>[] = [];
  for (let index = 0; index < inputs.length; index++) {
    const reject = (code: ErrorCode): Comparison => ({ ok: false, code, answer: index + 1 });
    const raw = inputs[index];
    if (raw.length > maxAnswerLength) return reject("too-long");
    let result: unknown;
    try {
      result = JSON.parse(raw);
      if (hasDuplicateKeys(raw)) return reject("duplicate-key");
    } catch { return reject("invalid-json"); }
    if (!Array.isArray(result)) return reject("invalid-schema");
    const claims = new Map<string, Claim>();
    for (const claim of result) {
      if (!claim || typeof claim !== "object" || Array.isArray(claim) ||
        Object.keys(claim).length !== 3 ||
        !Object.hasOwn(claim, "field") || !Object.hasOwn(claim, "value") || !Object.hasOwn(claim, "sources") ||
        typeof claim.field !== "string" ||
        (claim.value !== null && (typeof claim.value !== "string" || !claim.value.trim() || claim.value.length > 500)) ||
        !Array.isArray(claim.sources)) return reject("invalid-schema");
      if (!expected.has(claim.field)) return reject("unknown-field");
      if (claims.has(claim.field)) return reject("duplicate-field");
      if (claim.sources.some((source: unknown) => typeof source !== "string" || !sourceIds.has(source)) ||
        new Set(claim.sources).size !== claim.sources.length ||
        (claim.value === null ? claim.sources.length !== 0 : claim.sources.length === 0)) return reject("invalid-sources");
      claims.set(claim.field, { value: claim.value, sources: [...claim.sources].sort() });
    }
    if (claims.size !== fields.length) return reject("missing-field");
    parsed.push(claims);
  }
  return { ok: true, rows: fields.map(field => {
    const answers = parsed.map(claims => claims.get(field)!);
    const first = answers[0];
    const equal = answers.every(answer => answer.value === first.value &&
      answer.sources.length === first.sources.length && answer.sources.every((source, i) => source === first.sources[i]));
    return { field, status: equal ? (first.value === null ? "unknown" : "agreement") : "conflict", answers };
  }) };
}

// Generate a common answer contract, not factual source material or a model
// invocation. The buyer supplies the same task and real sources separately.
export function claimPrompt(fields:string[],allowedSources:string[]):string|null {
  if(!validIds(fields,20)||!validIds(allowedSources,50))return null;
  return [
    "Use only the task and source material I provide separately. Do not invent facts or source citations.",
    "Return only a strict JSON array, without Markdown or explanation. Include exactly one object for each required field, no extra properties.",
    "Required fields: "+JSON.stringify(fields),
    "Allowed source IDs: "+JSON.stringify(allowedSources),
    "Each object must contain field (exact required ID), value (nonempty string, maximum 500 characters, or null), and sources (array of unique allowed source IDs).",
    "For an unsupported or unknown value use null and an empty sources array. Every non-null value must cite at least one source that actually supports it.",
    "Use this structure and replace null only when the supplied evidence supports an answer:",
    JSON.stringify(fields.map(field=>({field,value:null,sources:[]}))),
  ].join("\n");
}

export function comparisonCounts(rows:ComparisonRow[]){
  return {agreement:rows.filter(r=>r.status==="agreement").length,
    unknown:rows.filter(r=>r.status==="unknown").length,
    conflict:rows.filter(r=>r.status==="conflict").length};
}

// Re-evaluate the exact current inputs before preparing a download. The
// resulting file contains normalized claims, not raw pasted JSON or a claim
// of model identity, source authenticity, or factual correctness.
export function claimComparisonReport(fields:string[],allowedSources:string[],inputs:string[]){
  const result=compareClaims(fields,allowedSources,inputs);
  if(!result.ok)return null;
  return {
    schema:"ancap.local-claim-comparison.v1",
    scope:"structural_agreement_only",
    candidates:inputs.length,
    required_fields:[...fields],
    allowed_source_ids:[...allowedSources],
    counts:comparisonCounts(result.rows),
    rows:result.rows.map(row=>({field:row.field,status:row.status,answers:row.answers.map((claim,i)=>({
      candidate:i+1,value:claim.value,source_ids:[...claim.sources],
    }))})),
    limitations:[
      "Candidate numbers reflect paste order, not verified model identity.",
      "Agreement does not establish accuracy. Source IDs and actual material are not independently verified.",
      "The report contains normalized values and source IDs, not original raw JSON, task or source documents.",
      "No model calls, orders or factual verification were performed by this comparison.",
    ],
  };
}
