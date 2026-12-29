// Inputs are buyer-supplied statements, not independently verified evidence.
export const TOKEN_RISK_FIELDS = [
  "project_name", "token_symbol", "token_type", "chain", "contract_address",
  "token", "liquidity_model", "geography",
] as const;
type RiskField = (typeof TOKEN_RISK_FIELDS)[number];
export type TokenRiskForm = Record<RiskField, string> & { competitors_text: string };

export function emptyTokenRiskForm(): TokenRiskForm {
  return { ...Object.fromEntries(TOKEN_RISK_FIELDS.map(key => [key, ""])) as Record<RiskField, string>, competitors_text: "" };
}

export function tokenRiskInputs(form: TokenRiskForm): Record<string, string | string[]> {
  const values: Record<string, string | string[]> = Object.fromEntries(
    TOKEN_RISK_FIELDS.map(key => [key, form[key].trim()]).filter(([, value]) => value !== ""),
  );
  const competitors = form.competitors_text.split(/\r?\n/).map(value => value.trim()).filter(Boolean);
  if (competitors.length) values.competitors = competitors;
  return values;
}

export function readTokenRiskForm(inputs: unknown): TokenRiskForm | null {
  if (!inputs || typeof inputs !== "object" || Array.isArray(inputs)) return null;
  const form = emptyTokenRiskForm();
  for (const [key, value] of Object.entries(inputs)) {
    if (key === "competitors") {
      // The line-based editor must not split, trim, or discard supplied entries.
      if (!Array.isArray(value) || !value.length ||
          value.some(item => typeof item !== "string" || !item || item !== item.trim() || /[\r\n]/.test(item))) return null;
      form.competitors_text = value.join("\n");
    } else {
      // Preserve exact unfamiliar fields, explicit null/empty values and whitespace in JSON mode.
      if (!TOKEN_RISK_FIELDS.includes(key as RiskField) || typeof value !== "string" ||
          !value || value !== value.trim() || /[\r\n]/.test(value)) return null;
      form[key as RiskField] = value;
    }
  }
  return form;
}

export function isTokenRiskWorkflow(slug: string): boolean {
  return slug === "token-risk-report" || slug === "token-risk-report-pro";
}
