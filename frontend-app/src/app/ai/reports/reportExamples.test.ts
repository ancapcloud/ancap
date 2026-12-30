import { describe, expect, it } from "vitest";
import { reportExamples, reportSectionLabels } from "./reportExamples";

describe("business report editorial previews", () => {
  for (const language of ["en", "ru"] as const) {
    it(`keeps the existing report contract and all source references in ${language}`, () => {
      const cart = reportExamples["agency-cart-review"][language];
      const sales = reportExamples["agency-lead-review"][language];
      expect(Object.keys(cart.sections)).toEqual(["findings", "risks", "retest"]);
      expect(Object.keys(sales.sections)).toEqual(["ranking", "unknowns", "draft"]);
      for (const sample of [cart, sales]) {
        expect(sample.evidence.length).toBeGreaterThanOrEqual(20);
        expect(sample.evidence.length).toBeLessThanOrEqual(4000);
        const ids = sample.evidence.match(/\[[TL]\d+\]/g)!;
        expect(ids).toHaveLength(3);
        for (const [key, section] of Object.entries(sample.sections)) {
          expect(reportSectionLabels[language][key as keyof typeof reportSectionLabels.en]).toBeTruthy();
          expect(section.length).toBeGreaterThan(12);
          for (const id of section.match(/\[[TL]\d+\]/g) ?? []) expect(ids).toContain(id);
        }
        for (const id of ids) expect(Object.values(sample.sections).join(" ")).toContain(id);
      }
    });
  }
});
