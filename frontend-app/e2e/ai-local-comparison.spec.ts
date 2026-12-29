import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

test("local comparison detects conflicts without a provider call or checkout", async ({page, context, baseURL}) => {
  await context.addCookies([{ name: "ancap-lang", value: "en", url: baseURL! }]);
  await page.addInitScript(() => {
    localStorage.setItem("ancap-lang-v3", "en");
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  });
  const calls: string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (req.method() !== "GET") calls.push(path);
    return route.fulfill({ json: [] });
  });
  await page.goto("/ai/models");
  const tool = page.locator("#local-claim-comparison");
  await tool.locator("summary").click();
  await tool.getByLabel("Required fields (comma-separated)").fill("price,delivery");
  await tool.getByLabel("Known source IDs (comma-separated)").fill("A,B");
  await expect(tool.getByLabel("Shared model prompt (English)")).toHaveValue(/Required fields: \["price","delivery"\]/);
  await expect(tool.getByLabel("Shared model prompt (English)")).toHaveValue(/Allowed source IDs: \["A","B"\]/);
  const answer = (value: string) => JSON.stringify([{field:"price",value,sources:["A","B"]},{field:"delivery",value:null,sources:[]}]);
  await tool.getByLabel("Answer 1 (JSON)").fill(answer("20"));
  await tool.getByLabel("Answer 2 (JSON)").fill(answer("200"));
  await tool.getByRole("button",{name:"Add answer"}).click();
  await tool.getByLabel("Answer 3 (JSON)").fill(answer("20"));
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByText("price · Conflict — needs review")).toBeVisible();
  await expect(tool.getByText("delivery · All unknown")).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent("download"),tool.getByRole("button",{name:"Download comparison JSON"}).click()]);
  expect(download.suggestedFilename()).toBe("ancap-local-comparison-v1.json");
  const stream=await download.createReadStream();
  const chunks:Buffer[]=[];
  for await (const chunk of stream!)chunks.push(Buffer.from(chunk));
  const report=JSON.parse(Buffer.concat(chunks).toString("utf8"));
  expect(report).toMatchObject({schema:"ancap.local-claim-comparison.v1",candidates:3,counts:{agreement:0,unknown:1,conflict:1},
    rows:[{field:"price",status:"conflict",answers:[{candidate:1,value:"20"},{candidate:2,value:"200"},{candidate:3,value:"20"}]}, {field:"delivery",status:"unknown"}]});
  await tool.getByLabel("Answer 2 (JSON)").fill("not JSON");
  await expect(tool.getByRole("button",{name:"Download comparison JSON"})).toHaveCount(0);
  await expect(tool.getByText("price · Conflict — needs review")).toHaveCount(0);
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByRole("alert")).toContainText("Answer 2: Answer is not strict JSON.");
  await tool.getByLabel("Answer 2 (JSON)").fill(answer("20"));
  await tool.getByRole("button",{name:"Check locally"}).click();
  await expect(tool.getByText("price · Agreement (unverified)")).toBeVisible();
  await tool.getByRole("button",{name:"Clear"}).click();
  await expect(tool.getByLabel("Answer 1 (JSON)")).toHaveValue("");
  await expect(tool.getByRole("status")).toHaveCount(0);
  await expect(tool.getByLabel("Shared model prompt (English)")).toHaveCount(0);
  expect(calls).toEqual([]);
});

test("offline CLI report shows measured coverage locally and clears invalid replacement", async ({page,context,baseURL}) => {
  await context.addCookies([{ name:"ancap-lang",value:"en",url:baseURL! }]);
  await page.addInitScript(() => {
    localStorage.setItem("ancap-lang-v3","en");
    localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
  });
  const calls:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET") calls.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({status:401,json:{}});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models");
  const tool=page.locator("#offline-acceptance-report");
  await tool.locator("summary").click();
  const file=tool.getByLabel("Open local report JSON");
  const fixture=readFileSync("e2e/fixtures/offline-acceptance-report.json");
  await file.setInputFiles({name:"report.json",mimeType:"application/json",buffer:fixture});
  const candidates=tool.getByTestId("benchmark-candidate");
  await expect(candidates).toHaveCount(2);
  await expect(candidates.nth(0)).toContainText("350 ms");
  await expect(candidates.nth(0)).toContainText("2.80 EUR");
  await expect(candidates.nth(1).locator("dt").filter({hasText:"Total recorded cost (Coverage 2/8)"}).locator("xpath=following-sibling::dd")).toHaveText("Unknown");
  await expect(candidates.nth(1)).toContainText("0.10 ACP");
  await expect(candidates.nth(1)).toContainText("shop-after: Failed");
  await expect(candidates.nth(1)).toContainText("creator-before: Missing");
  await file.setInputFiles({name:"invalid.json",mimeType:"application/json",buffer:Buffer.from("{}")});
  await expect(candidates).toHaveCount(0);
  await expect(tool.getByRole("alert")).toBeVisible();
  await tool.getByRole("button",{name:"Clear report"}).click();
  await expect(tool.getByRole("alert")).toHaveCount(0);
  expect(calls).toEqual([]);
});
