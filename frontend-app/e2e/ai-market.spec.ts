import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";

test.beforeEach(async ({ page, context, baseURL }, info) => {
  const lang = info.title.startsWith("Russian") ? "ru" : "en";
  await context.addCookies([{ name: "ancap-lang", value: lang, url: baseURL! }]);
  await page.addInitScript(language => {
    localStorage.setItem("ancap-lang-v3", language);
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  }, lang);
});

const offer = {
  id: "listing", model: "test-model", price_eur: "0.13",
  checked_at: "2026-12-01T10:00:00Z", latency_ms: 52,
  per_request: { charge_acp: "13.00", racp_equivalent: "130.00", fee_acp: "1.30", provider_acp: "11.70" },
};
const reportConfigured = {status:"configured",reason:"configuration_present",live_verified:false};
const accountKey = {
  active: false, key_prefix: null, created_at: null, last_used_at: null,
  requests: 0, successful_requests: 0, failed_requests: 0,
};

for (const action of ["accept", "dispute"]) {
  test("paid request and " + action, async ({ page }) => {
    let status = "";
    const quoteId = "b21354ec-667f-418c-92b8-d2b627cbc446";
    const order = () => ({ status, quote_id: quoteId, charge_acp: "13.00", model: "test-model",
      created_at: "2026-12-01T10:00:00Z", due_at: status === "review" ? "2026-12-03T10:00:00Z" : null, answer: "A private answer" });
    await page.route("**/v1/**", route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const ok = (json: unknown) => route.fulfill({ json });
      if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
      if (path.endsWith("/keys/account")) return ok(accountKey);
      if (path.endsWith("/ai-models")) return ok([{ ...offer, paid_available: true }]);
      if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
      if (path.endsWith("/ai-providers")) return ok([]);
      if (path.endsWith("/compute/orders")) return ok({items:[{id:"compute-test",operation:"stats",status:"paid",counts:{words:7}}]});
      if (path.endsWith("/orders")) return ok(status ? [order()] : []);
      if (path.endsWith("/quotes")) return ok({ id: quoteId, status: "current", estimate: offer.per_request, offer_terms:[{id:offer.id,model:offer.model,price_eur:offer.price_eur}] });
      if (path.endsWith("/"+quoteId+"/execute")) {
        expect(request.postDataJSON()).toEqual({ offer_id: "listing", confirmed_acp: "13.00",
          prompt: "My question", confirm_external_review_48h: true,compute_order_id:action==="accept"?"compute-test":undefined });
        status = "review";
        return ok(order());
      }
      if (path.endsWith("/"+quoteId+"/decision")) {
        expect(request.postDataJSON().action).toBe(action);
        status = action === "accept" ? "paid" : "disputed";
        return ok(order());
      }
      return ok({ items: [] });
    });
    await page.goto("/ai/models");
    await page.getByText("Ask this model", { exact: true }).click();
    await page.getByLabel("Your question").fill("My question");
    if(action==="accept"){
      await page.locator("article").getByRole("button",{name:/Attach verified/}).click();
      await page.locator("article").getByLabel("Attach verified Compute result").selectOption("compute-test");
      await expect(page.locator("article")).toContainText('"words":7');
    }
    const consent = page.locator("article").getByLabel(/Send this text/);
    const reserve = page.getByRole("button", { name: /Reserve 13/ });
    await expect(reserve).toBeDisabled();
    await consent.check();
    await expect(reserve).toBeEnabled();
    await page.getByLabel("Your question").fill("Edited question");
    await expect(consent).not.toBeChecked();
    await expect(reserve).toBeDisabled();
    await page.getByLabel("Your question").fill("My question");
    await expect(consent).not.toBeChecked();
    await consent.check();
    if (action === "accept") {
      await page.locator("article").getByLabel("Attach verified Compute result").selectOption("");
      await expect(consent).not.toBeChecked();
      await expect(reserve).toBeDisabled();
      await page.locator("article").getByLabel("Attach verified Compute result").selectOption("compute-test");
      await expect(consent).not.toBeChecked();
      await consent.check();
    }
    await reserve.click();
    await expect(page.getByText("A private answer")).toBeVisible();
    if (action === "accept") {
      await page.getByRole("button", { name: /Accept and pay/ }).click();
      await expect(page.locator("#orders")).toContainText("· Paid");
    } else {
      await page.locator("#orders summary").click();
      await page.getByLabel("Reason for dispute").fill("Incorrect answer");
      await page.getByRole("button", { name: "Dispute", exact: true }).click();
      await expect(page.locator("#orders")).toContainText("· In dispute");
    }
  });
}

