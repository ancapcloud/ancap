import { test, expect } from "@playwright/test";

test("launch outline shows unassessed readiness without a fictional approval or score", async ({ request }) => {
  const response = await request.get("/sample-reports/token-launch-audit-pack");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("Assessment status");
  expect(html).toMatch(/text-amber-100[^>]*>Not assessed — evidence required</);
  expect(html).toContain("Illustrative outline only");
  expect(html).not.toContain("78 / 100");
  expect(html).not.toContain("Conditional go");
  expect(html.split("</head>")[0]).toContain("noindex");
});
