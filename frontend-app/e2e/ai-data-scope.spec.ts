import { test, expect } from "@playwright/test";

test("restricted page modes remove external order forms and discard approval", async ({page, context, baseURL}) => {
  await context.addCookies([{ name: "ancap-lang", value: "en", url: baseURL! }]);
  await page.addInitScript(() => {
    localStorage.setItem("ancap-lang-v3", "en");
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  });
  const writes: string[] = [];
  const offer = { id: "alpha", model: "test-model", price_eur: "0.01", paid_available: true,
    checked_at: "2026-12-01T10:00:00Z", latency_ms: 52,
    per_request: { charge_acp: "1.00", racp_equivalent: "10.00", fee_acp: "0.10", provider_acp: "0.90" } };
  await page.route("**/v1/**", route => {
    const request = route.request(), path = new URL(request.url()).pathname;
    if (request.method() !== "GET") writes.push(path);
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
    if (path.endsWith("/keys/account")) return ok({ active: false, key_prefix: null });
    if (path.endsWith("/ai-models")) return ok([offer]);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    return ok([]);
  });
  await page.goto("/ai/models");
  const control = page.getByLabel("Data handling for marketplace orders");
  await expect(control).toHaveValue("public");
  await expect(page.getByText("Workflow · 2–5", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "My compute nodes" })).toBeVisible();
  await page.getByText("Ask this model", { exact: true }).click();
  await page.getByLabel("Your question").fill("Draft only");
  await page.locator("article").getByLabel(/Send this text/).check();
  await expect(page.getByRole("button", { name: /Reserve 1/ })).toBeEnabled();
  for (const scope of ["private", "local"]) {
    await control.selectOption(scope);
    await expect(page.locator("#model-data-scope")).toContainText("Private and Local model execution are not available here yet");
    await expect(page.getByText("Ask this model", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Workflow · 2–5", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "My compute nodes" })).toHaveCount(0);
    await expect(page.locator("#offers")).toHaveCount(0);
    await expect(page.locator("#recipes")).toHaveCount(0);
    await expect(page.locator("#buyer-key")).toHaveCount(0);
    await expect(page.locator("#local-claim-comparison")).toBeVisible();
    await expect(page.getByText("External ordering blocked", { exact: true })).toBeVisible();
  }
  await control.selectOption("public");
  await page.getByText("Ask this model", { exact: true }).click();
  await expect(page.getByLabel("Your question")).toHaveValue("");
  await expect(page.locator("article").getByLabel(/Send this text/)).not.toBeChecked();
  await expect(page.getByRole("button", { name: /Reserve 1/ })).toBeDisabled();
  expect(writes).toEqual([]);
});

for (const kind of ["single","workflow","recipe"]) for (const scope of ["private","local"]) {
  test("discarded "+kind+" checkout cannot execute after quote returns in "+scope, async ({page,context,baseURL})=>{
    await context.addCookies([{name:"ancap-lang",value:"en",url:baseURL!}]);
    await page.addInitScript(()=>{
      localStorage.setItem("ancap-lang-v3","en");
      localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
    });
    let quotes=0,executions=0;
    let release!:()=>void;
    const pending=new Promise<void>(resolve=>{release=resolve;});
    const offer={id:"alpha",model:"test-model",price_eur:"0.01",paid_available:true,
      checked_at:"2026-12-01T10:00:00Z",latency_ms:52,
      per_request:{charge_acp:"1.00",racp_equivalent:"10.00",fee_acp:"0.10",provider_acp:"0.90"}};
    await page.route("**/v1/**",async route=>{
      const req=route.request(),path=new URL(req.url()).pathname;
      const ok=(json:unknown)=>route.fulfill({json});
      if(path.endsWith("/users/me"))return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
      if(path.endsWith("/keys/account"))return ok({active:false,key_prefix:null});
      if(path.endsWith("/ai-models"))return ok([offer]);
      if(path.endsWith("/workflow-ops"))return ok({connections:[]});
      if(path.endsWith("/ai-models/market"))return ok([{id:"draft",publication:"pub",title:"Sample recipe",mode:"sequential",author:{paid:0,refunded:0,rating:null},author_eur:"0.01",providers:[],steps:2,available:true,total_acp:"3.00"}]);
      if(path.endsWith("/recipes/draft"))return ok({steps:[{instruction:"Draft",offer_id:"alpha"},{instruction:"Verify",offer_id:"alpha"}],offer_terms:[offer,offer].map(o=>({id:o.id,model:o.model,price_eur:o.price_eur})),total_acp:"3.00"});
      if(path.endsWith("/quotes")){
        quotes++;
        await pending;
        const ids=req.postDataJSON().offer_ids as string[];
        return ok({id:"quote",status:"current",estimate:{charge_acp:String(ids.length)},
          offer_terms:ids.map(id=>({id,model:offer.model,price_eur:offer.price_eur}))});
      }
      if(path.endsWith("/quote/execute")||path.endsWith("/quote/workflow")){executions++;return ok({});}
      return ok([]);
    });
    await page.goto("/ai/models");
    if(kind==="single"){
      await page.getByText("Ask this model",{exact:true}).click();
      await page.getByLabel("Your question").fill("Draft");
      await page.locator("article").getByLabel(/Send this text/).check();
      await page.getByRole("button",{name:/Reserve 1/}).click();
    }else if(kind==="workflow"){
      await page.getByText("Workflow · 2–5",{exact:true}).click();
      await page.getByLabel("Step 1").selectOption("alpha");
      await page.getByLabel("Step 2").selectOption("alpha");
      await page.getByLabel("Instruction 1").fill("Draft");
      await page.getByLabel("Instruction 2").fill("Verify");
      await page.getByLabel(/Forward the previous/).check();
      await page.getByRole("button",{name:"Reserve €0.02 · 2 ACP"}).click();
    }else{
      await page.getByText("Inspect steps",{exact:true}).click();
      page.once("dialog",dialog=>dialog.accept());
      await page.getByRole("button",{name:"Run once",exact:true}).click();
    }
    await expect.poll(()=>quotes).toBe(1);
    const control=page.getByLabel("Data handling for marketplace orders");
    await control.selectOption(scope);
    await expect(page.getByText("Ask this model",{exact:true})).toHaveCount(0);
    await expect(page.getByText("Workflow · 2–5",{exact:true})).toHaveCount(0);
    await expect(page.locator("#recipes")).toHaveCount(0);
    // Even returning to Public creates a new draft rather than reviving the old one.
    await control.selectOption("public");
    await expect(page.getByText("Ask this model",{exact:true})).toBeVisible();
    const response=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/quotes"));
    release();
    await (await response).finished();
    // Allow browser fetch continuations to run after the held response.
    await page.evaluate(()=>new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    expect(executions).toBe(0);
    await page.getByText("Ask this model",{exact:true}).click();
    await expect(page.getByLabel("Your question")).toHaveValue("");
    await expect(page.getByRole("button",{name:/Reserve 1/})).toBeDisabled();
  });
}