test("uncertain acceptance stays locked until an exact owner read confirms the order", async ({page}) => {
  const id="b21354ec-667f-418c-92b8-d2b627cbc446", other="b21354ec-667f-418c-92b8-d2b627cbc447";
  const order={quote_id:id,status:"review",charge_acp:"13.00",model:"Test model",
    created_at:"2026-12-30T10:00:00Z",due_at:"2027-01-01T10:00:00Z",answer:"Private result"};
  let decisions=0, reads=0, release:()=>void=()=>{};
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let checked:unknown={...order,quote_id:other}, responseStatus=200;
  await page.route("**/v1/**",async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/ai-models/orders")) return route.fulfill({json:[order]}); // intentionally stale
    if(path.endsWith("/ai-models/orders/"+id+"/decision")){
      decisions++;
      expect(req.postDataJSON()).toEqual({action:"accept"});
      return route.fulfill({status:503,json:{detail:"response lost"}});
    }
    if(path.endsWith("/ai-models/orders/"+id)){
      if(++reads===1) await gate;
      return route.fulfill({status:responseStatus,json:checked});
    }
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models");
  const orders=page.locator("#orders"), accept=orders.getByRole("button",{name:"Accept and pay · 13.00 ACP",exact:true});
  await expect(accept).toBeEnabled();
  await orders.getByText("Dispute",{exact:true}).first().click();
  await orders.getByLabel("Reason for dispute").fill("Incorrect answer");
  await accept.click();
  await expect.poll(()=>reads).toBe(1);
  await expect(accept).toBeDisabled();
  await expect(orders.getByRole("button",{name:"Dispute",exact:true})).toBeDisabled();
  await orders.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(accept).toBeDisabled();
  release();
  await expect(orders.getByText("Decision not confirmed. Check this exact order before proceeding.",{exact:true})).toBeVisible();
  await expect(orders.getByRole("button",{name:/Repeat the same/})).toHaveCount(0);
  responseStatus=404; checked={detail:"Order not found"};
  await orders.getByRole("button",{name:"Check order status",exact:true}).click();
  await expect.poll(()=>reads).toBe(2);
  await expect(orders.getByText("Decision not confirmed. Check this exact order before proceeding.",{exact:true})).toBeVisible();
  await expect(accept).toBeDisabled();
  responseStatus=200; checked={...order,status:"paid",due_at:null};
  await orders.getByRole("button",{name:"Check order status",exact:true}).click();
  await expect(orders.getByText("Test model · 13.00 ACP · Paid",{exact:true})).toBeVisible();
  await orders.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(orders.getByText("Test model · 13.00 ACP · Paid",{exact:true})).toBeVisible();
  await expect(accept).toHaveCount(0);
  expect(reads).toBe(3);
  expect(decisions).toBe(1);
});

test("uncertain dispute permits only explicitly repeating the same verified review decision", async ({page}) => {
  const id="b21354ec-667f-418c-92b8-d2b627cbc448";
  const order={quote_id:id,status:"review",charge_acp:"1.00",model:"Test model",
    created_at:"2026-12-30T10:00:00Z",due_at:"2027-01-01T10:00:00Z",answer:"Private result"};
  const bodies:unknown[]=[]; let reads=0;
  let checked:unknown={...order,answer:"Different answer"};
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/ai-models/orders")) return route.fulfill({json:[order]});
    if(path.endsWith("/ai-models/orders/"+id+"/decision")){
      bodies.push(req.postDataJSON());
      // An HTTP success with the wrong identity is not a confirmation.
      return route.fulfill({json:bodies.length===1 ? {...order,quote_id:"b21354ec-667f-418c-92b8-d2b627cbc447",status:"disputed",due_at:null} : {...order,status:"disputed",due_at:null}});
    }
    if(path.endsWith("/ai-models/orders/"+id)){reads++;return route.fulfill({json:checked});}
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models");
  const orders=page.locator("#orders");
  await orders.locator("summary").click();
  await orders.getByLabel("Reason for dispute").fill("Original dispute reason");
  await orders.getByRole("button",{name:"Dispute",exact:true}).click();
  await expect(orders.getByText("Decision not confirmed. Check this exact order before proceeding.",{exact:true})).toBeVisible();
  await expect(orders.getByRole("button",{name:"Repeat the same dispute",exact:true})).toHaveCount(0);
  checked=order;
  await orders.getByRole("button",{name:"Check order status",exact:true}).click();
  await expect(orders.getByText("The same order is still awaiting review. Only the original decision may be repeated explicitly.",{exact:true})).toBeVisible();
  await expect(orders.getByRole("button",{name:/Accept and pay/})).toBeDisabled();
  await expect(orders.getByRole("button",{name:"Dispute",exact:true})).toBeDisabled();
  await expect(orders.getByLabel("Reason for dispute")).toBeDisabled();
  await expect(orders.getByRole("button",{name:/Repeat the same acceptance/})).toHaveCount(0);
  expect(bodies).toEqual([{action:"dispute",reason:"Original dispute reason"}]);
  await orders.getByRole("button",{name:"Repeat the same dispute",exact:true}).click();
  await expect(orders.getByText("Test model · 1.00 ACP · In dispute",{exact:true})).toBeVisible();
  expect(bodies).toEqual([{action:"dispute",reason:"Original dispute reason"},{action:"dispute",reason:"Original dispute reason"}]);
  expect(reads).toBe(2);
});

for (const mismatch of ["model", "price", "missing", "id"]) test("single model requires fresh consent after a quote mismatch " + mismatch, async ({page}) => {
  let quotes=0, executions=0;
  const term={id:offer.id,model:offer.model,price_eur:offer.price_eur};
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
    if(path.endsWith("/keys/account")) return ok(accountKey);
    if(path.endsWith("/ai-models")) return ok([{...offer,paid_available:true}]);
    if(path.endsWith("/workflow-ops")) return ok({connections:[]});
    if(path.endsWith("/quotes")) {
      quotes++;
      const changed=mismatch==="model"?[{...term,model:"other"}]:mismatch==="price"?[{...term,price_eur:"0.12"}]:
        mismatch==="id"?[{...term,id:"other"}]:undefined;
      return ok({id:"quote",status:"current",estimate:offer.per_request,offer_terms:quotes===1?changed:[term]});
    }
    if(path.endsWith("/quote/execute")){
      executions++;
      // A lost response after submission must not enable an automatic retry.
      return route.fulfill({status:503,json:{detail:"Unavailable"}});
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Ask this model",{exact:true}).click();
  await page.getByLabel("Your question").fill("Draft");
  const consent=page.locator("article").getByLabel(/Send this text/);
  const reserve=page.getByRole("button",{name:/Reserve 13/});
  await consent.check();
  await reserve.click();
  await expect(page.getByRole("alert").filter({hasText:"No order was submitted."})).toBeVisible();
  expect(quotes).toBe(1);
  expect(executions).toBe(0);
  await expect(consent).not.toBeChecked();
  await expect(reserve).toBeDisabled();
  await consent.check();
  await reserve.click();
  await expect(page.getByRole("alert").filter({hasText:"Check your orders before retrying."})).toBeVisible();
  expect(quotes).toBe(2);
  expect(executions).toBe(1);
  await expect(reserve).toBeDisabled();
  await consent.check();
  await expect(reserve).toBeDisabled();
});

for(const bundled of ["","coder","stats"]) test("workflow confirms the total and named fallback before submission "+bundled, async ({ page }) => {
  let submitted = false;
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    if (path.endsWith("/ai-models")) return ok(["alpha","beta","gamma"].map(id => ({...offer,id,paid_available:true})));
    if (path.endsWith("/quotes")) {
      expect(request.postDataJSON().offer_ids).toEqual(["alpha","gamma"]);
      return ok({ id:"quote",status:"current",estimate:{charge_acp:"26.00"},offer_terms:["alpha","gamma"].map(id=>({id,model:offer.model,price_eur:offer.price_eur})) });
    }
    if(path.endsWith("/recipes/sample"))return ok({id:"sample",price_eur:"0.01",author_id:"author",steps:[{offer_id:"alpha",fallback_id:"beta",instruction:"Draft"},{offer_id:"gamma",fallback_id:null,instruction:"Edit"}]});
    if(path.endsWith("/compute/match"))return ok({node_id:"first",backup_id:"second",charge_acp:"2.00"});
    if (path.endsWith("/quote/workflow")) {
      expect(request.postDataJSON()).toEqual({ confirmed_acp:bundled?"29":"26.00",confirm_external_review_48h:true,
        ...(bundled?{recipe_id:"sample",compute:{operation:bundled,node_id:"first",backup_id:"second",charge_acp:"2.00",consent_public:true}}:{}),
        steps:[{offer_id:"alpha",fallback_id:"beta",instruction:"Draft"},{offer_id:"gamma",fallback_id:null,instruction:"Edit"}] });
      submitted=true;
      return ok({quote_id:"quote",status:"reserved"});
    }
    if (path.endsWith("/orders") && submitted) return ok([{quote_id:"quote",model:"Workflow",status:"review",
      executed_offers:["beta","gamma"],created_at:"2026-12-01T10:00:00Z",answer:"Final",charge_acp:"26.00"}]);
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  await page.getByLabel("Step execution").selectOption("synthesis");
  await expect(page.getByText(/Add a third step/)).toBeVisible();
  await page.getByLabel("Step execution").selectOption("parallel");
  await expect(page.getByText(/Send each provider/)).toBeVisible();
  await page.getByLabel("Step execution").selectOption("sequential");
  await page.getByLabel("Step 1").selectOption("alpha");
  await page.getByLabel("Step 2").selectOption("gamma");
  await page.getByLabel("Backup").first().selectOption("beta");
  await page.getByLabel("Instruction 1").fill("Draft");
  await page.getByLabel("Instruction 2").fill("Edit");
  if(bundled){
    await page.getByLabel("Recipe ID").fill("sample");
    await page.getByText("Load by ID").click();
    await expect(page.getByText(/Author · author/)).toBeVisible();
    await expect(page.getByLabel("Instruction 1")).toBeDisabled();
    await page.getByLabel("Final processing").selectOption(bundled);
    await page.getByText("Find compute nodes").click();
    await page.getByLabel(/Send the public AI answer/).check();
  }
  const submit=page.getByRole("button",{name:bundled?"Reserve €0.29 · 29 ACP":"Reserve €0.26 · 26 ACP"});
  await expect(submit).toBeDisabled();
  await page.getByLabel(/Forward the previous/).check();
  await submit.click();
  await expect(page.locator("#orders")).toContainText("beta → gamma");
});

for (const mismatch of ["price", "model", "missing", "order"]) test("workflow rejects changed quote terms before executing " + mismatch, async ({ page }) => {
  let quotes = 0;
  let executions = 0;
  const terms = ["alpha","beta"].map(id => ({ id, model:offer.model, price_eur:offer.price_eur }));
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
    if(path.endsWith("/keys/account")) return ok(accountKey);
    if(path.endsWith("/workflow-ops")) return ok({connections:[]});
    if(path.endsWith("/ai-models")) return ok(terms.map(term=>({...offer,...term,paid_available:true})));
    if(path.endsWith("/quotes")) {
      quotes++;
      const changed = mismatch === "price" ? [{...terms[0],price_eur:"0.12"},{...terms[1],price_eur:"0.14"}]
        : mismatch === "model" ? [{...terms[0],model:"different-model"},terms[1]]
        : mismatch === "order" ? [...terms].reverse() : undefined;
      return ok({id:"quote",status:"current",estimate:{charge_acp:"26.00"},offer_terms:changed});
    }
    if(path.endsWith("/quote/workflow")) { executions++; return ok({}); }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  await page.getByLabel("Step 1").selectOption("alpha");
  await page.getByLabel("Step 2").selectOption("beta");
  await page.getByLabel("Instruction 1").fill("Draft");
  await page.getByLabel("Instruction 2").fill("Verify");
  const consent = page.getByLabel(/Forward the previous/);
  const reserve = page.getByRole("button",{name:"Reserve €0.26 · 26 ACP"});
  await consent.check();
  await reserve.click();
  await expect(page.getByRole("alert").filter({hasText:"No order was submitted."})).toBeVisible();
  await expect(consent).not.toBeChecked();
  await expect(reserve).toBeDisabled();
  expect(quotes).toBe(1);
  expect(executions).toBe(0);
});

test("compute seller grants one job and buyer confirms public input",async ({page})=>{
  let price:string|null=null,paid=false;
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"node@example.test",display_name:"Node owner"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/compute/nodes"))return ok([{id:"mine",name:"Desktop",enabled:true,online:true,verified_jobs:0,estimated_acp:"0.00",trading_enabled:true,price_eur:price,latency_ms:450,valid_until:"2099-01-01T10:00:00Z"}]);
    if(path.endsWith("/compute/network"))return ok({online:4,idle:2,cpu_threads:8,gpus:1,free_ram_mb:8192,queued:2,running:1,offers:{count:2},min_eur:{count:"0.02"},my_paid:5,my_repeats:3,my_repeat_acp:"78",my_repeat_workflows:1,my_unclassified:0});
    if(path.endsWith("/mine/offer")){
      if(req.postDataJSON().price_eur)expect(req.postDataJSON().floor_eur).toBe("0.02");
      price=req.postDataJSON().price_eur;
      return route.fulfill({status:204});
    }
    if(path.endsWith("/compute/trials"))return ok({id:"trial",status:"running"});
    if(path.endsWith("/compute/trials/trial"))return ok({id:"trial",status:"verified",result:18});
    if(path.endsWith("/compute/match")){
      expect(new URL(req.url()).searchParams.get("policy")).toBe("reliability");
      return ok({node_id:"other",price_eur:"0.02",charge_acp:"2.00",latency_ms:300,reliability:80,completed:6,refunded:1});
    }
    if(path.endsWith("/compute/orders")){
      if(req.method()==="POST"){
        expect(req.postDataJSON()).toMatchObject({node_id:"other",confirmed_acp:"2.00",public_text:"One one",consent_public:true});
        paid=true;
        return ok({});
      }
      return ok({enabled:true,items:paid?[{id:"receipt",status:"paid",counts:{one:2}}]:[]});
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByRole("heading", { name: "My compute nodes" }).click();
  await expect(page.getByText("Repeat runs · 3 · 78 ACP")).toBeVisible();
  await page.getByLabel(/Load-based floor/).fill("0.02");
  await page.getByLabel("Price in EUR · fee 5%").fill("0.04");
  page.once("dialog", dialog=>dialog.accept());
  await page.getByRole("button",{name:"Offer one job"}).click();
  await page.getByRole("button",{name:/Withdraw offer/}).click();
  await expect(page.getByRole("button",{name:"Offer one job"})).toBeVisible();
  await page.getByLabel("Priority").selectOption("reliability");
  await page.getByRole("button",{name:"Find node"}).click();
  await expect(page.getByText("Reliability · 80% · 6/7")).toBeVisible();
  await page.getByLabel("Public word count").fill("One one");
  await page.getByLabel(/I agree to send public text/).check();
  await page.getByRole("button",{name:"Reserve 2.00 ACP"}).click();
  await page.getByText("Paid · receipt").click();
  await expect(page.getByText("one · 2")).toBeVisible();
  await page.getByRole("button",{name:"Run two-node AI test"}).click();
  await expect(page.getByText("Verified · ReLU · 18")).toBeVisible({timeout:15000});
});

test("node owner can register, review telemetry and revoke", async ({page})=>{
  let registered=false, enabled=true;
  await page.route("**/v1/**",route=>{
    const path=new URL(route.request().url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"node@example.test",display_name:"Node owner"});
    if(path.endsWith("/keys/account")) return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/compute/nodes/node")){enabled=false;return route.fulfill({status:204});}
    if(path.endsWith("/compute/jobs"))return ok({id:"sample-test",status:"queued",attempts:0});
    if(path.endsWith("/compute/jobs/sample-test"))return ok({id:"sample-test",status:"verified",attempts:1});
    if(path.endsWith("/compute/node-consent") || path.endsWith("/compute/node-consent/withdraw")){
      if(route.request().method()==="POST" && path.endsWith("/withdraw")) return ok({accepted:false,withdrawn_at:"2099-01-01T00:00:00Z"});
      if(route.request().method()==="POST") return ok({accepted:true,terms_version:"2026-12-24"});
      return ok({accepted:false,terms_version:"2026-12-24",terms_url:"/legal/terms"});
    }
    if(path.endsWith("/compute/nodes")){
      if(route.request().method()==="POST"){registered=true;return ok({id:"node",token:"one-time-secret"});}
      return ok(registered?[{id:"node",name:"Desktop",enabled,online:true,verified_jobs:1,estimated_acp:"0.95",
        metrics:{cpu_count:8,cpu_percent:12,gpu_percent:null,ram_total_mb:4096,ram_used_mb:512}}]:[]);
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByRole("heading", { name: "My compute nodes" }).click();
  await expect(page.getByRole("button",{name:"Register",exact:true})).toBeDisabled();
  await page.getByLabel("The node joins the unified ANCAP system.").check();
  await page.getByLabel("ANCAP may use spare capacity of this node within my ceiling.").check();
  await page.getByLabel("ACP is paid only for completed useful work. Income is not guaranteed.").check();
  await page.getByLabel("Internet models need source, license, safety checks, and my consent for that model class.").check();
  await page.getByLabel("I can pause the node and set a ceiling.").check();
  await page.getByLabel("Reassembly uses only nodes whose owners still consented.").check();
  await page.getByRole("button",{name:"Record consent"}).click();
  await expect(page.getByText("Consent recorded. You can register a node.")).toBeVisible();
  await page.getByLabel("Node name").fill("Desktop");
  await page.getByRole("button",{name:"Register",exact:true}).click();
  await expect(page.getByText(/ANCAP_NODE_TOKEN/)).toHaveCount(0);
  await expect(page.getByText(/one-time-secret/)).toHaveCount(0);
  await expect(page.getByText(/token stays only on this computer/)).toBeVisible();
  await page.getByRole("button",{name:"Hide",exact:true}).click();
  await expect(page.getByText(/token stays only on this computer/)).toHaveCount(0);
  await expect(page.getByText("GPU · No signal")).toBeVisible();
  await expect(page.getByText(/Estimated reward · 0.95 ACP/)).toBeVisible();
  await page.getByRole("button",{name:"Queue public sample"}).click();
  await expect(page.getByText("Queued · sample-test · 0/3")).toBeVisible();
  await expect(page.getByText("Verified · sample-test · 1/3")).toBeVisible({timeout:15000});
  page.once("dialog", dialog=>dialog.accept());
  await page.getByRole("button",{name:"Revoke access"}).click();
  await expect(page.getByText("Desktop · Revoked")).toBeVisible();
});

test("workflow order records planned and actual steps without inferring missing responses or payments", async ({page}) => {
  const a="b21354ec-667f-418c-92b8-d2b627cbc446", b="b21354ec-667f-418c-92b8-d2b627cbc447", c="b21354ec-667f-418c-92b8-d2b627cbc448";
  const writes:string[]=[];
  let status="refunded";
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET")writes.push(path);
    if(path.endsWith("/users/me"))return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/ai-models/orders"))return route.fulfill({json:[{
      quote_id:"order",status,model:"Primary → Planned second",mode:"synthesis",charge_acp:"39.00",
      created_at:"2026-12-30T10:00:00Z",answer:null,executed_offers:[],
      step_receipts:[
        {position:1,planned_offer_id:a,planned_model:"Primary",recorded_offer_id:null,recorded_model:null},
        {position:2,planned_offer_id:b,planned_model:"Planned second",recorded_offer_id:c,recorded_model:"Backup model",seller:"PRIVATE SELLER"},
        {position:3,planned_offer_id:c,planned_model:"Synthesis model",recorded_offer_id:null,recorded_model:null},
      ],
    }]});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models");
  const orders=page.locator("#orders"), steps=orders.getByRole("region",{name:"Workflow step record"});
  await expect(steps.getByText("Step 3 · Synthesis",{exact:true})).toBeVisible();
  await expect(steps.getByText("No response recorded",{exact:true})).toHaveCount(2);
  await expect(steps.getByText("Recorded response from: Backup model · "+c,{exact:true})).toBeVisible();
  await expect(steps.getByText("Planned offer: Planned second · "+b,{exact:true})).toBeVisible();
  await expect(steps.getByText("PRIVATE SELLER",{exact:false})).toHaveCount(0);
  await expect(orders.getByText("Workflow · 39.00 ACP · Refunded",{exact:true})).toBeVisible();
  await expect(orders.getByText("Primary → Planned second",{exact:false})).toHaveCount(0);
  await expect(orders.getByRole("button",{name:/Accept and pay/})).toHaveCount(0);
  status="reserved";
  await orders.getByRole("button",{name:"Refresh"}).click();
  await expect(orders.getByText("Workflow · 39.00 ACP · Processing",{exact:true})).toBeVisible();
  await expect(steps.getByText("Recorded response from: Backup model · "+c,{exact:true})).toBeVisible();
  expect(writes).toEqual([]);
});

test("private order notice links to acceptance", async ({ page }) => {
  await page.route("**/v1/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ json: { id: "buyer", email: "buyer@example.test", display_name: "Buyer" } });
    if (path.endsWith("/notifications")) return route.fulfill({ json: [{
      id: "notice", type: "ai_order_review", payload: { quote_id: "quote" },
      priority: "normal", is_read: false, created_at: "2026-12-01T10:00:00Z",
    }] });
    return route.fulfill({ json: [] });
  });
  await page.goto("/notifications");
  await expect(page.getByText("Awaiting review", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: /Open orders · quote/ })).toHaveAttribute("href", "/ai/models#orders");
});

test("private notice opens an older exact AI order without submitting or accepting it", async ({ page }) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const recent = "b21354ec-667f-418c-92b8-d2b627cbc447";
  const order = { quote_id:id,status:"review",charge_acp:"1.00",model:"Archived model",
    created_at:"2026-12-01T10:00:00Z",due_at:"2026-12-03T10:00:00Z",
    receipt:null,mode:"sequential",answer:"The earlier order result",step_receipts:[] };
  const writes:string[] = [], reads:string[] = [];
  let reply: unknown = order, status = 200;
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if(req.method() !== "GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/notifications")) return route.fulfill({json:[{
      id:"notice",type:"ai_order_review",payload:{quote_id:id,url:"https://example.test/untrusted"},
      priority:"normal",is_read:false,created_at:"2026-12-01T10:00:00Z",
    }]});
    if(path.endsWith("/ai-models/orders")) {
      reads.push(path);
      return route.fulfill({json:Array.from({length:11}, (_,i) => ({
        ...order,quote_id:recent.slice(0,-2)+String(i).padStart(2,"0"),answer:"Recent order"
      }))});
    }
    if(path.endsWith("/ai-models/orders/"+id)) {
      reads.push(path);
      return route.fulfill({status,json:reply});
    }
    return route.fulfill({json:[]});
  });
  await page.goto("/notifications");
  const link=page.getByRole("link",{name:"Open orders · "+id});
  await expect(link).toHaveAttribute("href","/ai/orders/"+id);
  await link.click();
  await expect(page.getByRole("heading",{name:"AI order",exact:true})).toBeVisible();
  await expect(page.getByText("The earlier order result",{exact:true})).toBeVisible();
  await expect(page.getByText("Order amount: 1.00 ACP",{exact:true})).toBeVisible();
  await expect(page.getByText("Archived model · Awaiting review",{exact:true})).toBeVisible();
  await expect(page.locator("meta[name=robots]")).toHaveAttribute("content",/noindex/);
  await expect(page.getByRole("button",{name:/Accept and pay|Dispute|Reserve/})).toHaveCount(0);
  expect(reads).toHaveLength(1);
  expect(reads[0]).toMatch(new RegExp("/v1/ai-models/orders/"+id+"$"));
  // Reject a successful HTTP response referring to another order, and clear the old answer.
  reply = {...order,quote_id:recent,answer:"Other order answer"};
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This order is unavailable");
  await expect(page.getByText("The earlier order result",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Other order answer",{exact:true})).toHaveCount(0);
  // An ownership denial has exactly the same unavailable state.
  status = 404; reply = {detail:"Order not found"};
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This order is unavailable");
  status = 200; reply = order;
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByText("The earlier order result",{exact:true})).toBeVisible();
  expect(writes).toEqual([]);
});

