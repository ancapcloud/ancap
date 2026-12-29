import { describe, expect, it } from "vitest";
import { editorialSamples, getEditorialSample, SAMPLE_DISCLAIMER } from "./workflowSamples";
import { servicePriceParts } from "./servicePrice";
import { getFallbackWorkflowTemplate } from "./workflowStore";

const SLUGS = [
  "token-risk-report",
  "token-listing-pack",
  "crypto-campaign-builder",
  "exchange-listing-submission-pack",
  "token-risk-report-pro",
];

describe("editorial workflow samples", () => {
  it.each(SLUGS)("publishes a full fictional sample for %s", (slug) => {
    const sample = getEditorialSample(slug);
    const workflow = getFallbackWorkflowTemplate(slug);
    expect(sample).toBeTruthy();
    expect(workflow).toBeTruthy();
    expect(sample!.sections.length).toBeGreaterThanOrEqual(3);
    for (const section of sample!.sections) {
      expect(section.body.length).toBeGreaterThan(40);
    }
    expect(SAMPLE_DISCLAIMER).toMatch(/fictional editorial sample/);
    expect(SAMPLE_DISCLAIMER).not.toMatch(/guaranteed listing|APY|audit opinion issued/i);
  });

  it("shows EUR, ACP settlement, and marked rACP equivalent", () => {
    const workflow = getFallbackWorkflowTemplate("token-risk-report")!;
    const parts = servicePriceParts(workflow);
    expect(parts.eur).toBe("€3.27");
    expect(parts.acp).toBe("327.00 ACP");
    expect(parts.racp).toContain("rACP equiv.");
  });

  it("keeps all five starter samples", () => {
    expect(Object.keys(editorialSamples).sort()).toEqual([...SLUGS].sort());
  });
});

describe("token evidence checklist samples", () => {
  it.each(["token-risk-report", "token-risk-report-pro"])("does not imply an assessed risk for %s", (slug) => {
    const sample = getEditorialSample(slug)!;
    const workflow = getFallbackWorkflowTemplate(slug)!;
    expect(sample.score).toBe("Not assessed — evidence required");
    expect(sample.summary).toContain("Fictional");
    expect(workflow.description).toMatch(/not independently verif/);
    expect(workflow.preview_items).not.toContain("Pro risk score");
  });
});
