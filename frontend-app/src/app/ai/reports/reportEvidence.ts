// Count Unicode code points like Python, not UTF-16 code units. For allowed
// text, Unicode White_Space matches Python str.strip(); the extra ASCII record
// separators recognised by Python are rejected as unsupported controls.
export const reportEvidenceMin = 20;
export const reportEvidenceMax = 4000;
export const evidenceCodePointCount = (value: string): number => Array.from(value).length;
export const evidenceTrimmedCount = (value: string): number =>
  evidenceCodePointCount(value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, ""));

export type EvidenceIssue = "invalid_characters" | "too_short" | "too_long";

export function inspectReportEvidence(value: string): {count: number; issue: EvidenceIssue | null} {
  const count = evidenceCodePointCount(value);
  if (count > reportEvidenceMax) return {count, issue:"too_long"};
  if (/[\p{Cc}\p{Cs}]/u.test(value.replace(/[\n\r\t]/g, ""))) return {count, issue:"invalid_characters"};
  if (evidenceTrimmedCount(value) < reportEvidenceMin) return {count, issue:"too_short"};
  return {count, issue:null};
}