test("private AI order exports exact stored answer bytes only after SHA-256 matches", async ({page}) => {
  const id="b21354ec-667f-418c-92b8-d2b627cbc446";
  const answer=" \r\nПривет 👋 中文\n ";
  const hash=createHash("sha256").update(answer,"utf8").digest("hex");
  const order={quote_id:id,status:"paid",charge_acp:"1.00",model:"Private model",
    created_at:"2026-12-01T10:00:00Z",due_at:null,receipt:null,mode:"sequential",
    answer,answer_sha256:hash,step_receipts:[]};
  let reply: unknown=order;
  const writes:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/ai-models/orders/"+id)) return route.fulfill({json:reply});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/orders/"+id);
  await expect(page.getByText("Saved answer matches SHA-256.",{exact:true})).toBeVisible();
  const textButton=page.getByRole("button",{name:"Download exact answer (.txt)",exact:true});
  const recordButton=page.getByRole("button",{name:"Download hash record (.json)",exact:true});
  const [file]=await Promise.all([page.waitForEvent("download"),textButton.click()]);
  expect(file.suggestedFilename()).toBe("ancap-answer-"+hash+".txt");
  const bytes=await readFile((await file.path())!);
  expect(bytes.equals(Buffer.from(answer,"utf8"))).toBe(true);
  const [record]=await Promise.all([page.waitForEvent("download"),recordButton.click()]);
  const json=JSON.parse(await readFile((await record.path())!,"utf8"));
  expect(json.answer).toEqual({filename:file.suggestedFilename(),encoding:"UTF-8",sha256:hash});
  expect(createHash("sha256").update(bytes).digest("hex")).toBe(json.answer.sha256);
  expect(json.independent_attestation).toBe(false);
  expect(JSON.stringify(json)).not.toContain(id);
  expect(json).not.toHaveProperty("charge_acp");
  reply={...order,answer:"Edited result"};
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("A matching answer hash is unavailable.");
  await expect(textButton).toHaveCount(0);
  await expect(recordButton).toHaveCount(0);
  reply={...order,answer_sha256:null};
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByText("A matching answer hash is unavailable. The answer cannot be exported as verified.",{exact:true})).toBeVisible();
  await expect(textButton).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("private AI order discards a late result on sign-out", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const order = {quote_id:id,status:"paid",charge_acp:"1.00",model:"Private model",
    created_at:"2026-12-01T10:00:00Z",due_at:null,receipt:null,mode:"sequential",
    answer:"Private initial answer",step_receipts:[]};
  let count=0, release:()=>void=()=>{};
  const gate=new Promise<void>(resolve=>{release=resolve;});
  let signedIn=true;
  const writes:string[]=[];
  await page.route("**/v1/**",async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(path.endsWith("/auth/logout")) {signedIn=false; return route.fulfill({json:{}});}
    if(req.method()!=="GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill(signedIn
      ? {json:{id:"buyer",email:"buyer@example.test"}}
      : {status:401,json:{}});
    if(path.endsWith("/ai-models/orders/"+id)){
      if(++count===1) return route.fulfill({json:order});
      await gate;
      await route.fulfill({json:{...order,answer:"Late private answer"}}).catch(()=>{});
      return;
    }
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/orders/"+id);
  await expect(page.getByText("Private initial answer",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect.poll(()=>count).toBe(2);
  await page.getByRole("button",{name:"Logout",exact:true}).click();
  await expect(page.getByRole("link",{name:"Sign in to view this order"})).toBeVisible();
  release();
  await expect(page.getByText("Private initial answer",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Late private answer",{exact:true})).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("private AI order links require sign-in and reject invalid identifiers", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const reads:string[]=[];
  await page.route("**/v1/**",route=>{
    const path=new URL(route.request().url()).pathname;
    if(path.endsWith("/users/me")) return route.fulfill({status:401,json:{}});
    if(path.includes("/ai-models/orders")) reads.push(path);
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/orders/"+id);
  await expect(page.getByRole("link",{name:"Sign in to view this order"})).toHaveAttribute("href","/login?next="+encodeURIComponent("/ai/orders/"+id));
  await page.goto("/ai/orders/invalid");
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("Invalid order link.");
  expect(reads).toEqual([]);
});

test("Russian catalog can recover from a temporary API failure", async ({page}) => {
  await page.route("**/v1/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (url.pathname.endsWith("/ai-models")) return route.fulfill({json:[offer]});
    return route.fulfill({json:{items:[]}});
  });
  await page.route("**/v1/ai-models?**", route => route.fulfill({status:503, json:{}}), {times:1});
  await page.goto("/ai/models");
  await expect(page.locator("main [role=alert]")).toBeVisible();
  await page.getByRole("button", {name:"Обновить", exact:true}).click();
  await expect(page.locator("main article")).toContainText("130.00 rACP");
});

test("guest sees estimates and can page through the mobile catalog", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.route("**/v1/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (url.pathname.endsWith("/ai-models")) {
      const offset = Number(url.searchParams.get("offset"));
      return route.fulfill({ json: Array.from({length: 13 - offset}, (_, i) =>
        ({...offer, id: String(i + offset), model: "Model " + (i + offset), paid_available: true})) });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/ai/models");
  await expect(page.getByText("11.70 ACP").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to list a model" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to order" }).first()).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(12);
  const firstCard = await page.locator("main article").first().boundingBox();
  const comparison = await page.getByText("Local answer comparison · free").boundingBox();
  expect(firstCard && comparison && firstCard.y < comparison.y).toBeTruthy();
  await page.getByRole("button", {name: "Next", exact: true}).click();
  await expect(page.getByRole("heading", { name: "Model 12" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});


test("catalog sorts and filters before paging through all published offers", async ({page}) => {
  const fixtures = Array.from({length: 15}, (_, i) => ({
    ...offer, id: String(i), model: "Catalog model " + i,
    price_eur: String((i + 1) / 100), latency_ms: 100 - i,
    runtime: i >= 13 ? "local" : "hosted",
    checked_at: new Date(Date.UTC(2026, 11, 1, 0, i)).toISOString(),
  }));
  let modelPosts = 0;
  let delayFirstHosted = true;
  let releaseHosted!: () => void;
  const heldHosted = new Promise<void>(resolve => { releaseHosted = resolve; });
  let hostedStarted!: () => void;
  const firstHosted = new Promise<void>(resolve => { hostedStarted = resolve; });
  await page.route("**/v1/**", async route => {
    const req = route.request(), url = new URL(req.url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({status:401, json:{}});
    if (url.pathname.includes("/ai-models") && req.method() !== "GET") modelPosts++;
    if (url.pathname.endsWith("/ai-models")) {
      const runtime = url.searchParams.get("runtime");
      const sort = url.searchParams.get("sort");
      const offset = Number(url.searchParams.get("offset"));
      const limit = Number(url.searchParams.get("limit"));
      if (runtime === "hosted" && delayFirstHosted) {
        delayFirstHosted = false;
        hostedStarted();
        await heldHosted;
      }
      const rows = fixtures.filter(row => runtime === "all" || row.runtime === runtime)
        .sort((a,b) => sort === "latency" ? a.latency_ms - b.latency_ms :
          sort === "freshness" ? Date.parse(b.checked_at) - Date.parse(a.checked_at) :
          Number(a.price_eur) - Number(b.price_eur));
      return route.fulfill({json:rows.slice(offset, offset + limit)});
    }
    return route.fulfill({json:{items:[]}});
  });
  const cards = page.locator("#catalog article h3");
  const runtime = page.getByLabel("Runtime", {exact:true});
  const sort = page.getByLabel("Sort", {exact:true});
  await page.goto("/ai/models");
  await expect(cards).toHaveCount(12);
  await expect(cards.first()).toHaveText("Catalog model 0");
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await expect(cards).toHaveCount(3);
  await expect(cards.first()).toHaveText("Catalog model 12");
  await sort.selectOption("latency");
  await expect(cards).toHaveCount(12);
  await expect(cards.first()).toHaveText("Catalog model 14");
  await expect(cards.last()).toHaveText("Catalog model 3");
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await expect(cards).toHaveCount(3);
  await expect(cards.first()).toHaveText("Catalog model 2");
  await runtime.selectOption("local");
  await expect(cards).toHaveText(["Catalog model 14","Catalog model 13"]);
  await expect(page.getByRole("button",{name:"Next",exact:true})).toHaveCount(0);
  await runtime.selectOption("hosted");
  await firstHosted;
  await expect(cards).toHaveCount(0);
  await runtime.selectOption("local");
  releaseHosted();
  await expect(cards).toHaveText(["Catalog model 14","Catalog model 13"]);
  await sort.selectOption("freshness");
  await expect(cards).toHaveText(["Catalog model 14","Catalog model 13"]);
  fixtures.splice(13);
  await page.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(page.getByText("No published models match this runtime.")).toBeVisible();
  await expect(cards).toHaveCount(0);
  await runtime.selectOption("all");
  await expect(cards).toHaveCount(12);
  await expect(cards.first()).toHaveText("Catalog model 12");
  expect(modelPosts).toBe(0);
});


test("public model search is explicit, global and cleared in restricted scopes", async ({page}) => {
  const fixtures=Array.from({length:15},(_,i)=>({...offer,id:String(i),model:i>=13?`Qwen %_/ ${i}`:`Other ${i}`,runtime:i===14?"local":"hosted"}));
  const queries:{q:string|null;offset:number;runtime:string|null;sort:string|null}[]=[];
  let posts=0, release!:()=>void, started!:()=>void;
  const held=new Promise<void>(resolve=>{release=resolve;});
  const first=new Promise<void>(resolve=>{started=resolve;});
  await page.route("**/v1/**",async route=>{
    const req=route.request(), url=new URL(req.url());
    if(url.pathname.endsWith("/users/me"))return route.fulfill({status:401,json:{}});
    if(req.method()!=="GET" && url.pathname.includes("/ai-models"))posts++;
    if(url.pathname.endsWith("/ai-models")){
      const q=url.searchParams.get("q"),offset=Number(url.searchParams.get("offset")),runtime=url.searchParams.get("runtime"),sort=url.searchParams.get("sort");
      queries.push({q,offset,runtime,sort});
      if(q==="held search"){started();await held;}
      const rows=fixtures.filter(row=>(runtime==="all"||row.runtime===runtime)&&(!q||row.model.toLowerCase().includes(q.toLowerCase())));
      if(sort==="freshness")rows.reverse();
      return route.fulfill({json:rows.slice(offset,offset+Number(url.searchParams.get("limit")))});
    }
    return route.fulfill({json:{items:[]}});
  });
  const cards=page.locator("#catalog article h3"),input=page.getByLabel("Public model name",{exact:true}),search=page.getByRole("button",{name:"Search models",exact:true});
  const scope=page.getByLabel("Data handling for marketplace orders");
  await page.goto("/ai/models");
  await expect(cards).toHaveCount(12);
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await expect(cards).toHaveCount(3);
  const before=queries.length;
  await input.fill("  QwEn %_/  ");
  await expect(cards).toHaveCount(3);
  expect(queries).toHaveLength(before);
  await search.click();
  await expect(cards).toHaveText(["Qwen %_/ 13","Qwen %_/ 14"]);
  expect(queries.at(-1)).toMatchObject({q:"QwEn %_/",offset:0,runtime:"all"});
  await page.getByLabel("Runtime",{exact:true}).selectOption("local");
  await expect(cards).toHaveText(["Qwen %_/ 14"]);
  await page.getByLabel("Sort",{exact:true}).selectOption("freshness");
  await expect.poll(()=>queries.at(-1)).toMatchObject({q:"QwEn %_/",offset:0,runtime:"local",sort:"freshness"});
  await input.fill("missing");
  await search.click();
  await expect(page.getByText("No published models match this search.")).toBeVisible();
  await input.fill("held search");
  await search.click();
  await first;
  const afterHeld=queries.length;
  await scope.selectOption("private");
  await expect(input).toHaveValue("");
  await expect(input).toBeDisabled();
  await expect(search).toBeDisabled();
  await expect(cards).toHaveText(["Qwen %_/ 14"]);
  release();
  await scope.selectOption("local");
  await expect(cards).toHaveText(["Qwen %_/ 14"]);
  await scope.selectOption("public");
  await expect(input).toHaveValue("");
  await expect(search).toBeDisabled();
  await expect(cards).toHaveText(["Qwen %_/ 14"]);
  expect(queries.at(-1)?.q).toBeNull();
  expect(queries.slice(afterHeld).every(query=>query.q===null)).toBe(true);
  await input.fill("Qwen");await search.click();
  await expect(page.getByText("Applied model name: Qwen",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Clear search",exact:true}).click();
  await expect(input).toHaveValue("");
  await expect(cards).toHaveText(["Qwen %_/ 14"]);
  expect(queries.at(-1)?.q).toBeNull();
  expect(posts).toBe(0);
});

test("compare public offer snapshots across pages without buying or refreshing them", async ({page}) => {
  await page.setViewportSize({width:375,height:812});
  let modelPosts=0;
  let changed=false;
  await page.route("**/v1/**", route => {
    const req=route.request(), url=new URL(req.url());
    if(url.pathname.endsWith("/users/me")) return route.fulfill({status:401,json:{}});
    if(url.pathname.includes("/ai-models") && req.method()!=="GET") modelPosts++;
    if(url.pathname.endsWith("/ai-models")) {
      const offset=Number(url.searchParams.get("offset"));
      const limit=Number(url.searchParams.get("limit"));
      const offers=Array.from({length:15},(_,i)=>({
        ...offer, id:String(i), model:"Comparison model "+i,
        price_eur:changed && i===0 ? "0.20" : "0.13",
        per_request:{...offer.per_request,charge_acp:changed && i===0?"20.00":"13.00"},
        runtime:i===12?"local":"hosted",
      }));
      return route.fulfill({json:offers.slice(offset,offset+limit)});
    }
    return route.fulfill({json:{items:[]}});
  });
  const result=page.locator("#offer-comparison");
  const snapshots=result.getByTestId("offer-snapshot");
  const cards=page.locator("#catalog article");
  const add= (i:number) => cards.nth(i).getByRole("button",{name:"Add to comparison",exact:true});
  await page.goto("/ai/models");
  await expect(cards).toHaveCount(12);
  for(let i=0;i<4;i++) await add(i).click();
  await expect(snapshots).toHaveCount(4);
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await expect(cards).toHaveCount(3);
  await add(0).click();
  await expect(snapshots).toHaveCount(5);
  await expect(snapshots.last()).toContainText("Comparison model 12");
  await expect(snapshots.last()).toContainText("Local node");
  await expect(add(1)).toBeDisabled();
  await expect(result).toContainText("not live prices, checkout quotes or quality scores");
  const scenario=result.locator("#team-cost-scenario");
  await scenario.getByLabel("Planned runs (1–100)").fill("3");
  await scenario.getByLabel("Optional budget (ACP)").fill("190");
  await expect(scenario.getByTestId("team-cost-total")).toHaveText("€1.95 · 195.00 ACP");
  await expect(scenario).toContainText("Budget shortfall");
  await expect(scenario.getByTestId("team-budget-difference")).toHaveText("5.00 ACP");
  await scenario.getByLabel("Planned runs (1–100)").fill("101");
  await expect(scenario.getByTestId("team-cost-total")).toHaveCount(0);
  await scenario.getByLabel("Planned runs (1–100)").fill("3");

  await page.getByRole("button",{name:"Previous",exact:true}).click();
  await expect(cards).toHaveCount(12);
  changed=true;
  await page.locator("#catalog").getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(cards.first()).toContainText("€0.20");
  await expect(snapshots.first()).toContainText("€0.13");
  await expect(snapshots.first()).toContainText("13.00 ACP");
  await expect(scenario.getByTestId("team-cost-total")).toHaveText("€1.95 · 195.00 ACP");
  await cards.first().getByRole("button",{name:"Remove from comparison",exact:true}).click();
  await expect(snapshots).toHaveCount(4);
  await add(0).click();
  await expect(snapshots.last()).toContainText("€0.20");
  await expect(snapshots.last()).toContainText("20.00 ACP");
  await expect(scenario.getByTestId("team-cost-total")).toHaveText("€2.16 · 216.00 ACP");
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await result.getByRole("button",{name:"Clear comparison",exact:true}).click();
  await expect(snapshots).toHaveCount(0);
  await expect(scenario).toHaveCount(0);
  await add(0).click();
  await expect(snapshots).toHaveCount(1);
  await page.reload();
  await expect(cards).toHaveCount(12);
  await expect(snapshots).toHaveCount(0);
  expect(modelPosts).toBe(0);
});

test("offers stay private until explicit publication and can be removed", async ({page}) => {
  let status = "";
  let allowed = false;
  let remaining = 0;
  const checks: unknown[] = [];
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "owner", display_name: "Seller", email: "seller@example.test" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [
      { id:"connection", name:"My connection", kind:"anthropic", credential_stored:true }
    ], runs:[], projects:[], automations:[] });
    if (path.endsWith("/ai-models")) return ok(status === "published" ? [offer] : []);
    if (path.endsWith("/ai-providers")) {
      if (request.method() === "POST") {
        expect(request.postDataJSON()).toEqual({ connection_id: "connection", price_eur: "0.13" });
        status = "pending";
      }
      return ok(status ? [{...offer, connection_id:"connection", status, paid_enabled:true, connection_model_matches:true,
        calls_left:remaining, paid_consent_at: allowed ? "2026-12-01T10:00:00Z" : null }] : []);
    }
    if (path.endsWith("/listing/budget")) {
      remaining = request.postDataJSON().calls;
      allowed = remaining > 0;
      return ok({});
    }
    if (path.endsWith("/listing/consent")) {
      allowed = request.postDataJSON().allow_one_call;
      return ok({});
    }
    if (path.endsWith("/listing/checks")) {
      checks.push(request.postDataJSON());
      status = request.postDataJSON().publish_on_success ? "published" : "verified";
      return ok({status});
    }
    if (path.endsWith("/listing") && request.method() === "DELETE") {
      status = "";
      return route.fulfill({status:204});
    }
    return ok({items:[]});
  });
  await page.goto("/ai/models");
  await page.getByLabel("Saved connection").selectOption("connection");
  await page.locator("form").filter({ has: page.getByLabel("Saved connection") }).getByLabel("EUR per request").fill("0.13");
  await page.getByRole("button", {name:"Create private offer", exact:true}).click();
  await page.getByRole("button", {name:"Check privately"}).click();
  await expect(page.getByText(/My connection · Verified privately/)).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(0);
  await page.getByRole("button", {name:"Check and publish for 24 hours"}).click();
  await expect(page.locator("main article")).toHaveCount(1);
  expect(checks).toEqual([false,true].map(publish_on_success => ({confirm_provider_call:true,publish_on_success})));
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name:"Allow one paid call"}).click();
  await page.getByRole("button", {name:"Revoke permission"}).click();
  await expect(page.getByRole("button", {name:"Allow one paid call"})).toBeVisible();
  expect(allowed).toBe(false);
  await page.getByLabel("Call limit").fill("7");
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name:"Allow calls"}).click();
  await expect(page.getByText("Remaining · 7")).toBeVisible();
  await page.getByRole("button", {name:"Revoke permission"}).click();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", {name:"Remove offer"}).click();
  await expect(page.getByLabel("Saved connection")).toBeVisible();
  await expect(page.locator("main article")).toHaveCount(0);
  await page.getByRole("link", {name:"+ Connect my AI"}).click();
  await expect(page).toHaveURL(/\/ai\/models#offers/);
  await expect(page.getByLabel("Anthropic API key")).toBeVisible();
});

test("buyer approves a local summary of a paid workflow",async ({page})=>{
  let status="";
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"node@example.test",display_name:"Node owner"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models/orders"))return ok([{quote_id:"source",status:"paid",answer:"Public draft",model:"AI",executed_offers:["a","b"],created_at:"2026-01-01"}]);
    if(path.endsWith("/compute/match"))return ok({node_id:"other",price_eur:"0.02",charge_acp:"2.00",latency_ms:300});
    if(path.endsWith("/receipt/accept")){status="paid";return ok({});}
    if(path.endsWith("/compute/orders")){
      if(req.method()==="POST"){
        expect(req.postDataJSON()).toMatchObject({operation:"qwen",workflow_id:"source",public_text:"Public draft",consent_public:true});
        status="review";
      }
      return ok({enabled:true,items:status?[{id:"receipt",status,answer:"Short summary",operation:"qwen",charge_acp:"2.00",device:"gpu",deadline:"2099-01-01"}]:[]});
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByRole("heading", { name: "My compute nodes" }).click();
  await page.locator('select[name=operation]').last().selectOption("qwen");
  await page.getByRole("button",{name:"Find node"}).click();
  await page.locator("select").filter({has:page.locator('option[value=source]')}).selectOption("source");
  await expect(page.locator("textarea[name=text]")).toHaveValue("Public draft");
  await page.getByLabel(/Send this public text/).check();
  await page.getByRole("button",{name:"Reserve 2.00 ACP"}).click();
  await page.locator("summary").filter({hasText:"receipt"}).click();
  await expect(page.getByText("gpu · Short summary")).toBeVisible();
  await page.getByRole("button",{name:/Accept.*2.00 ACP/}).click();
  await expect(page.getByText("Paid · receipt")).toBeVisible();
});

test("market quotes a bounded subscription, shows earnings and cancels",async({page})=>{
  let active=false,subscriptionId="",previewed=false;
  const terms=[{id:"a",model:"first",price_eur:"0.13"},{id:"b",model:"second",price_eur:"0.13"}];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models/market"))return ok([{id:"draft",publication:"pub",title:"Weekly notes",mode:"parallel",author:{paid:3,refunded:1,rating:75},author_eur:"0.01",providers:[],steps:2,available:true,total_acp:"99.00"}]);
    if(path.endsWith("/recipes/draft")){
      const result={steps:[{instruction:"First",offer_id:"a"},{instruction:"Second",offer_id:"b"}],offer_terms:previewed?terms:[],total_acp:previewed?"27.00":null};
      previewed=true;return ok(result);
    }
    if(path.endsWith("/earnings"))return ok({total_acp:"5.1",lines:[{role:"ai",acp:"5.1",payments:2}]});
    if(path.endsWith("/recipes/draft/subscriptions")){
      expect(req.postDataJSON()).toMatchObject({runs:2,interval_hours:168,per_run:"27.00",cap_acp:"54.00",publication:"pub",inspected_offer_terms:terms,confirm_external_review_48h:true});
      active=true;
      const body=req.postDataJSON();
      subscriptionId=body.request_id;
      return ok({id:subscriptionId,recipe_id:"draft",interval_hours:168,per_run:"27.00",cap_acp:"54.00",status:"active"});
    }
    if(subscriptionId&&path.endsWith("/subscriptions/"+subscriptionId)){expect(req.method()).toBe("DELETE");active=false;return ok({});}
    if(path.endsWith("/subscriptions"))return ok(active?[{id:subscriptionId,recipe_id:"draft",status:"active",remaining:2,used_acp:"0",cap_acp:"54",next_at:"2027-01-01"}]:[]);
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Inspect steps").click();
  await expect(page.getByRole("button",{name:"Subscribe, cap — ACP",exact:true})).toBeDisabled();
  expect(active).toBe(false);
  await page.getByText("Inspect steps").click();
  await page.getByLabel("Interval").selectOption("168");
  page.once("dialog",d=>d.accept());
  await page.getByText("Subscribe, cap 54.00 ACP").click();
  await page.getByText("My publications, subscriptions and earnings").click();
  await expect(page.getByText("Received · 5.10 ACP")).toBeVisible();
  await page.getByText("Cancel subscription").click();
  await expect(page.getByText("Cancel subscription")).toHaveCount(0);
  expect(active).toBe(false);
});

test("subscription polling reports automatic pauses and final queued run without a purchase",async({page})=>{
  let phase=0,reads=0,mutations=0;
  await page.clock.install();
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(req.method()!=="GET" && /\/ai-models\/(?:.*subscriptions|quotes|orders)/.test(path))mutations++;
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/subscriptions")){
      reads++;
      return ok([{id:"s1",recipe_id:"draft",status:phase?"paused":"active",remaining:1,
        used_acp:"27",cap_acp:"54",next_at:"2027-01-01",pause_reason:phase?"price":null},
        {id:"s2",recipe_id:"last-run",status:phase===2?"completed":"active",remaining:phase===2?0:1,
          used_acp:phase===2?"54":"27",cap_acp:"54",next_at:"2027-01-01"}]);
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("My publications, subscriptions and earnings").click();
  await expect(page.getByText("draft · Active")).toBeVisible();
  await expect(page.getByText("Order budget used / cap · 27.00 / 54.00 ACP")).toHaveCount(2);
  await expect(page.getByText(/Counts queued orders, not settled payments/)).toHaveCount(2);
  await expect(page.getByText("Cancel subscription")).toHaveCount(2);
  phase=1;
  await page.clock.fastForward(61_000);
  await expect(page.getByText("draft · Paused")).toBeVisible();
  await expect(page.getByText("Price changed",{exact:true})).toBeVisible();
  await expect(page.getByText("Cancel subscription")).toHaveCount(1);
  phase=2;
  await page.clock.fastForward(61_000);
  await expect(page.getByText("last-run · All runs scheduled")).toBeVisible();
  await expect(page.getByText("Cancel subscription")).toHaveCount(0);
  await expect(page.getByText("Order budget used / cap · 54.00 / 54.00 ACP")).toBeVisible();
  await expect(page.getByText("Remaining 0",{exact:true})).toBeVisible();
  expect(reads).toBeGreaterThanOrEqual(3);
  expect(mutations).toBe(0);
});

for (const stale of [false,true]) test("optimizer previews cheaper providers without executing calls" + (stale ? " with stale catalogue" : ""),async({page})=>{
  let spent=false;
  let comparisons=0;
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models"))return ok([{...offer,id:"original",paid_available:true}]);
    if(path.endsWith("/optimize")){
      comparisons++;
      expect(req.postDataJSON()).toEqual({offer_ids:["original","original"],priority:"price"});
      return ok({saving_acp:stale?"10":"8",initial_price_eur:stale?"0.28":"0.26",price_eur:"0.18",
        original_offers:[1,2].map(()=>({...offer,id:"original",price_eur:stale?"0.14":"0.13",paid:0,refunded:0,rating:null})),
        offers:[1,2].map(()=>({id:"reduced",price_eur:"0.09",latency_ms:25,model:offer.model,rating:90,paid:9,refunded:1,unexpected_private_field:"do-not-export"})),opaque:"do-not-export"});
    }
    if(req.method()==="POST")spent=true;
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  for(const n of [1,2])await page.getByLabel("Step "+n).selectOption("original");
  await page.getByLabel("Instruction 1").fill("Private draft not for export");
  await page.getByLabel("Selection priority").selectOption("price");
  await page.getByText("Compare same-model offers").click();
  await expect(page.getByText(stale?"Savings · 10 ACP":"Savings · 8 ACP")).toBeVisible();
  await expect(page.getByText(stale?"Model calls only · €0.28 → €0.18":"Model calls only · €0.26 → €0.18")).toBeVisible();
  await expect(page.getByText(/9\/1 paid \/ refunded/)).toHaveCount(2);
  await expect(page.getByText(/0\/0 paid \/ refunded/)).toHaveCount(2);
  await expect(page.getByText(/not model accuracy/)).toBeVisible();
  await expect(page.getByLabel("Step 1")).toHaveValue("original");
  const downloadPromise=page.waitForEvent("download");
  await page.getByRole("button",{name:"Download comparison evidence",exact:true}).click();
  const download=await downloadPromise;
  expect(download.suggestedFilename()).toBe("ancap-optimizer-comparison-v1.json");
  const raw=await readFile((await download.path())!,"utf8");
  const packet=JSON.parse(raw);
  expect(packet).toMatchObject({
    schema:"ancap.optimizer-comparison.v1",priority:"price",scope:"model_calls_only",
    catalog_comparison:stale?"observed_conflict":"no_observed_conflict",
    before_eur:stale?"0.28":"0.26",suggested_eur:"0.18",suggested_saving_acp:stale?"10":"8",
  });
  expect(Number.isFinite(Date.parse(packet.received_at_client_utc))).toBe(true);
  expect(packet.steps.map((s:{position:number})=>s.position)).toEqual([1,2]);
  expect(packet.steps[0].before).toMatchObject({offer_id:"original",paid_orders:0,refunded_orders:0,paid_order_rate_pct:null});
  expect(packet.steps[0].suggested).toEqual({offer_id:"reduced",model:offer.model,price_eur:"0.09",probe_latency_ms:25,paid_order_rate_pct:90,paid_orders:9,refunded_orders:1});
  expect(raw).not.toContain("Private draft");
  expect(raw).not.toContain("do-not-export");
  expect(packet.limitations).toHaveLength(4);
  expect(spent).toBe(false);
  if(stale){
    await expect(page.getByText("Offer price or model changed. Refresh the catalog and compare again.")).toBeVisible();
    await expect(page.getByText("Apply and clear backups")).toBeDisabled();
    expect(spent).toBe(false);
    expect(comparisons).toBe(1);
    return;
  }
  await page.getByText("Apply and clear backups").click();
  await expect(page.getByLabel("Step 1")).toHaveValue("reduced");
  await expect(page.getByText("Reserve €0.18 · 18 ACP")).toBeDisabled();
  expect(comparisons).toBe(2);
  expect(spent).toBe(false);
});


for(const unavailable of [false,true]) test("optimizer rechecks current capacity and terms before changing a draft"+(unavailable?" when unavailable":" when the recommendation changed"),async({page})=>{
  let comparisons=0;
  const purchaseRequests:string[]=[];
  const primary={...offer,id:"original",paid_available:true};
  const backup={...primary,id:"backup"};
  const evidence=(id:string,price_eur:string)=>({...offer,id,price_eur,paid:0,refunded:0,rating:null});
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models"))return ok([primary,backup]);
    if(path.endsWith("/optimize")){
      expect(req.postDataJSON()).toEqual({offer_ids:["original","original"],priority:"price"});
      comparisons++;
      if(comparisons===2&&unavailable)return route.fulfill({status:409,json:{detail:"Offer unavailable"}});
      const replacement=comparisons===2?"different-provider":"reduced";
      return ok({initial_price_eur:"0.26",price_eur:"0.18",saving_acp:"8",
        original_offers:[evidence("original","0.13"),evidence("original","0.13")],
        offers:[evidence(replacement,"0.09"),evidence(replacement,"0.09")]});
    }
    if(req.method()!=="GET")purchaseRequests.push(path);
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  for(const n of [1,2]) {
    await page.getByLabel("Step "+n).selectOption("original");
    await page.getByLabel("Instruction "+n).fill("Do not change instruction "+n);
  }
  const backupField=page.getByRole("combobox",{name:"Backup 1",exact:true});
  await backupField.selectOption("backup");
  await expect(backupField).toHaveValue("backup");
  await expect(page.getByLabel("Step 1")).toHaveValue("original");
  await expect(page.getByLabel("Step 2")).toHaveValue("original");
  await page.getByLabel("Selection priority").selectOption("price");
  const compare=page.getByRole("button",{name:"Compare same-model offers",exact:true});
  await compare.click();
  await expect(page.getByText("Savings · 8 ACP")).toBeVisible();
  await page.getByRole("button",{name:"Apply and clear backups",exact:true}).click();
  await expect(page.getByText("Comparison unavailable or inconsistent. No changes applied; refresh the catalogue and compare again.")).toBeVisible();
  expect(comparisons).toBe(2);
  await expect(page.getByLabel("Step 1")).toHaveValue("original");
  await expect(page.getByLabel("Step 2")).toHaveValue("original");
  await expect(backupField).toHaveValue("backup");
  await expect(page.getByLabel("Instruction 1")).toHaveValue("Do not change instruction 1");
  await expect(page.getByLabel("Instruction 2")).toHaveValue("Do not change instruction 2");
  await expect(page.getByRole("button",{name:"Apply and clear backups",exact:true})).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Download comparison evidence",exact:true})).toHaveCount(0);
  expect(purchaseRequests).toEqual([]);
  await compare.click();
  await expect(page.getByText("Savings · 8 ACP")).toBeVisible();
  await page.getByRole("button",{name:"Apply and clear backups",exact:true}).click();
  await expect(page.getByLabel("Step 1")).toHaveValue("reduced");
  await expect(page.getByLabel("Step 2")).toHaveValue("reduced");
  await expect(backupField).toHaveValue("");
  await expect(page.getByLabel("Instruction 1")).toHaveValue("Do not change instruction 1");
  expect(comparisons).toBe(4);
  expect(purchaseRequests).toEqual([]);
});

test("optimizer refuses a cheaper total that raises an individual step price",async({page})=>{
  const writes:string[]=[];
  let attempt=0;
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models"))return ok([{...offer,id:"original",paid_available:true}]);
    if(path.endsWith("/optimize")){
      attempt++;
      const evidence=(id:string,price_eur:string)=>({...offer,id,price_eur,paid:0,refunded:0,rating:null});
      return ok({initial_price_eur:"0.26",price_eur:attempt===1?"0.18":"0.16",saving_acp:attempt===1?"8":"10",
        original_offers:[evidence("original","0.13"),evidence("original","0.13")],
        offers:attempt===1?[evidence("lower","0.09"),evidence("lower","0.09")]:[evidence("higher","0.14"),evidence("cheap","0.02")]});
    }
    if(req.method()!=="GET")writes.push(path);
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  for(const n of [1,2])await page.getByLabel("Step "+n).selectOption("original");
  await page.getByRole("button",{name:"Compare same-model offers",exact:true}).click();
  await expect(page.getByText("Savings · 8 ACP")).toBeVisible();
  await page.getByRole("button",{name:"Compare same-model offers",exact:true}).click();
  await expect.poll(()=>attempt).toBe(2);
  await expect(page.getByRole("button",{name:"Compare same-model offers",exact:true})).toBeEnabled();
  await expect(page.getByText("Comparison unavailable or inconsistent. No changes applied; refresh the catalogue and compare again.")).toBeVisible();
  await expect(page.getByText("Apply and clear backups")).toHaveCount(0);
  await expect(page.getByText("Download comparison evidence")).toHaveCount(0);
  await expect(page.getByLabel("Step 1")).toHaveValue("original");
  await expect(page.getByLabel("Step 2")).toHaveValue("original");
  expect(writes).toEqual([]);
});

test("model team presets copy the task and require new approval without placing an order", async ({ page }) => {
  const purchaseRequests: string[] = [];
  const published: Array<{mode: string; steps: Array<{instruction: string}>}> = [];
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    if (path.endsWith("/ai-models")) {
      return ok([
        { ...offer, id: "alpha", model: "test-alpha", paid_available: true },
        { ...offer, id: "beta", model: "test-beta", paid_available: true },
        { ...offer, id: "gamma", model: "test-gamma", paid_available: true },
      ]);
    }
    if (request.method() === "POST" && path.endsWith("/ai-models/recipes")) {
      published.push(request.postDataJSON());
      return ok({ id: "mock-team-recipe" });
    }
    if (request.method() === "POST" && path.includes("/ai-models/quotes")) {
      purchaseRequests.push(path);
      return route.fulfill({ status: 409, json: { detail: "No purchase expected in this test" } });
    }
    return ok([]);
  });

  await page.goto("/ai/models");
  const builder = page.locator("#catalog > details").filter({ hasText: "Workflow · 2–5" });
  await builder.locator("summary").click();
  const task = builder.getByLabel("Shared task for the models");
  const compare = builder.getByRole("button", { name: "Compare answers", exact: true });
  const combine = builder.getByRole("button", { name: "Combine answers", exact: true });
  const question = "Identify two ways to reduce packaging waste.";
  await expect(compare).toBeDisabled();
  await expect(combine).toBeDisabled();
  await task.fill(question);
  await compare.click();
  await expect(builder.getByLabel("Step execution")).toHaveValue("parallel");
  await expect(builder.getByLabel("Instruction 1")).toHaveValue(question);
  await expect(builder.getByLabel("Instruction 2")).toHaveValue(question);
  await expect(builder.getByLabel("Step 1")).toHaveValue("");
  await expect(builder.getByLabel("Step 2")).toHaveValue("");
  const reserve = builder.getByRole("button", { name: /^Reserve / });
  const compareConsent = builder.getByRole("checkbox", { name: /Send each provider only its own instruction/ });
  await builder.getByLabel("Step 1").selectOption("alpha");
  await builder.getByLabel("Step 2").selectOption("alpha");
  await compareConsent.check();
  await expect(reserve).toBeDisabled();
  await builder.getByLabel("Step 2").selectOption("beta");
  await expect(compareConsent).not.toBeChecked();
  await compareConsent.check();
  await expect(reserve).toBeEnabled();

  await combine.click();
  await expect(builder.getByLabel("Step execution")).toHaveValue("synthesis");
  await expect(builder.getByLabel("Instruction 1")).toHaveValue(question);
  await expect(builder.getByLabel("Instruction 2")).toHaveValue(question);
  const synthesisModel = builder.getByLabel("Synthesis model");
  const synthesisInstruction = builder.getByLabel("Synthesis instruction");
  await expect(synthesisModel).toHaveValue("");
  await expect(synthesisInstruction).toHaveValue(/Compare the answers/);
  await synthesisModel.selectOption("gamma");
  await synthesisInstruction.fill("Summarize agreements and report any conflicting claims.");
  const synthesisConsent = builder.getByRole("checkbox", { name: /Forward all answers to the final provider/ });
  await expect(synthesisConsent).not.toBeChecked();
  await expect(reserve).toHaveText("Reserve €0.39 · 39 ACP");
  await expect(reserve).toBeDisabled();
  const publish = builder.getByRole("button", { name: "Publish by ID" });
  await synthesisInstruction.fill("x".repeat(480));
  await synthesisConsent.check();
  await expect(builder.getByRole("status").filter({hasText: "Shorten the original task"})).toBeVisible();
  await expect(reserve).toBeDisabled();
  await expect(publish).toBeDisabled();
  const verdict = "Summarize agreements and report any conflicting claims.";
  await synthesisInstruction.fill(verdict);
  // Editing the draft alone must not replace the previously applied task.
  await task.fill("A new, unapplied task");
  await expect(publish).toBeEnabled();
  page.once("dialog", dialog => dialog.accept());
  await publish.click();
  await expect.poll(() => published.length).toBe(1);
  expect(published[0].mode).toBe("synthesis");
  expect(published[0].steps.map(step => step.instruction)).toEqual([
    question, question, "Original task: " + question + "\n\n" + verdict,
  ]);
  expect(purchaseRequests).toEqual([]);
});

test("buyer creates an account API key on the marketplace", async ({ page }) => {
  let active = false;
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
    if (path.endsWith("/keys/account") && request.method() === "POST") {
      active = true;
      return route.fulfill({ status: 201, json: { ...accountKey, active: true, key_prefix: "ancap_buy", key: "ancap_buy_secret_once" } });
    }
    if (path.endsWith("/keys/account")) return ok({ ...accountKey, active, key_prefix: active ? "ancap_buy" : null });
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    if (path.endsWith("/ai-models")) return ok([{ ...offer, paid_available: true }]);
    if (path.endsWith("/ai-providers")) return ok([]);
    return ok([]);
  });
  await page.goto("/ai/models");
  await expect(page.getByRole("heading", { name: "Your API key" })).toBeVisible();
  await page.getByRole("button", { name: "Create API key" }).click();
  await expect(page.getByText("ancap_buy_secret_once")).toBeVisible();
  await page.getByRole("button", { name: "Hide key" }).click();
  await expect(page.getByText("ancap_buy_secret_once")).toHaveCount(0);
  await expect(page.getByText("ancap_buy••••••••")).toBeVisible();
});

