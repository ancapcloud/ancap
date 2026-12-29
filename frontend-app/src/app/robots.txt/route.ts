const restricted = [
  "Amazonbot", "Applebot-Extended", "Bytespider", "CCBot", "Diffbot",
  "omgili", "anthropic-ai", "Claude-Web", "cohere-ai", "MistralAI-Training",
  "meta-externalagent", "GoogleOther", "Baiduspider", "PetalBot", "AwarioSmartBot",
  "AwarioRssBot", "Google-CloudVertexBot", "QualifiedBot", "Cotoyogi", "ICC-Crawler",
  "atlassian-bot", "FishBot", "BorderxBot", "NavuBot", "SemrushBot-SWA", "WARDBot",
  "magpie-crawler", "KimiBot", "CitibotSiteCrawler",
];

export const dynamic = "force-static";

export function GET() {
  const base = process.env.NEXT_PUBLIC_SITE_URL || "https://ancap.cloud";
  const publicRules = ["Allow: /", "Allow: /api/docs", "Allow: /api/redoc", "Disallow: /api/", "Disallow: /internal/", "Disallow: /dashboard/", "Disallow: /admin/"];
  // Keep the existing default content signal and give the named bots their own group.
  return new Response([
    "User-agent: *",
    "Content-Signal: search=yes,ai-train=no,use=reference",
    ...publicRules, "",
    ...restricted.map(name => "User-agent: " + name),
    "Disallow: /", "",
    ...["GPTBot", "ClaudeBot", "Google-Extended", "OAI-SearchBot", "PerplexityBot", "ChatGPT-User"]
      .map(name => "User-agent: " + name),
    ...publicRules, "",
    "Sitemap: " + new URL("/sitemap.xml", base).href, "",
  ].join("\n"), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
