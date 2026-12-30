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

test("business report landing is discoverable while recovery URLs remain private", async ({request})=>{
  const headers={"User-Agent":"SEO audit HTML checker","Accept-Language":"en","Cookie":"ancap-lang=en"};
  const landing=await request.get("/ai/reports",{headers});
  expect(landing.status()).toBe(200);
  const html=await landing.text(), head=html.split("</head>")[0];
  expect(head).toContain("<title>AI checkout reviews and sales lead assessments | ANCAP</title>");
  expect(head).toContain('rel="canonical" href="https://ancap.cloud/ai/reports"');
  expect(head).not.toContain('content="noindex');
  expect(html).toContain("Checkout quality review");
  expect(html).toContain("Sales lead assessment");
  expect(html).toContain("ANCAP does not search for contacts or send emails");
  const workflows=await request.get("/ai/workflows",{headers});
  expect(await workflows.text()).toContain('href="/ai/reports"');
  const xml=await (await request.get("/sitemap.xml")).text();
  expect(xml).toContain("<loc>https://ancap.cloud/ai/reports</loc>");
  expect(xml).not.toContain("https://ancap.cloud/ai/reports/");
  expect(xml).not.toContain("https://ancap.cloud/ai/reports?");
  const id="b21354ec-667f-418c-92b8-d2b627cbc446";
  for(const path of ["/ai/reports?run="+id,"/ai/reports?run=","/ai/reports/history"]){
    const res=await request.get(path,{headers});
    expect(res.status()).toBe(200);
    const privateHead=(await res.text()).split("</head>")[0];
    expect(privateHead,path).toContain('<meta name="robots" content="noindex, follow"');
    expect(privateHead,path).not.toContain(id);
    expect(privateHead,path).not.toContain('rel="canonical"');
  }
});

test("mail and commerce action pages use generic noindex initial metadata without hiding Pay landing", async ({request})=>{
  const headers={"User-Agent":"SEO audit HTML checker","Accept-Language":"en","Cookie":"ancap-lang=en"};
  const code="seo-metadata-fixture-no-real-link";
  const routes=[
    ["/mail/connect","Connect a mail account"],
    ["/pay/create","Create a payment link"],
    ["/pay/"+code,"Payment link checkout"],
    ["/invoices","Create an invoice"],
    ["/merchant","Merchant dashboard"],
  ];
  for(const [path,title] of routes){
    const res=await request.get(path,{headers});
    expect(res.status(),path).toBe(200);
    const head=(await res.text()).split("</head>")[0];
    expect(head,path).toContain("<title>"+title+" | ANCAP</title>");
    expect(head,path).toContain('<meta name="robots" content="noindex, follow"');
    expect(head,path).not.toContain('rel="canonical"');
    expect(head,path).not.toContain(code);
  }
  const landing=await request.get("/pay",{headers});
  expect(landing.status()).toBe(200);
  const publicHtml=await landing.text();
  expect(publicHtml.split("</head>")[0]).toContain("ANCAP Pay | Payment links and invoices");
  expect(publicHtml.split("</head>")[0]).not.toContain('content="noindex');
  expect(publicHtml).toContain('href="/pay/create"');
  const xml=await (await request.get("/sitemap.xml")).text();
  for(const [path] of routes) expect(xml).not.toContain("<loc>https://ancap.cloud"+path+"</loc>");
  expect(xml).not.toContain("<loc>https://ancap.cloud/pay/");
});

test("noindex action pages remain navigable and guest checkout does not submit", async ({page,context,baseURL})=>{
  await context.addCookies([{name:"ancap-lang",value:"en",url:baseURL!}]);
  await page.addInitScript(()=>{
    localStorage.setItem("ancap-lang-v3","en");
    localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
  });
  const writes:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET") writes.push(path);
    if(path.endsWith("/mail/accounts/defaults")) return route.fulfill({json:{
      title:"Mail connection",subtitle:"Connect Any Provider Account",protocol:"IMAP / SMTP",
      imap_host:"mail.example.test",imap_port:993,smtp_host:"mail.example.test",smtp_port:587,
      imap_use_ssl:true,smtp_use_tls:true,smtp_use_ssl:false,
    }});
    return route.fulfill({status:401,json:{detail:"Not authenticated"}});
  });
  await page.goto("/mail/connect");
  await expect(page.getByRole("heading",{name:"Choose connection"})).toBeVisible();
  await page.getByRole("button",{name:/IMAP \/ SMTP/}).click();
  await expect(page.getByRole("heading",{name:"IMAP Setup"})).toBeVisible();
  // Do not fill or submit any connection form, even with synthetic credentials.
  await page.goto("/pay/create");
  await expect(page.getByText("Sign in to create payment links.")).toBeVisible();
  await page.goto("/pay/seo-metadata-fixture-no-real-link");
  await expect(page.getByText("Sign in to pay with ACP credits.")).toBeVisible();
  await page.goto("/invoices");
  await expect(page.getByRole("link",{name:"Log in to create invoices"})).toBeVisible();
  await page.goto("/merchant");
  await expect(page.getByRole("link",{name:"Log in to open merchant dashboard"})).toBeVisible();
  expect(writes).toEqual([]);
});