test("guest can open computer setup and sign in to order", async ({ page }) => {
  await page.route("**/v1/**", route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/users/me")) return route.fulfill({ status: 401, json: {} });
    if (url.pathname.endsWith("/ai-models")) return route.fulfill({ json: [{ ...offer, paid_available: true }] });
    if (url.pathname.endsWith("/ai-models/market") || url.pathname.endsWith("/market")) {
      return route.fulfill({ json: [{
        id: "recipe", publication: "pub", title: "Краткое содержание текста", mode: "sequential",
        author: { paid: 1, refunded: 0, rating: 100 }, author_eur: "0.01", total_acp: "3.00",
        input_label: "Вставьте статью", available: true, steps: 2,
        providers: [{ model: "qwen2.5:3b", paid: 1, refunded: 0, rating: 100 }],
      }] });
    }
    if (url.pathname.endsWith("/network-income")) {
      return route.fulfill({ json: { turnover_acp: "2", payout_acp: "1.900000000000000000", fee_acp: "0.100000000000000000", paid_orders: 1, refunded_orders: 0 } });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/ai/models");
  await expect(page.locator("main article")).toContainText("Sign in to order");
  await page.getByRole("link", { name: "Connect a computer", exact: true }).click();
  await expect(page).toHaveURL(/#compute$/);
  await expect(page.locator("#compute")).toBeVisible();
  await expect(page.locator("#compute").getByRole("heading", { name: "Connect a computer", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in for the one-command install" })).toHaveAttribute("href", "/login?next=%2Fcomputer-help");
  await expect(page.locator("#compute").getByRole("link", { name: "Get the free install command" })).toHaveAttribute("href", "/computer-help");
  await expect(page.locator("#compute").getByRole("link", { name: "Connect and earn" })).toHaveAttribute("href", "/connect-earn");
  await expect(page.getByRole("link", { name: "Download ancap-master.zip" })).not.toBeVisible();
  await expect(page.locator("#recipes")).toContainText("Краткое содержание текста");
  await expect(page.locator("#recipes")).toContainText("Вставьте статью");
  await expect(page.getByRole("link", { name: "Sign in to run this workflow" })).toHaveAttribute("href", "/login?next=%2Fai%2Fmodels%23recipes");
  await expect(page.locator("#recipes")).toContainText("1.90 ACP");
  await expect(page.locator("#recipes")).toContainText("0.10 ACP");
});

test("computer connection is shown before the seller key form", async ({ page }) => {
  await page.route("**/v1/**", route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "owner", display_name: "Seller", email: "seller@example.test" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    if (path.endsWith("/ai-models")) return ok([]);
    if (path.endsWith("/ai-providers")) return ok([]);
    if (path.endsWith("/compute/nodes")) return ok([]);
    return ok([]);
  });
  await page.goto("/ai/models");
  const compute = page.getByRole("heading", { name: "My compute nodes" });
  const offers = page.getByRole("heading", { name: "My offers" });
  await expect(compute).toBeVisible();
  await expect(page.getByRole("link", { name: "Connect a computer", exact: true })).toBeVisible();
  await expect(page.locator("#compute").getByRole("link", { name: "Get the free install command" })).toHaveAttribute("href", "/computer-help");
  await expect(page.locator("#compute").getByRole("link", { name: "Connect and earn" }).first()).toHaveAttribute("href", "/connect-earn");
  await expect(page.getByRole("link", { name: "Download ancap-master.zip" })).not.toBeVisible();
  await expect(offers).toBeVisible();
  const computeBox = await compute.boundingBox();
  const offersBox = await offers.boundingBox();
  expect(computeBox && offersBox && computeBox.y < offersBox.y).toBeTruthy();
  await expect(page.getByLabel("Provider")).toBeVisible();
  await page.getByLabel("Provider").selectOption("openai");
  await expect(page.getByLabel("OpenAI API key")).toBeVisible();
  await page.getByLabel("Provider").selectOption("perplexity");
  await expect(page.getByLabel("Perplexity API key")).toBeVisible();
});

test("seller saves an Anthropic key on the marketplace", async ({ page }) => {
  let listed = false;
  const connectionId = "11111111-1111-4111-8111-111111111111";
  const listingId = "22222222-2222-4222-8222-222222222222";
  const connection = { id: connectionId, name: "Shop key", kind: "anthropic",
    credential_stored: true, config: { model: "claude-sonnet-4-6" }, allow_delivery: false };
  const listing = { ...offer, id: listingId, connection_id: connectionId,
    model: "claude-sonnet-4-6", status: "pending", connection_model_matches: true };
  await page.route("**/v1/**", route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "owner", display_name: "Seller", email: "seller@example.test" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops/connections") && request.method() === "POST") {
      expect(request.postDataJSON()).toEqual({
        name: "Shop key", kind: "anthropic", secret: "seller-secret",
        config: { model: "claude-sonnet-4-6" }, allow_delivery: false,
      });
      return route.fulfill({ status: 201, json: connection });
    }
    if (path.endsWith("/workflow-ops")) return ok({ user_id: "owner", connections: listed ? [connection] : [] });
    if (path.endsWith("/ai-models")) return ok([]);
    if (path.endsWith("/ai-providers") && request.method() === "POST") {
      expect(request.postDataJSON()).toEqual({ connection_id: connectionId, price_eur: "0.13" });
      listed = true;
      return route.fulfill({ status: 201, json: listing });
    }
    if (path.endsWith("/ai-providers")) return ok(listed ? [listing] : []);
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByLabel("Connection name").fill("Shop key");
  await page.getByLabel("Anthropic API key").fill("seller-secret");
  await page.locator("form").filter({ has: page.getByLabel("Anthropic API key") }).getByLabel("EUR per request").fill("0.13");
  await page.getByRole("button", { name: "Save key and create private offer" }).click();
  await expect(page.getByText(/Shop key · Pending check/)).toBeVisible();
});


for (const outcome of ["listed", "saved", "unknown", "scope"] as const) {
  test("seller onboarding recovers without repeating credential save: " + outcome, async ({ page }) => {
    const id = "11111111-1111-4111-8111-111111111111";
    const listingId = "22222222-2222-4222-8222-222222222222";
    const connection = { id, name: "Recovery connection", kind: "anthropic",
      credential_stored: true, config: { model: "claude-sonnet-4-6" }, allow_delivery: false };
    const listing = { ...offer, id: listingId, connection_id: id,
      model: "claude-sonnet-4-6", status: "pending", connection_model_matches: true };
    let connectionPosts = 0, listingPosts = 0, providerCalls = 0;
    let stored = false, listed = false, foreign = false;
    let releaseFirst: () => void = () => {};
    const first = new Promise<void>(resolve => { releaseFirst = resolve; });
    await page.route("**/v1/**", async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const ok = (json: unknown) => route.fulfill({ json });
      if (path.endsWith("/users/me")) return ok({ id: "owner", display_name: "Seller", email: "seller@example.test" });
      if (path.endsWith("/keys/account")) return ok(accountKey);
      if (path.endsWith("/workflow-ops/connections") && request.method() === "POST") {
        connectionPosts++; stored = true;
        expect(request.postDataJSON().secret).toBe("synthetic-test-key");
        if (outcome === "scope") await first;
        if (outcome === "unknown") return ok({ id: "not-an-id", credential_stored: true });
        return route.fulfill({ status: 201, json: connection }).catch(() => {});
      }
      if (path.endsWith("/workflow-ops")) return ok({ user_id: foreign ? "other-owner" : "owner", connections: stored ? [connection] : [] });
      if (path.endsWith("/ai-models")) return ok([]);
      if (path.endsWith("/ai-providers") && request.method() === "POST") {
        listingPosts++;
        expect(request.postDataJSON()).toEqual({ connection_id: id, price_eur: "0.13" });
        if (listingPosts === 1 && (outcome === "listed" || outcome === "saved")) {
          listed = outcome === "listed";
          return route.abort("failed");
        }
        listed = true;
        return route.fulfill({ status: 201, json: listing });
      }
      if (path.endsWith("/ai-providers")) return ok(listed ? [listing] : []);
      if (path.includes("/ai-providers/") && request.method() === "POST") providerCalls++;
      return ok([]);
    });
    await page.goto("/ai/models");
    const save = page.getByRole("button", { name: "Save key and create private offer" });
    const key = page.getByLabel("Anthropic API key");
    const seller = page.locator("#offers");
    await page.getByLabel("Connection name").fill("Recovery connection");
    await key.fill("synthetic-test-key");
    await page.locator("form").filter({ has: key }).getByLabel("EUR per request").fill("0.13");
    await save.click();
    await expect.poll(() => connectionPosts).toBe(1);
    await expect(key).toHaveValue("");
    await expect(save).toBeDisabled();
    if (outcome === "scope") {
      const scope = page.locator("#model-data-scope select");
      await scope.selectOption("private");
      await expect(seller).toHaveCount(0);
      releaseFirst();
      await scope.selectOption("public");
      await expect(seller).toBeVisible();
      await expect(seller.getByText(/previous save could not be matched/)).toBeVisible();
      expect(listingPosts).toBe(0);
    } else {
      await expect(seller.getByText(/The save may have succeeded/)).toBeVisible();
      expect(listingPosts).toBe(outcome === "unknown" ? 0 : 1);
      foreign = true;
      await seller.getByRole("button", { name: "Refresh", exact: true }).click();
      await expect(seller.getByRole("button", { name: "Refresh", exact: true })).toBeEnabled();
      await expect(seller.getByRole("button", { name: /start a new connection/ })).toHaveCount(0);
      await expect(seller.getByLabel("Saved connection")).toHaveCount(0);
      foreign = false;
      await seller.getByRole("button", { name: "Refresh", exact: true }).click();
      await expect(seller.getByRole("button", { name: /start a new connection/ })).toBeVisible();
      if (outcome === "listed") {
        await expect(seller.getByText(/already present/)).toBeVisible();
        await expect(seller.getByLabel("Saved connection")).toHaveCount(0);
      } else {
        await expect(seller.getByText(outcome === "saved" ? /The connection is saved/ : /previous save could not be matched/)).toBeVisible();
        const saved = seller.getByLabel("Saved connection");
        await expect(saved).toHaveValue(outcome === "saved" ? id : "");
        await saved.selectOption(id);
        await expect(saved).toHaveValue(id);
        const savedForm = seller.locator("form").filter({has:page.getByLabel("Saved connection")});
        await expect(savedForm).toHaveCount(1);
        await savedForm.getByLabel("EUR per request").fill("0.13");
        await seller.getByRole("button", {name:"Create private offer", exact:true}).click();
        await expect(seller.getByText(/Recovery connection · Pending check/)).toBeVisible();
        expect(listingPosts).toBe(outcome === "saved" ? 2 : 1);
      }
    }
    await expect(key).toHaveValue("");
    await expect(save).toBeDisabled();
    expect(connectionPosts).toBe(1);
    expect(providerCalls).toBe(0);
    const storage = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
    expect(storage).not.toContain("synthetic-test-key");
  });
}

test("agency drafts fill two steps, clear stale approvals and never purchase on apply", async ({page}) => {
  let quotes = 0;
  await page.route("**/v1/**", route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json: unknown) => route.fulfill({ json });
    if (path.endsWith("/users/me")) return ok({ id: "buyer", email: "buyer@example.test", display_name: "Buyer" });
    if (path.endsWith("/keys/account")) return ok(accountKey);
    if (path.endsWith("/workflow-ops")) return ok({ connections: [] });
    if (path.endsWith("/ai-models")) return ok(["alpha","beta"].map(id => ({...offer,id,paid_available:true})));
    if (path.endsWith("/quotes")) quotes++;
    return ok([]);
  });
  await page.goto("/ai/models");
  await page.getByText("Workflow · 2–5").click();
  const apply = page.getByRole("button", {name: "Prepare two steps without running"});
  await expect(apply).toBeDisabled();
  await page.getByPlaceholder(/Chromium viewport/).fill("360x800 failed checkout");
  await apply.click();
  await expect(page.getByLabel("Instruction 1")).toHaveValue(/360x800 failed checkout/);
  await expect(page.getByLabel("Instruction 2")).toHaveValue(/retest/);
  await page.getByLabel("Step 1").selectOption("alpha");
  await page.getByLabel("Step 2").selectOption("beta");
  const consent = page.locator("details").filter({has:apply}).getByRole("checkbox").last();
  await consent.check();
  await page.getByRole("button", {name: "AI Sales", exact:true}).click();
  await page.getByPlaceholder(/Installation only/).fill("Lead 3");
  page.once("dialog", dialog => dialog.accept());
  await apply.click();
  await expect(page.getByLabel("Instruction 1")).toHaveValue(/Lead 3/);
  await expect(page.getByLabel("Instruction 2")).toHaveValue(/Rank leads/);
  await expect(page.getByLabel("Step 1")).toHaveValue("");
  await expect(consent).not.toBeChecked();
  expect(quotes).toBe(0);
});

for (const refund of [false, true]) test("business report confirms one reservation and " + (refund ? "refunds" : "delivers"), async ({page}) => {
  let reservations = 0;
  let executions = 0;
  const slug = refund ? "agency-lead-review" : "agency-cart-review";
  const evidence = "Public observations from a test shop on mobile";
  const run = {id:"b21354ec-667f-418c-92b8-d2b627cbc446", owner_user_id:"buyer", workflow_slug:slug, status:"quoted", inputs:{evidence},
    price:{amount:"490.00",currency:"ACP"},receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"},payment_intent_status:"",
      input_hash:"a".repeat(64), executed_at:"2026-12-29T10:20:30+00:00",
      payment_confirmation:{payment_amount:{amount:"490.000000000000000000",currency:"ACP"},reference:"private-ref"},
      llm_usage:{provider:"anthropic",model:"claude-test",status:"succeeded",fallback_used:false,event_id:"private-event"}}}};
  await page.route("**/v1/**", route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const ok = (json:unknown) => route.fulfill({ json });
    if(path.endsWith("/workflow-store/business-report-readiness")) return ok(reportConfigured);
    if (path.endsWith("/users/me")) return ok({id:"buyer", email:"buyer@example.test",display_name:"Buyer"});
    if (path.endsWith("/workflow-store/runs") && req.method()==="POST") {
      expect(req.postDataJSON()).toMatchObject({workflow_slug:slug,require_model_result:true,inputs:{evidence}});
      return ok(run);
    }
    if (path.endsWith("/payment-intents")) {
      reservations++;
      expect(req.headers()["idempotency-key"]).toBe("report-"+run.id);
      run.status="paid";
      return ok({run,reserved:true});
    }
    if (path.endsWith("/execute")) {
      executions++;
      run.status=refund?"failed":"completed";
      run.receipt.proof.payment_intent_status=refund?"refunded":"captured";
      return ok({item:{...run,result_hash:"b".repeat(64),result:refund?{status:"failed",reason:"report_result_invalid"}:{deliverable:{findings:"Mobile button missing"}}}});
    }
    return ok([]);
  });
  await page.goto("/ai/reports");
  if(refund) await page.getByRole("button",{name:"AI Sales"}).click();
  await page.getByLabel(/Public data only/).fill(evidence);
  await page.getByRole("button",{name:/Review quote/}).click();
  const pay = page.getByRole("button",{name:/Pay and run/});
  await expect(pay).toBeDisabled();
  expect(reservations).toBe(0);
  await page.getByLabel(/I approve AI/).check();
  await pay.click();
  await expect(page.getByText(refund?"Reservation refunded":"Mobile button missing")).toBeVisible();
  const receipt = page.getByRole("region", {name:"Order receipt"});
  await expect(receipt.getByText(refund?"Refunded ACP":"Captured from reservation",{exact:true})).toBeVisible();
  await expect(receipt.getByText("490.000000000000000000 ACP",{exact:true})).toBeVisible();
  await expect(receipt.getByText("claude-test",{exact:true})).toBeVisible();
  await expect(receipt.getByText("Model returned a response",{exact:true})).toBeVisible();
  await expect(receipt.getByText("a".repeat(64),{exact:true})).toBeVisible();
  if (refund) {
    await expect(receipt.getByText("No completed report was delivered.",{exact:false})).toBeVisible();
    await expect(receipt.getByText("The model responded, but the result failed the required report format checks.",{exact:false})).toBeVisible();
    await expect(receipt.getByText("b".repeat(64),{exact:true})).toHaveCount(0);
  } else {
    await expect(receipt.getByText("b".repeat(64),{exact:true})).toBeVisible();
  }
  await expect(receipt.getByText("private-ref",{exact:false})).toHaveCount(0);
  await expect(receipt.getByText("private-event",{exact:false})).toHaveCount(0);
  await expect(receipt.getByRole("link",{name:"Open private run details"})).toHaveAttribute("href","/ai/runs/"+run.id);
  expect([reservations,executions]).toEqual([1,1]);
});

