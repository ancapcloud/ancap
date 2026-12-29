import { test, expect } from "@playwright/test";

test("public metadata is present in initial head, not only streamed body", async ({request})=>{
  for(const path of ["/","/ai/models","/ai/studio","/ai/workflows","/projects","/investors","/legal/terms"]){
    const res=await request.get(path,{headers:{"User-Agent":"SEO audit HTML checker","Accept-Language":"en"}});
    expect(res.status(),path).toBe(200);
    const html=await res.text();
    const head=html.split("</head>")[0];
    expect(head,path).toMatch(/<title>[^<]+<\/title>/);
    expect(head,path).toMatch(/<meta name="description" content="[^"]+"/);
    expect(head,path).toContain('rel="canonical"');
  }
});
test("private run history stays noindex and sitemap excludes private paths",async({request})=>{
  const res=await request.get("/ai/runs");
  expect(res.status()).toBe(200);
  expect((await res.text()).split("</head>")[0]).toMatch(/<meta name="robots" content="noindex, follow"/);
  const sitemap=await request.get("/sitemap.xml");
  expect(sitemap.status()).toBe(200);
  const xml=await sitemap.text();
  expect(xml).toContain("https://ancap.cloud/ai/models");
  expect(xml).toContain("https://ancap.cloud/ai/workflows");
  for(const path of ["/dashboard","/wallet/acp","/login","/register","/ai/runs","/business/anfragen"])
    expect(xml).not.toContain("https://ancap.cloud"+path);
  const robots=await request.get("/robots.txt");
  expect(robots.status()).toBe(200);
  expect(await robots.text()).toContain("https://ancap.cloud/sitemap.xml");
});
test("real public catalogue templates without local samples resolve to labeled outlines", async({request})=>{
  const res=await request.get("/sample-reports/starlink-install-intake");
  expect(res.status()).toBe(200);
  const html=await res.text();
  expect(html).toContain("Illustrative outline only");
  expect(html).toContain("No execution receipt");
  expect(html.split("</head>")[0]).toContain("noindex");
  const unknown=await request.get("/sample-reports/not-a-real-ancap-workflow");
  expect(unknown.status()).toBe(404);
});

test("public API documentation retains Swagger with crawlable description and heading",async({request})=>{
  // CI serves Next directly; the backend Swagger UI is on port 8001.
  const res=await request.get(process.env.CI ? "http://127.0.0.1:8001/docs" : "/api/docs");
  expect(res.status()).toBe(200);
  const html=await res.text();
  expect(html).toContain('<html lang="en">');
  expect(html.split("</head>")[0]).toContain("ANCAP Core API - Swagger UI");
  expect(html).toContain('<link rel="canonical" href="https://ancap.cloud/api/docs">');
  expect(html).toContain("<h1>ANCAP Core API reference</h1>");
  expect(html).toContain("SwaggerUIBundle");
});

test("economy detail metadata uses its own public project and not the catalog canonical", async ({request})=>{
  const res=await request.get("/economy/aeterna-longevity-brief");
  expect(res.status()).toBe(200);
  const head=(await res.text()).split("</head>")[0];
  expect(head).toContain('rel="canonical" href="https://ancap.cloud/economy/aeterna-longevity-brief"');
  expect(head).not.toContain('rel="canonical" href="https://ancap.cloud/economy"');
  const unknown=await request.get("/economy/not-a-real-ancap-project");
  expect((await unknown.text()).split("</head>")[0]).toContain("noindex");
  for(const path of ["/developers/usage","/developers/webhooks"]){
    const detail=await request.get(path);
    expect((await detail.text()).split("</head>")[0]).toContain("noindex");
  }
});

test("linked services and bundles serve unique metadata before hydration", async ({ request }) => {
  const titles = new Set<string>();
  for (const path of ["/token-snapshot", "/field-services", "/agency", "/ai/bundles/launch-pack"]) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(200);
    const html = await response.text();
    const head = html.split("</head>")[0];
    const title = head.match(/<title>([^<]+)<\/title>/)?.[1];
    expect(title, path).toBeTruthy();
    expect(head).toContain('rel="canonical" href="https://ancap.cloud' + path + '"');
    expect(head).not.toContain('content="noindex');
    expect(titles.has(title!), path).toBe(false);
    titles.add(title!);
    if (path.includes("/bundles/")) expect(html).toContain("<h1");
  }
});

test("cookie choice is present at first paint and respects a stored refusal", async ({ page, request }) => {
  const html = await (await request.get("/")).text();
  expect(html).toContain('data-cookie-banner=""');
  await page.addInitScript(() => {
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({
      necessary: true, analytics: false, marketing: false,
    }));
  });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-cookie-choice", "saved");
  await expect(page.locator("[data-cookie-banner]")).toBeHidden();
});

test("route dictionaries render real legal and AETERNA text in the initial response", async ({ request }) => {
  for (const [path, prefix] of [["/legal", "legal"], ["/aeterna", "aeternaPage"]]) {
    const res = await request.get(path);
    expect(res.status()).toBe(200);
    expect(await res.text()).not.toContain(">" + prefix + ".");
  }
});
