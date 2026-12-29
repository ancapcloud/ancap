export type DraftQualityCase = { name: string; required_text: string[] };

// A blank phrase matches every serialized result on the server. An empty
// group also passes vacuously. Require an intentional nonblank test or remove
// the group before creating a new saved version. Zero groups is permitted.
export function validDraftQualityCases(cases: DraftQualityCase[]): boolean {
  return cases.length <= 10 && cases.every(c =>
    c.name.trim().length > 0 && c.name.length <= 120 &&
    c.required_text.length > 0 && c.required_text.length <= 10 &&
    c.required_text.every(phrase => phrase.trim().length > 0));
}

export function updateDraftQualityCase(cases: DraftQualityCase[], index: number, patch: Partial<DraftQualityCase>): DraftQualityCase[] {
  return cases.map((c, i) => i === index ? {...c, ...patch} : c);
}

// This is intentionally a text-only rehearsal, not the server passport. The
// input is exactly the pasted representation, not parsed/re-serialized JSON.
export type QualityPreview =
  | { status: "empty" | "no_checks" | "invalid_checks" | "too_large" }
  | { status: "checked"; groups: { name: string; passed: boolean; phrases: { text: string; found: boolean }[] }[] };

export const QUALITY_PREVIEW_MAX_BYTES = 64000;

export function previewDraftQuality(cases: DraftQualityCase[], sample: string): QualityPreview {
  if (!cases.length) return { status: "no_checks" };
  if (!validDraftQualityCases(cases)) return { status: "invalid_checks" };
  // Bound both the pasted sample and legacy saved terms before case folding.
  const encoder = new TextEncoder();
  const length = (s: string) => s.length > QUALITY_PREVIEW_MAX_BYTES ? s.length : encoder.encode(s).length;
  if (length(sample) > QUALITY_PREVIEW_MAX_BYTES ||
      cases.some(c => c.required_text.some(p => length(p) > QUALITY_PREVIEW_MAX_BYTES)))
    return { status: "too_large" };
  if (!sample.trim()) return { status: "empty" };
  const lower = sample.toLowerCase();
  return { status: "checked", groups: cases.map(c => {
    const phrases = c.required_text.map(text => ({text, found: lower.includes(text.toLowerCase())}));
    return { name: c.name, passed: phrases.every(p => p.found), phrases };
  }) };
}