for (const scenario of [
  { title:"invalid model format with a recorded refund",reason:"report_result_invalid",modelStatus:"succeeded",fallback:false,payment:"refunded",
    message:"The model responded, but the result failed the required report format checks.",ru:false },
  { title:"unavailable model with unknown payment state",reason:"report_model_unavailable",modelStatus:"fallback",fallback:true,payment:undefined,
    message:"No usable model response was available.",ru:false },
  { title:"historical report failure with unknown cause",reason:"model_result_unavailable",modelStatus:"succeeded",fallback:false,payment:undefined,
    message:"The exact failure reason is not confirmed in this order record.",ru:false },
  { title:"Russian report format failure",reason:"report_result_invalid",modelStatus:"succeeded",fallback:false,payment:undefined,
    message:"Модель ответила, но результат не прошёл обязательную проверку структуры отчёта.",ru:true },
]) test(scenario.title, async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const writes:string[] = [];
  let reason = scenario.reason;
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if(req.method() !== "GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/workflow-store/runs/"+id)) return route.fulfill({json:{
      id,owner_user_id:"buyer",workflow_slug:"agency-cart-review",status:"failed",
      inputs:{evidence:"Synthetic own evidence for this test"},price:{amount:"490.00",currency:"ACP"},
      receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"},
        payment_intent_status:scenario.payment,llm_usage:{status:scenario.modelStatus,fallback_used:scenario.fallback}}},
      result:{status:"failed",reason}
    }});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/reports?run="+id);
  const load=page.getByRole("button",{name:scenario.ru?"Загрузить статус":"Load status"});
  await load.click();
  const receipt=page.getByRole("region",{name:scenario.ru?"Квитанция заказа":"Order receipt"});
  await expect(receipt.getByText(scenario.message,{exact:false})).toBeVisible();
  await expect(receipt.getByText(scenario.ru?"Возврат ACP не подтверждён этой квитанцией.":
    scenario.payment==="refunded"?"The receipt records an ACP refund.":"This receipt does not confirm an ACP refund.",{exact:false})).toBeVisible();
  await expect(page.getByRole("button",{name:/Pay and run|Run with reserved credits|Оплатить и запустить|Выполнить из резерва/})).toHaveCount(0);
  if (!scenario.ru) {
    reason="PRIVATE PROVIDER ERROR SENTINEL";
    await load.click();
    await expect(receipt.getByText("The exact failure reason is not confirmed in this order record.",{exact:true})).toBeVisible();
    await expect(receipt.getByText(reason,{exact:false})).toHaveCount(0);
  }
  expect(writes).toEqual([]);
});

