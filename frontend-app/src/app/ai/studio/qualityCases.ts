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
