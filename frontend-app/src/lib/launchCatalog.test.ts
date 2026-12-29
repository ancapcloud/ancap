import { describe, expect, it } from "vitest";
import { getFallbackWorkflowTemplate } from "./workflowStore";

describe("launch and exchange listing catalog evidence boundaries", () => {
  it("does not advertise a numerical launch score or independent approval", () => {
    const template = getFallbackWorkflowTemplate("token-launch-audit-pack")!;
    expect(template.preview_items).toContain("Launch assessment status");
    expect(template.preview_items).not.toContain("Launch readiness score");
    expect(template.description).toContain("not an independent audit");
    expect(template.description).toContain("launch approval");
  });

  it("makes clear the exchange draft is not a submission or eligibility check", () => {
    const template = getFallbackWorkflowTemplate("exchange-listing-submission-pack")!;
    expect(template.summary).toContain("source-labeled");
    expect(template.description).toContain("Does not verify eligibility");
    expect(template.description).toContain("submit an application");
  });
});
