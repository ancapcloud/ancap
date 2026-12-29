import { test, expect } from "@playwright/test";


test("guest tools provide distinct crawlable guidance without sending prompts", async ({ request }) => {
  const cases = [
    ["free-ai-chat", "How to ask a useful AI question", "Latency describes how long one request takes"],
    ["ai-translator", "How to translate a short text accurately", "La démonstration Atlas aura lieu le 14 mai."],
    ["ai-email-generator", "How to draft a business email", "Subject: Short product demo next Tuesday"],
    ["ai-summary", "How to turn notes into decisions and next steps", "Alex will share the test plan on Friday."],
  ] as const;
  for (const [slug, heading, sample] of cases) {
    const response = await request.get("/tools/" + slug);
    expect(response.status(), slug).toBe(200);
    const html = await response.text();
    const main = html.split("<main")[1]?.split("</main>")[0] ?? "";
    expect(main, slug).toContain(heading);
    expect(main, slug).toContain(sample);
    expect(main, slug).toContain("Editorial example, not a live AI result:");
    expect(main, slug).toContain('href="/proof-center"');
    expect(html.split("</head>")[0]).toContain('rel="canonical" href="https://ancap.cloud/tools/' + slug + '"');
    for (const [otherSlug, otherHeading] of cases) {
      if (otherSlug !== slug) expect(main, slug).not.toContain(otherHeading);
    }
  }
  expect((await request.get("/tools/not-a-real-tool")).status()).toBe(404);
});
