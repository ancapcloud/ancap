import { hasDuplicateKeys } from "../app/ai/models/claimComparison";

type ImportableWorkflowPlan = {
  format: "ancap-workflow-plan/v1";
  definition: {
    name: string;
    project_id: string;
    inputs: Record<string, unknown>;
    steps: { slug: string; inputs: Record<string, unknown> }[];
    coin_ids: string[];
    test_cases: { name: string; required_text: string[] }[];
  };
};

export function validateWorkflowPlan(plan: unknown): asserts plan is ImportableWorkflowPlan {
  const object = (v: unknown): v is Record<string, unknown> =>
    !!v && typeof v === "object" && !Array.isArray(v);
  const strings = (v: unknown, max: number): v is string[] =>
    Array.isArray(v) &&
    v.length <= max &&
    v.every((x) => typeof x === "string" && x.length <= 200);
  if (
    !object(plan) ||
    plan.format !== "ancap-workflow-plan/v1" ||
    !object(plan.definition)
  )
    throw new Error("Unsupported workflow plan");
  const d = plan.definition;
  if (
    typeof d.name !== "string" ||
    !d.name.trim() ||
    d.name.length > 120 ||
    typeof d.project_id !== "string" ||
    !object(d.inputs) ||
    (Object.hasOwn(d.inputs, "task_description") &&
      (typeof d.inputs.task_description !== "string" || d.inputs.task_description.length > 12000)) ||
    (Object.hasOwn(d.inputs, "language") &&
      (typeof d.inputs.language !== "string" || !d.inputs.language.trim())) ||
    !Array.isArray(d.steps) ||
    d.steps.length < 1 ||
    d.steps.length > 5 ||
    !d.steps.every(
      (s) =>
        object(s) &&
        typeof s.slug === "string" &&
        s.slug.length <= 100 && s.slug.trim() === s.slug && !!s.slug &&
        object(s.inputs),
    ) ||
    !strings(d.coin_ids, 10) ||
    d.coin_ids.some(id => !id || id.trim() !== id || id.includes(",")) ||
    !Array.isArray(d.test_cases) ||
    d.test_cases.length > 10 ||
    !d.test_cases.every(
      (t) =>
        object(t) &&
        typeof t.name === "string" &&
        t.name.length <= 120 && !!t.name.trim() &&
        strings(t.required_text, 10) &&
        t.required_text.length > 0 && t.required_text.every(phrase => !!phrase.trim()),
    )
  )
    throw new Error("Invalid workflow plan fields");
  // JSON.parse can turn an out-of-range literal into Infinity; JSON.stringify
  // would then silently turn it into null. Limit nesting before rendering or export.
  const pending: {value: unknown; depth: number}[] = [{value: d.inputs, depth: 0},
    ...d.steps.map(step => ({value: step.inputs, depth: 0}))];
  while (pending.length) {
    const {value, depth} = pending.pop()!;
    if (depth > 64 || (typeof value === "number" &&
      (!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value)))))
      throw new Error("Plan contains unsupported numeric values or nesting");
    if (value !== null && typeof value === "object")
      for (const child of Object.values(value)) pending.push({value: child, depth: depth + 1});
  }
}

export const WORKFLOW_PLAN_MAX_BYTES = 200000;