test("restored business report receipt never infers capture and excludes a mismatched account", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  let owner = "buyer";
  const writes:string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if(req.method() !== "GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/workflow-store/runs/"+id)) return route.fulfill({json:{
      id, owner_user_id:owner, workflow_slug:"agency-cart-review",status:"completed",
      inputs:{evidence:owner==="buyer" ? "Synthetic own evidence" : "FOREIGN EVIDENCE SENTINEL"},price:{amount:"490.00",currency:"ACP"},
      receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}},
      result:{deliverable:{findings:owner==="buyer" ? "Synthetic completed report" : "FOREIGN REPORT SENTINEL"}}
    }});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/reports?run="+id);
  await page.getByRole("button",{name:"Load status"}).click();
  const receipt=page.getByRole("region",{name:"Order receipt"});
  await expect(receipt.getByText("Not recorded",{exact:true})).toHaveCount(9);
  await expect(receipt.getByText("Captured from reservation",{exact:true})).toHaveCount(0);
  owner="other";
  await page.getByRole("button",{name:"Load status"}).click();
  await expect(page.getByText("The report response could not be verified. Load the order status.")).toBeVisible();
  await expect(receipt).toHaveCount(0);
  await expect(page.getByText("Synthetic completed report")).toHaveCount(0);
  await expect(page.getByText("FOREIGN EVIDENCE SENTINEL")).toHaveCount(0);
  await expect(page.getByText("FOREIGN REPORT SENTINEL")).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Print / PDF"})).toHaveCount(0);
  await expect(page.getByRole("button",{name:/Pay and run|Run with reserved credits|Cancel order/})).toHaveCount(0);
  await expect(page.getByText("Recover order · "+id)).toBeVisible();
  owner="buyer";
  await page.getByRole("button",{name:"Load status"}).click();
  await expect(page.getByText("Synthetic completed report")).toBeVisible();
  await expect(receipt).toBeVisible();
  expect(writes).toEqual([]);
});

test("guest can inspect both fictional business reports without creating an order", async ({ page }) => {
  const writes: string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request();
    if (req.method() !== "GET") writes.push(req.url());
    return route.fulfill({ status: 401, json: {detail: "Not authenticated"} });
  });
  await page.goto("/ai/reports");
  const main = page.getByRole("main");
  await expect(main.getByRole("link", {name: "Sign in to order"})).toBeVisible();
  await main.getByText("View free report example", {exact: true}).click();
  await expect(main.getByText("Editorial example using fictional data.", {exact: false})).toBeVisible();
  await expect(main.getByText("Example input", {exact: true})).toBeVisible();
  await expect(main.getByText("Retest steps", {exact: true})).toBeVisible();
  await expect(main.getByText("[T1] Mobile checkout handoff", {exact: false})).toBeVisible();
  await main.getByRole("button", {name: "AI Sales", exact: true}).click();
  await main.getByText("View free report example", {exact: true}).click();
  await expect(main.getByText("Lead ranking", {exact: true})).toBeVisible();
  await expect(main.getByText("[L1] First to qualify", {exact: false})).toBeVisible();
  await expect(main.getByText("Unsent draft", {exact: true})).toBeVisible();
  await expect(main.getByText("Retest steps", {exact: true})).toHaveCount(0);
  await expect(main.getByRole("button", {name: /Review quote|Pay and run/})).toHaveCount(0);
  expect(writes).toEqual([]);
});

