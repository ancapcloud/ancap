// Foreground only. Neither text nor results are sent to the coordinator.
export const textModes = {Eco: 2000, Balanced: 8000, Maximum: 20000};

export function localStats(input: string, mode: keyof typeof textModes) {
  const sample = input.slice(0, textModes[mode]).trim();
  const words = sample ? sample.toLowerCase().split(/\s+/) : [];
  return {words: words.length, unique: new Set(words).size, truncated: input.length > textModes[mode]};
}
