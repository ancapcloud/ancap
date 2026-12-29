import { expect, it } from "vitest";
import { GET } from "../../app/robots.txt/route";
import sitemap from "../../app/sitemap";

it("publishes the sitemap and limits AI crawlers to public pages", async () => {
  const body = await GET().text();
  const [, blocked, ai] = body.split("\n\n");
  for (const name of ["ClaudeBot", "GPTBot", "Google-Extended", "OAI-SearchBot", "PerplexityBot", "ChatGPT-User"]) {
    expect(ai).toContain("User-agent: " + name + "\n");
    expect(blocked).not.toContain("User-agent: " + name + "\n");
  }
  expect(ai).toContain("Allow: /\n");
  expect(ai.split("\n")).not.toContain("Disallow: /");
  expect(ai).toContain("Allow: /api/docs");
  expect(ai).toContain("Disallow: /dashboard/");
  expect(blocked).toContain("User-agent: CCBot");
  expect(blocked).toMatch(/Disallow: \/$/);
  expect(body).toContain("Sitemap: " + new URL("/sitemap.xml", sitemap()[0].url).href);
});