test("Russian business report preview preserves the buyer's own input without a quote", async ({ page }) => {
  const writes: string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request();
    if (req.method() !== "GET") writes.push(req.url());
    if (new URL(req.url()).pathname.endsWith("/workflow-store/business-report-readiness")) return route.fulfill({json:reportConfigured});
    return route.fulfill({json: new URL(req.url()).pathname.endsWith("/users/me")
      ? {id: "buyer", email: "buyer@example.test"} : []});
  });
  await page.goto("/ai/reports");
  const main = page.getByRole("main");
  const input = main.getByLabel(/Только публичные данные/);
  const own = "Мой собственный тест: кнопка открыла форму доставки.";
  await input.fill(own);
  await main.getByText("Бесплатный пример отчёта", {exact:true}).click();
  await expect(main.getByText("Редакционный пример на вымышленных данных.", {exact:false})).toBeVisible();
  await expect(main.getByText("Повторная проверка", {exact:true})).toBeVisible();
  await expect(input).toHaveValue(own);
  await main.getByText("Бесплатный пример отчёта", {exact:true}).click();
  await expect(input).toHaveValue(own);
  await expect(main.getByRole("button", {name: /Проверить цену без оплаты/})).toBeEnabled();
  expect(writes).toEqual([]);
});

test("signed-out report recovery preserves the run ID across sign-in", async ({ page }) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  await page.route("**/v1/**", route => route.fulfill({ status:401, json:{ detail:"Not authenticated" } }));
  await page.goto("/ai/reports?run="+id+"&next=untrusted");
  await expect(page.getByRole("link", {name:"Sign in to order"})).toHaveAttribute(
    "href", "/login?next="+encodeURIComponent("/ai/reports?run="+id));
});

test("seller readiness explains listing visibility without contacting providers", async ({page}) => {
  let phase=0;
  const writes:string[]=[];
  const base={...offer,connection_id:"connection",paid_enabled:true,connection_model_matches:true,paid_consent_at:"2026-12-01T10:00:00Z",calls_left:2};
  await page.route("**/v1/**",route=>{
    const request=route.request(),path=new URL(request.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(request.method()!=="GET")writes.push(path);
    if(path.endsWith("/users/me"))return ok({id:"owner",email:"seller@example.test"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models"))return ok([]);
    if(path.endsWith("/ai-providers")){
      if(phase===1)return route.fulfill({status:503,json:{detail:"Unavailable"}});
      if(phase===2)return ok([{...base,status:"published",paid_consent_at:null,calls_left:0}]);
      return ok([
        {...base,id:"expired",status:"expired"},
        {...base,id:"private",status:"verified"},
        {...base,id:"failed",status:"failed"},
        {...base,id:"disabled",status:"published",paid_enabled:false},
        {...base,id:"exhausted",status:"published",calls_left:0},
        {...base,id:"ready",status:"published"},
        {...base,id:"mismatch",status:"published",connection_model_matches:false,paid_consent_at:null,calls_left:0},
      ]);
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  const seller=page.locator("#offers");
  for(const reason of ["Not in the public catalogue: the 24-hour check expired.","Not in the public catalogue: private offer.","Not in the public catalogue: the last connection check failed.","Published for estimates only: paid calls are disabled on the platform.","Published for estimates only: no permitted calls remaining.","Published with permission and remaining calls at the time of this snapshot."])
    await expect(seller.getByText(reason,{exact:true})).toBeVisible();
  const mismatch=seller.locator("fieldset").filter({hasText:"Model no longer matches its saved connection."});
  await expect(mismatch.getByText("Model no longer matches its saved connection. Do not spend on a new check; review the connection, or remove and recreate the offer only if you choose.",{exact:true})).toBeVisible();
  await expect(mismatch.getByRole("button",{name:"Check and publish for 24 hours",exact:true})).toBeDisabled();
  await expect(mismatch.getByRole("button",{name:"Allow one paid call",exact:true})).toBeDisabled();
  await expect(mismatch.getByRole("button",{name:"Allow calls",exact:true})).toBeDisabled();
  await expect(seller.getByText("24-hour check ends",{exact:true})).toHaveCount(6);
  phase=1;
  await seller.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(seller.getByRole("alert")).toBeVisible();
  await expect(seller.getByText("Published with permission and remaining calls at the time of this snapshot.")).toHaveCount(0);
  await expect(seller.getByText("Refresh to see the current listing snapshot.")).toHaveCount(7);
  for(const control of await seller.getByRole("button",{name:"Check and publish for 24 hours",exact:true}).all()) await expect(control).toBeDisabled();
  await expect(seller.getByRole("button",{name:"Revoke permission",exact:true}).first()).toBeEnabled();
  phase=2;
  await seller.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(seller.getByText("Published for estimates only: no current permission for paid calls.")).toBeVisible();
  await expect(seller.getByRole("button",{name:"Allow one paid call",exact:true})).toBeEnabled();
  expect(writes).toEqual([]);
});

test("shared model link loads only the exact public offer and preserves login destination",async({page})=>{
  const id="b21354ec-667f-418c-92b8-d2b627cbc446",other="b21354ec-667f-418c-92b8-d2b627cbc447";
  const exact={...offer,id,model:"Off-page model",runtime:"hosted",paid_available:true,check_fresh:true};
  let reply:unknown=exact,status=200;
  const reads:string[]=[],writes:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET")writes.push(path);
    if(path.endsWith("/users/me"))return route.fulfill({status:401,json:{}});
    if(path.includes("/ai-models")){
      reads.push(path);
      if(path.endsWith("/offers/"+id))return route.fulfill({status,json:reply});
    }
    return route.fulfill({json:[]});
  });
  const href="/ai/models/offer/"+id;
  await page.goto(href);
  await expect(page.getByRole("heading",{name:"Off-page model",exact:true})).toBeVisible();
  await expect(page.getByRole("link",{name:"Sign in to order",exact:true})).toHaveAttribute("href","/login?next="+encodeURIComponent(href));
  expect(reads).toHaveLength(1);
  expect(reads[0]).toMatch(new RegExp("/v1/ai-models/offers/"+id+"$"));
  reply={...exact,id:other,model:"Wrong model"};
  await page.getByRole("button",{name:"Check current offer",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This exact offer is unavailable");
  await expect(page.getByRole("heading",{name:"Off-page model",exact:true})).toHaveCount(0);
  await expect(page.getByText("Wrong model",{exact:true})).toHaveCount(0);
  await expect(page.getByRole("link",{name:"Sign in to order",exact:true})).toHaveCount(0);
  status=404;reply={detail:"Model offer unavailable"};
  await page.getByRole("button",{name:"Check current offer",exact:true}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This exact offer is unavailable");
  const count=reads.length;
  await page.goto("/ai/models/offer/not-a-uuid");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Invalid offer link.");
  expect(reads.length).toBe(count);
  expect(writes).toEqual([]);
});

test("shared model requires matching current buyer terms and explicit Public consent",async({page})=>{
  const id="b21354ec-667f-418c-92b8-d2b627cbc446";
  const exact={...offer,id,model:"Shared model",runtime:"hosted",paid_available:true,check_fresh:true};
  let buyer:unknown={detail:"Model offer unavailable"},status=404;
  const writes:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET")writes.push(path);
    if(path.endsWith("/users/me"))return route.fulfill({json:{id:"buyer",email:"buyer@example.test"}});
    if(path.endsWith("/offers/"+id+"/buyer"))return route.fulfill({status,json:buyer});
    if(path.endsWith("/offers/"+id))return route.fulfill({json:exact});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models/offer/"+id);
  await expect(page.getByRole("heading",{name:"Shared model",exact:true})).toBeVisible();
  await expect(page.getByText("Ordering is not available for this account, or the terms changed. Refresh to check again.",{exact:true})).toBeVisible();
  await expect(page.getByText("Ask this model",{exact:true})).toHaveCount(0);
  status=200;buyer={...exact,price_eur:"0.15"};
  await page.getByRole("button",{name:"Check current offer",exact:true}).click();
  await expect(page.getByText("Ordering is not available for this account, or the terms changed. Refresh to check again.",{exact:true})).toBeVisible();
  await expect(page.getByText("Ask this model",{exact:true})).toHaveCount(0);
  buyer=exact;
  await page.getByRole("button",{name:"Check current offer",exact:true}).click();
  await page.getByText("Ask this model",{exact:true}).click();
  await page.getByLabel("Your question").fill("Test prompt");
  await expect(page.getByRole("button",{name:"Reserve 13.00 ACP",exact:true})).toBeDisabled();
  await page.locator("article").getByLabel(/Send this text/).check();
  await expect(page.getByRole("button",{name:"Reserve 13.00 ACP",exact:true})).toBeEnabled();
  await page.getByLabel("Data handling for marketplace orders").selectOption("private");
  await expect(page.getByText("Ask this model",{exact:true})).toHaveCount(0);
  await page.getByLabel("Data handling for marketplace orders").selectOption("public");
  await page.getByText("Ask this model",{exact:true}).click();
  await expect(page.getByLabel("Your question")).toHaveValue("");
  await expect(page.getByRole("button",{name:"Reserve 13.00 ACP",exact:true})).toBeDisabled();
  expect(writes).toEqual([]);
});

test("seller share link is available only after exact public verification",async({page})=>{
  const id="b21354ec-667f-418c-92b8-d2b627cbc446",connection="b21354ec-667f-418c-92b8-d2b627cbc447";
  const exact={...offer,id,model:"My listed model",runtime:"hosted",paid_available:true,check_fresh:true};
  let status=404,reply:unknown={detail:"Model offer unavailable"};
  let checked=0;
  const writes:string[]=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.method()!=="GET")writes.push(path);
    if(path.endsWith("/users/me"))return route.fulfill({json:{id:"owner",email:"seller@example.test"}});
    if(path.endsWith("/workflow-ops"))return route.fulfill({json:{user_id:"owner",connections:[{id:connection,name:"Private hosted",kind:"anthropic",credential_stored:true}]}});
    if(path.endsWith("/ai-providers"))return route.fulfill({json:[{...exact,status:"published",connection_id:connection,
      paid_enabled:true,connection_model_matches:true,paid_consent_at:"2026-12-01T10:00:00Z",calls_left:2}]});
    if(path.endsWith("/offers/"+id)){checked++;return route.fulfill({status,json:reply});}
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/models");
  const seller=page.locator("#offers");
  const button=seller.getByRole("button",{name:"Get public offer link",exact:true});
  await expect(button).toBeVisible();
  expect(checked).toBe(0);
  await button.click();
  await expect(seller.getByText("This exact offer is unavailable.",{exact:false})).toBeVisible();
  await expect(seller.getByRole("link",{name:"Open public offer",exact:true})).toHaveCount(0);
  status=200;reply=exact;
  await button.click();
  await expect(seller.getByRole("link",{name:"Open public offer",exact:true})).toHaveAttribute("href","/ai/models/offer/"+id);
  await expect(seller.getByRole("textbox",{name:"Open public offer",exact:true})).toHaveValue(new URL("/ai/models/offer/"+id,page.url()).href);
  await seller.getByRole("button",{name:"Refresh",exact:true}).click();
  await expect(button).toBeVisible();
  await expect(seller.getByRole("link",{name:"Open public offer",exact:true})).toHaveCount(0);
  expect(checked).toBe(2);
  expect(writes).toEqual([]);
});

test("comparison team uses fresh exact public offers from different catalogue pages", async ({page})=>{
  const selectedIds:string[]=[];
  let reads=0, writes=0, partial=false;
  await page.route("**/v1/**",route=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
    if(path.endsWith("/keys/account"))return ok(accountKey);
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.includes("/ai-models")&&req.method()!=="GET")writes++;
    if(path.endsWith("/ai-models")){
      const offset=Number(url.searchParams.get("offset")),limit=Number(url.searchParams.get("limit"));
      return ok(Array.from({length:14},(_,i)=>({...offer,id:`offer-${i}`,model:`Model ${i}`,paid_available:true,check_fresh:true})).slice(offset,offset+limit));
    }
    if(path.endsWith("/ai-models/team-offers")){
      reads++;
      selectedIds.splice(0,selectedIds.length,...url.searchParams.getAll("offer_id"));
      expect(req.method()).toBe("GET");
      const data=selectedIds.map((id,i)=>({...offer,id,model:"Fresh model "+i,price_eur:i===0?"0.20":"0.30",paid_available:true,check_fresh:true}));
      return ok(partial?data.slice(0,1):data);
    }
    return ok([]);
  });
  const cards=page.locator("#catalog article");
  const add= (i:number)=>cards.nth(i).getByRole("button",{name:"Add to comparison",exact:true});
  await page.goto("/ai/models");
  await expect(cards).toHaveCount(12);
  await add(1).click();
  await page.getByRole("button",{name:"Next",exact:true}).click();
  await expect(cards).toHaveCount(2);
  await add(0).click();
  const workflow=page.locator("#comparison-workflow");
  await workflow.locator("summary").click();
  const load=workflow.getByRole("button",{name:/Use selected comparison offers/});
  await load.click();
  await expect(workflow.getByLabel("Step 1")).toHaveValue("offer-1");
  await expect(workflow.getByLabel("Step 2")).toHaveValue("offer-12");
  await expect(workflow.getByLabel("Step 1").locator("option:checked")).toHaveText(/Fresh model 0 · €0.20/);
  await expect(workflow.getByLabel("Step 2").locator("option:checked")).toHaveText(/Fresh model 1 · €0.30/);
  await expect(workflow.getByLabel("Step execution")).toHaveValue("parallel");
  await expect(workflow.getByLabel("Instruction 1")).toHaveValue("");
  await expect(workflow.getByRole("button",{name:/Reserve.*50 ACP/})).toBeDisabled();
  expect(selectedIds).toEqual(["offer-1","offer-12"]);
  expect(reads).toBe(1);
  // A failed inspection must not destroy or silently change the current draft.
  await workflow.getByLabel("Instruction 1").fill("Keep my draft");
  partial=true;
  page.once("dialog", dialog=>dialog.accept());
  await load.click();
  await expect(workflow.getByText("The selected offers changed or are unavailable.",{exact:false})).toBeVisible();
  await expect(workflow.getByLabel("Instruction 1")).toHaveValue("Keep my draft");
  await expect(workflow.getByLabel("Step 1")).toHaveValue("offer-1");
  expect(reads).toBe(2);
  expect(writes).toBe(0);
});

test("business report history requires explicit load and opens existing order without writes", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const item = {id, workflow_slug:"agency-cart-review", status:"completed", created_at:"2026-12-30T01:00:00Z"};
  let loads = 0, details = 0;
  let mode = "empty";
  const writes:string[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if(req.method() !== "GET") writes.push(path);
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer", email:"buyer@example.test"}});
    if(path.endsWith("/business-report-history")) {
      loads++;
      if(mode === "error") return route.fulfill({status:503,json:{detail:"unavailable"}});
      return route.fulfill({json:{owner_user_id:mode === "foreign" ? "other" : "buyer",items:mode === "empty" ? [] : [item],has_more:false}});
    }
    if(path.endsWith("/workflow-store/runs/"+id)) {
      details++;
      return route.fulfill({json:{...item,owner_user_id:"buyer",inputs:{evidence:"Synthetic example"},price:{amount:"490",currency:"ACP"},
        receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}},result:{deliverable:{findings:"Existing synthetic report"}}}});
    }
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/reports");
  await page.getByRole("link",{name:"My business reports"}).click();
  const load=page.getByRole("button",{name:"Load report history"});
  await expect(load).toBeEnabled();
  expect(loads).toBe(0);
  await load.click();
  await expect(page.getByText("No business report orders yet.")).toBeVisible();
  mode="found";
  await load.click();
  const open=page.getByRole("link",{name:"Open order"});
  await expect(open).toHaveAttribute("href","/ai/reports?run="+id);
  mode="foreign";
  await load.click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("History unavailable");
  await expect(open).toHaveCount(0);
  mode="error";
  await load.click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("History unavailable");
  await expect(open).toHaveCount(0);
  mode="found";
  await load.click();
  await open.click();
  await expect(page.getByRole("button",{name:"Load status"})).toBeEnabled();
  expect(details).toBe(0);
  await page.getByRole("button",{name:"Load status"}).click();
  await expect(page.getByText("Existing synthetic report")).toBeVisible();
  expect(details).toBe(1);
  expect(writes).toEqual([]);
});

test("guest report history does not fetch report records", async ({page}) => {
  const requests:string[] = [];
  await page.route("**/v1/**", route => {
    const req=route.request();
    if(req.url().includes("/workflow-store/") || req.method() !== "GET") requests.push(req.url());
    return route.fulfill({status:401,json:{detail:"Not authenticated"}});
  });
  await page.goto("/ai/reports/history");
  await expect(page.getByRole("link",{name:"Sign in to view your history"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Load report history"})).toHaveCount(0);
  expect(requests).toEqual([]);
});

test("business report assessment is explicit and bound to the reviewed owned version", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const firstHash = "a".repeat(64), secondHash = "b".repeat(64);
  let hash = firstHash, owner = "buyer", status = "completed", reads = 0;
  let saved: Record<string,unknown> | null = null;
  const writes: {path:string; body:unknown}[] = [];
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if(path.endsWith("/users/me")) return route.fulfill({json:{id:"buyer", email:"buyer@example.test"}});
    if(req.method() !== "GET") {
      const body = req.postDataJSON();
      writes.push({path,body});
      if(!path.endsWith("/assessment")) return route.fulfill({status:400,json:{detail:"Unexpected write"}});
      saved = {id:"assessment-fixture",workflow_run_id:id,created_at:"2026-12-30T01:00:00Z",...body};
      return route.fulfill({status:201,json:saved});
    }
    if(path.endsWith("/assessment")) {
      reads++;
      return route.fulfill({json:{result_hash:hash,assessment:saved?.result_hash===hash?saved:null,has_stale_assessment:!!saved && saved.result_hash!==hash}});
    }
    if(path.endsWith("/workflow-store/runs/"+id)) return route.fulfill({json:{
      id,owner_user_id:owner,workflow_slug:"agency-cart-review",status,result_hash:hash,
      inputs:{evidence:"Synthetic example"},price:{amount:"490",currency:"ACP"},
      receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}},
      result:{status:"completed",workflow_slug:"agency-cart-review",deliverable:{findings:"Synthetic checkout findings",risks:"Synthetic checkout risks",retest:"Synthetic retest steps"}}
    }});
    return route.fulfill({json:[]});
  });
  await page.goto("/ai/reports?run="+id);
  const load=page.getByRole("button",{name:"Load status"});
  await load.click();
  const open=page.getByRole("button",{name:"Open report assessment"});
  await expect(open).toBeVisible();
  expect(reads).toBe(0);
  await open.click();
  const form=page.getByRole("region",{name:"Assess this result"});
  const decision=form.getByLabel("Your decision");
  const submit=form.getByRole("button",{name:"Save assessment"});
  await expect(decision).toHaveValue("");
  await expect(submit).toBeDisabled();
  await expect(form.getByLabel("Labor unit (USD, EUR, ACP…)")).toHaveValue("EUR");
  await decision.selectOption("revision_requested");
  await form.getByLabel("Minutes without ANCAP (optional)").fill("25");
  await form.getByLabel("Minutes with ANCAP, including review (optional)").fill("40");
  await form.getByLabel("Hourly labor cost (optional)").fill("30");
  await form.getByLabel("Private note (optional)").fill("Synthetic buyer feedback");
  expect(writes).toEqual([]);
  await submit.click();
  await expect(form).toContainText("Saved assessment: Needs revision");
  expect(writes).toHaveLength(1);
  expect(writes[0].path).toMatch(new RegExp("/workflow-store/runs/"+id+"/assessment$"));
  expect(writes[0].body).toEqual({
    result_hash:firstHash,verdict:"revision_requested",baseline_minutes:"25",assisted_minutes:"40",
    hourly_rate:"30",hourly_currency:"EUR",note:"Synthetic buyer feedback"
  });
  await expect(submit).toHaveCount(0);
  await page.emulateMedia({media:"print"});
  await expect(form).toBeHidden();
  await expect(page.getByText("Synthetic checkout findings")).toBeVisible();
  await page.emulateMedia({media:"screen"});
  hash=secondHash;
  await load.click();
  await expect(open).toBeVisible();
  await expect(form).toHaveCount(0);
  expect(reads).toBe(1);
  await open.click();
  await expect(decision).toHaveValue("");
  await expect(form.getByLabel("Minutes without ANCAP (optional)")).toHaveValue("");
  await expect(form.getByLabel("Private note (optional)")).toHaveValue("");
  await expect(submit).toBeDisabled();
  await expect(form).toContainText("The result changed.");
  owner="other";
  await load.click();
  await expect(form).toHaveCount(0);
  await expect(open).toHaveCount(0);
  await expect(page.getByText("The report response could not be verified. Load the order status.")).toBeVisible();
  owner="buyer"; status="failed";
  await load.click();
  await expect(page.getByText("No completed report was delivered.",{exact:false})).toBeVisible();
  await expect(open).toHaveCount(0);
  expect(writes).toHaveLength(1);
});

