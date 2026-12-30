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

// Compare two previews under the same ordered criteria, without treating any
// missing/invalid sample as evidence. Duplicate names/phrases stay positional.
type Transition = "gained" | "lost" | "stillFound" | "stillMissing";
type TransitionCounts = Record<Transition, number>;
type ComparedGroup = {
  name: string;
  beforePassed: boolean;
  afterPassed: boolean;
  transition: Transition;
  phrases: { text: string; transition: Transition }[];
};
export type QualityComparison =
  | { status: "unavailable" }
  | { status: "checked"; groups: ComparedGroup[]; groupCounts: TransitionCounts; phraseCounts: TransitionCounts };

function transition(before: boolean, after: boolean): Transition {
  return before ? after ? "stillFound" : "lost" : after ? "gained" : "stillMissing";
}
function emptyCounts(): TransitionCounts {
  return { gained: 0, lost: 0, stillFound: 0, stillMissing: 0 };
}

export function compareQualityPreviews(before: QualityPreview, after: QualityPreview): QualityComparison {
  if (before.status !== "checked" || after.status !== "checked" || !before.groups.length ||
      before.groups.length !== after.groups.length) return { status: "unavailable" };
  const groupCounts = emptyCounts(), phraseCounts = emptyCounts();
  const groups: ComparedGroup[] = [];
  for (const [index, original] of before.groups.entries()) {
    const revised = after.groups[index];
    // Ensure the two previews really used the same criteria and order.
    if (original.name !== revised.name || !original.phrases.length ||
        original.phrases.length !== revised.phrases.length ||
        original.phrases.some((phrase, i) => phrase.text !== revised.phrases[i].text))
      return { status: "unavailable" };
    const groupTransition = transition(original.passed, revised.passed);
    groupCounts[groupTransition]++;
    const phrases = original.phrases.map((phrase, i) => {
      const phraseTransition = transition(phrase.found, revised.phrases[i].found);
      phraseCounts[phraseTransition]++;
      return { text: phrase.text, transition: phraseTransition };
    });
    groups.push({ name: original.name, beforePassed: original.passed, afterPassed: revised.passed,
      transition: groupTransition, phrases });
  }
  return { status: "checked", groups, groupCounts, phraseCounts };
}