// Validate the file before replacing the local editor. Preserve optional legacy
// fields and arbitrary JSON inputs, but reject values the editor cannot retain.
export function parseWorkflowPlanBytes(bytes: Uint8Array, supportedSlugs: readonly string[]): ImportableWorkflowPlan {
  if (bytes.byteLength > WORKFLOW_PLAN_MAX_BYTES) throw new Error("Plan exceeds limit");
  let raw: string;
  try { raw = new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
  catch { throw new Error("Plan must be valid UTF-8"); }
  let plan: unknown;
  try { plan = JSON.parse(raw); }
  catch { throw new Error("Plan must be valid JSON"); }
  if (hasDuplicateKeys(raw)) throw new Error("Plan contains duplicate JSON keys");
  validateWorkflowPlan(plan);
  if (!plan.definition.steps.every(step => supportedSlugs.includes(step.slug)))
    throw new Error("Plan contains an unavailable workflow step");
  return plan;
}

// Portable export of the current editor (not a saved or published revision).
// Explicit allow-list: no project ID, provider/delivery/model bindings, run
// records, schedule or payment fields. User-authored input text is preserved.
export function portableDraftPlan(draft: {
  name: string;
  steps: { slug: string; inputs: Record<string, unknown> }[];
  inputs: Record<string, unknown>;
  coin_ids: string[];
  require_review: boolean;
  test_cases: { name: string; required_text: string[] }[];
}) {
  const plan = {
    format: "ancap-workflow-plan/v1",
    definition: {
      name: draft.name,
      project_id: "",
      steps: draft.steps.map(step => ({slug: step.slug, inputs: step.inputs})),
      inputs: draft.inputs,
      coin_ids: draft.coin_ids,
      require_review: draft.require_review,
      connection_ids: [],
      provider_connection_id: null,
      test_cases: draft.test_cases,
    },
    note: "Unsaved editor draft. Select a project and reconnect credentials on import. User-authored input text may contain private information.",
  };
  validateWorkflowPlan(plan);
  // Match exactly the importer and downloadWorkflowJson's pretty JSON format.
  if (new TextEncoder().encode(JSON.stringify(plan, null, 2)).length > WORKFLOW_PLAN_MAX_BYTES)
    throw new Error("Plan exceeds limit");
  return plan;
}

export const WORKFLOW_CSV_MAX_BYTES = 64000;

// Decode strictly: File.text() would replace invalid UTF-8 bytes with U+FFFD.
export function parseWorkflowCsvBytes(bytes: Uint8Array): Record<string, string>[] {
  if (bytes.byteLength > WORKFLOW_CSV_MAX_BYTES) throw new Error("CSV exceeds 64 KB");
  let text: string;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
  catch { throw new Error("CSV must be valid UTF-8"); }
  return parseWorkflowCsv(text);
}

export function parseWorkflowCsv(raw: string): Record<string, string>[] {
  if (raw.length > WORKFLOW_CSV_MAX_BYTES || new TextEncoder().encode(raw).length > WORKFLOW_CSV_MAX_BYTES)
    throw new Error("CSV exceeds 64 KB");
  if (raw.includes("\0")) throw new Error("CSV contains a NUL character");
  const rows: string[][] = [];
  let row: string[] = [], field = "", started = false;
  let state: "unquoted" | "quoted" | "closed" = "unquoted";
  const finishField = () => {
    row.push(field);
    if (row.length > 30) throw new Error("CSV has more than 30 columns");
    field = "";
    state = "unquoted";
  };
  const finishRow = () => {
    finishField();
    // Reject empty records instead of silently dropping a requested batch row.
    if (!row.some(value => value.trim() !== "")) throw new Error("CSV contains an empty row");
    rows.push(row);
    if (rows.length > 21) throw new Error("CSV requires headers and 1–20 rows");
    row = [];
    started = false;
  };
  const text = raw.replace(/^\uFEFF/, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (state === "quoted") {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; }
        else state = "closed";
      } else field += c;
      continue;
    }
    if (c === ",") { started = true; finishField(); }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      finishRow();
    } else {
      // After a closing quote, only a separator, record terminator or EOF is legal.
      if (state === "closed") throw new Error("Unexpected text after CSV closing quote");
      started = true;
      if (c === '"') {
        if (field !== "") throw new Error("Invalid CSV quote");
        state = "quoted";
      } else field += c;
    }
  }
  if (state === "quoted") throw new Error("Unclosed CSV quote");
  if (started || row.length) finishRow();
  if (rows.length < 2)
    throw new Error("CSV requires headers and 1–20 rows");
  const headers = rows[0].map((h) => h.trim());
  if (
    headers.some(
      (h) =>
        !/^[a-zA-Z][a-zA-Z0-9_]{0,63}$/.test(h) ||
        ["constructor", "prototype"].includes(h),
    ) ||
    new Set(headers).size !== headers.length
  )
    throw new Error("Use unique input names as CSV headers");
  return rows.slice(1).map((values) => {
    if (values.length !== headers.length || values.some((v) => v.length > 2000))
      throw new Error("Invalid CSV row length");
    return Object.fromEntries(headers.map((h, i) => [h, values[i]]));
  });
}

export function quoteWorkflowPlan(amounts: string[], rows = 1): string | null {
  if (!amounts.length || !Number.isInteger(rows) || rows < 1 || rows > 20)
    return null;
  let total = 0n;
  for (const amount of amounts) {
    if (!/^\d{1,18}(\.\d{1,18})?$/.test(amount)) return null;
    const [whole, fraction = ""] = amount.split(".");
    total += BigInt(whole) * 10n ** 18n + BigInt(fraction.padEnd(18, "0"));
  }
  total *= BigInt(rows);
  const fraction = (total % 10n ** 18n)
    .toString()
    .padStart(18, "0")
    .replace(/0+$/, "");
  return `${total / 10n ** 18n}${fraction ? "." + fraction : ""}`;
}

export function downloadWorkflowJson(name: string, value: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function resultSummary(value: unknown): string {
  if (!value || typeof value !== "object") return String(value ?? "");
  const item = value as Record<string, unknown>;
  const deliverable = item.deliverable as Record<string, unknown> | undefined;
  return String(
    deliverable?.summary ||
      deliverable?.raw_text ||
      item.summary ||
      item.note ||
      "",
  );
}

// A public starter may be inspected or downloaded before the user creates a
// workspace. Reuse the same portable definition format as the Studio editor.
export function starterTemplatePlan(item: unknown, supportedSlugs: readonly string[], language: string) {
  const object = (v: unknown): v is Record<string, unknown> =>
    !!v && typeof v === "object" && !Array.isArray(v);
  if (!object(item) || item.sellable !== false || item.executes !== false ||
      item.require_review !== true || item.provider_connection_id !== null ||
      !Array.isArray(item.connection_ids) || item.connection_ids.length !== 0 ||
      typeof item.title !== "string" || typeof item.summary !== "string" ||
      item.summary.length > 12000 || !Array.isArray(item.steps) || !Array.isArray(item.test_cases))
    throw new Error("Unsupported public starter template");
  const steps = item.steps.map(step => {
    if (!object(step) || typeof step.slug !== "string" || !supportedSlugs.includes(step.slug) ||
        !object(step.inputs) || Object.hasOwn(step, "model_offer_id"))
      throw new Error("Unsupported starter step");
    return {slug: step.slug, inputs: step.inputs};
  });
  const test_cases = item.test_cases.map(test => {
    if (!object(test) || typeof test.name !== "string" || !Array.isArray(test.required_text) ||
        !test.required_text.every(t => typeof t === "string"))
      throw new Error("Invalid starter quality checks");
    return {name: test.name, required_text: [...test.required_text] as string[]};
  });
  return portableDraftPlan({
    name: item.title,
    steps,
    inputs: {task_description: item.summary, language},
    coin_ids: [],
    require_review: true,
    test_cases,
  });
}