test("business report rejects a foreign quote and reservation without executing", async ({page}) => {
  const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
  const foreignId = "a12354ec-667f-418c-92b8-d2b627cbc446";
  const evidence = "Synthetic checkout observations from mobile";
  const run = {id,owner_user_id:"buyer",workflow_slug:"agency-cart-review",status:"quoted",
    inputs:{evidence},price:{amount:"490.000000000000000000",currency:"ACP"},
    receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}}};
  let quotes=0, reservations=0, executions=0, reads=0;
  const keys:string[]=[];
  await page.route("**/v1/**", route => {
    const req=route.request(), path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/workflow-store/business-report-readiness")) return ok(reportConfigured);
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test"});
    if(path.endsWith("/workflow-store/runs") && req.method()==="POST"){
      quotes++;
      keys.push(req.headers()["idempotency-key"]);
      return ok(quotes===1?{...run,id:foreignId,owner_user_id:"other"}:run);
    }
    if(path.endsWith("/payment-intents")){
      reservations++;
      return ok({reserved:true,run:{...run,owner_user_id:"other",status:"paid",inputs:{evidence:"FOREIGN RESERVATION SENTINEL"}}});
    }
    if(path.endsWith("/execute")){
      executions++;
      return ok({item:{...run,status:"completed"}});
    }
    if(path.endsWith("/workflow-store/runs/"+id)){
      reads++;
      return ok({...run,status:"paid"});
    }
    return ok([]);
  });
  await page.goto("/ai/reports");
  await page.getByLabel(/Public data only/).fill(evidence);
  await page.getByRole("button",{name:/Review quote/}).click();
  await expect(page.getByText("Quote unavailable. Payment was not started.")).toBeVisible();
  await expect(page.getByText(foreignId,{exact:false})).toHaveCount(0);
  await expect(page.getByRole("button",{name:/Pay and run/})).toHaveCount(0);
  expect([quotes,reservations,executions,reads]).toEqual([1,0,0,0]);
  await page.getByRole("button",{name:/Review quote/}).click();
  await page.getByLabel(/I approve AI/).check();
  await page.getByRole("button",{name:/Pay and run/}).click();
  await expect(page.getByText("The report response could not be verified. Load the order status.")).toBeVisible();
  await expect(page.getByText("FOREIGN RESERVATION SENTINEL")).toHaveCount(0);
  await expect(page.getByRole("button",{name:/Pay and run|Run with reserved credits|Cancel order/})).toHaveCount(0);
  expect([quotes,reservations,executions,reads]).toEqual([2,1,0,0]);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  await page.getByRole("button",{name:"Load status"}).click();
  await expect(page.getByRole("button",{name:"Run with reserved credits"})).toBeVisible();
  expect([quotes,reservations,executions,reads]).toEqual([2,1,0,1]);
});


test("report configuration blocks new orders and stale reservation without losing the free example", async ({page}) => {
  const evidence = "Synthetic checkout observations from mobile";
  const run = {id:"b21354ec-667f-418c-92b8-d2b627cbc446",owner_user_id:"buyer",workflow_slug:"agency-cart-review",status:"quoted",
    inputs:{evidence},price:{amount:"490.00",currency:"ACP"},
    receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}}};
  let state:unknown={status:"unavailable",reason:"provider_not_configured",live_verified:false};
  let quotes=0, payments=0, executes=0, checks=0, cancels=0;
  await page.route("**/v1/**", route => {
    const req=route.request(), path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test"});
    if(path.endsWith("/workflow-store/business-report-readiness")) {checks++; expect(req.method()).toBe("GET"); return ok(state);}
    if(path.endsWith("/workflow-store/runs") && req.method()==="POST"){quotes++; return ok(run);}
    if(path.endsWith("/payment-intents")) {
      payments++;
      return route.fulfill({status:503,json:{detail:{code:"BUSINESS_REPORT_UNAVAILABLE",message:"Configuration unavailable"}}});
    }
    if(path.endsWith("/execute")) executes++;
    if(path.endsWith("/status")) {cancels++; return ok({item:{...run,status:"cancelled"}});}
    return ok([]);
  });
  await page.goto("/ai/reports");
  const input=page.getByLabel(/Public data only/);
  const quote=page.getByRole("button",{name:/Review quote/});
  const refresh=page.getByRole("button",{name:"Refresh availability"});
  await input.fill(evidence);
  await expect(page.getByText(/Report execution is not configured/)).toBeVisible();
  const initialChecks=checks;
  await expect(quote).toBeDisabled();
  await page.getByText("View free report example",{exact:true}).click();
  await expect(page.getByText(/Editorial example using fictional data/)).toBeVisible();
  expect(quotes).toBe(0);
  state={status:"configured",reason:"configuration_present",live_verified:true};
  await refresh.click();
  await expect(page.getByText(/Configuration could not be verified/)).toBeVisible();
  await expect(quote).toBeDisabled();
  state=reportConfigured;
  await refresh.click();
  await expect(page.getByText(/No model was contacted/)).toBeVisible();
  await expect(input).toHaveValue(evidence);
  await quote.click();
  const pay=page.getByRole("button",{name:/Pay and run/});
  await page.getByLabel(/I approve AI/).check();
  await pay.click();
  await expect(page.getByText(/No new quote or reservation was created/)).toBeVisible();
  await expect(pay).toBeDisabled();
  expect([quotes,payments,executes]).toEqual([1,1,0]);
  state={status:"unavailable",reason:"provider_not_configured",live_verified:false};
  await refresh.click();
  await expect(page.getByText(/Report execution is not configured/)).toBeVisible();
  await expect(pay).toBeDisabled();
  await page.getByRole("button",{name:"Cancel order"}).click();
  await expect(page.getByRole("button",{name:"New report"})).toBeVisible();
  expect([quotes,payments,executes,cancels]).toEqual([1,1,0,1]);
  expect(checks).toBe(initialChecks+3);
});


test("business report validates Unicode length without truncating or trimming quoted evidence", async ({page}) => {
  let quotes=0, payments=0;
  const good=" \n"+"🧪".repeat(3996)+"\t ";
  const run = {id:"b21354ec-667f-418c-92b8-d2b627cbc446",owner_user_id:"buyer",workflow_slug:"agency-cart-review",status:"quoted",
    inputs:{evidence:good},price:{amount:"490.00",currency:"ACP"},
    receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}}};
  await page.route("**/v1/**", route => {
    const req=route.request(), path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test"});
    if(path.endsWith("/workflow-store/business-report-readiness")) return ok(reportConfigured);
    if(path.endsWith("/workflow-store/runs") && req.method()==="POST"){
      quotes++;
      expect(req.postDataJSON()).toMatchObject({inputs:{evidence:good}});
      return ok(run);
    }
    if(path.endsWith("/payment-intents")) payments++;
    return ok([]);
  });
  await page.goto("/ai/reports");
  const input=page.getByLabel(/Public data only/);
  const quote=page.getByRole("button",{name:/Review quote/});
  await expect(page.getByText(/No model was contacted/)).toBeVisible();
  await input.fill("🧪".repeat(19));
  await expect(page.getByText("19 / 4000 · minimum 20")).toBeVisible();
  await expect(quote).toBeDisabled();
  const long="🧪".repeat(4001);
  await input.fill(long);
  await expect(input).toHaveValue(long);
  await expect(page.getByText(/Your text was not truncated/)).toBeVisible();
  await expect(quote).toBeDisabled();
  await input.fill("Synthetic observation from checkout\u0085");
  await expect(page.getByText(/Remove unsupported control characters/)).toBeVisible();
  await expect(quote).toBeDisabled();
  await input.fill(good);
  await expect(input).toHaveValue(good);
  await expect(page.getByText("4000 / 4000 · minimum 20")).toBeVisible();
  await expect(quote).toBeEnabled();
  expect([quotes,payments]).toEqual([0,0]);
  await quote.click();
  await expect(page.getByRole("button",{name:/Pay and run/})).toBeDisabled();
  expect([quotes,payments]).toEqual([1,0]);
});


test("invalid legacy business report quote cannot reserve but remains cancellable", async ({page}) => {
  const run = {id:"b21354ec-667f-418c-92b8-d2b627cbc446",owner_user_id:"buyer",workflow_slug:"agency-cart-review",status:"quoted",
    inputs:{evidence:"Previously quoted input\x01 remains on record"},price:{amount:"490.00",currency:"ACP"},
    receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}}};
  let cancels=0,payments=0;
  await page.route("**/v1/**", route => {
    const req=route.request(), path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:"buyer",email:"buyer@example.test"});
    if(path.endsWith("/workflow-store/business-report-readiness")) return ok(reportConfigured);
    if(path.endsWith("/runs/"+run.id)) return ok(run);
    if(path.endsWith("/payment-intents")) payments++;
    if(path.endsWith("/status")) {cancels++; return ok({item:{...run,status:"cancelled"}});}
    return ok([]);
  });
  await page.goto("/ai/reports?run="+run.id);
  await page.getByRole("button",{name:"Load status"}).click();
  await expect(page.getByText(/Cancel this quote and create a new one/)).toBeVisible();
  await expect(page.getByLabel(/I approve AI/)).toBeDisabled();
  await expect(page.getByRole("button",{name:/Pay and run/})).toBeDisabled();
  await page.getByRole("button",{name:"Cancel order"}).click();
  await expect(page.getByRole("button",{name:"New report"})).toBeVisible();
  expect([cancels,payments]).toEqual([1,0]);
});
