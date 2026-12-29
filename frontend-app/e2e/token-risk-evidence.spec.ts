import { test, expect } from "@playwright/test";

test("both token report samples show unassessed risk, not a fictional safety score", async ({ request }) => {
  for (const slug of ["token-risk-report", "token-risk-report-pro"]) {
    const response = await request.get(`/sample-reports/${slug}`);
    expect(response.status()).toBe(200);
    const html = await response.text();
    expect(html).toContain("Assessment status");
    expect(html).toMatch(/text-amber-100[^>]*>Not assessed — evidence required</);
    expect(html).toContain("fictional editorial sample");
    expect(html).not.toContain("71 / 100");
    expect(html).not.toContain("62 / 100");
  }
});
