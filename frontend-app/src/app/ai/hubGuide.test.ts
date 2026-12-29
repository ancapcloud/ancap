import { describe, expect, it } from "vitest";
import { hubGuide } from "./hubGuide";

describe("public AI onboarding guide", () => {
  it("provides unique guidance for all six paths in each supported language", () => {
    expect(Object.keys(hubGuide).sort()).toEqual(["de", "en", "ru", "uk", "zh-Hant"]);
    for (const guide of Object.values(hubGuide)) {
      expect(guide.descriptions).toHaveLength(6);
      expect(new Set(guide.descriptions).size).toBe(6);
      expect(guide.descriptions.every(text => text.length > 30)).toBe(true);
      expect(guide.heading.trim()).not.toBe("");
      expect(guide.checkBody.trim()).not.toBe("");
    }
  });
  it("does not describe receipts as proof of factual accuracy or compute as guaranteed income", () => {
    expect(hubGuide.en.checkBody).toContain("does not certify");
    expect(hubGuide.en.descriptions[5]).toContain("earnings are not guaranteed");
  });
});
