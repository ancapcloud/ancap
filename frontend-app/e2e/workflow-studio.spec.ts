import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

const owner = "11111111-1111-4111-8111-111111111111";
const project = { id: "22222222-2222-4222-8222-222222222222", owner_user_id: owner, members: {}, name: "Agency", context: { text: "Brand evidence" }, retention_days: 30 };

test.beforeEach(async ({ page, context }) => {
  await context.addCookies([{ name: "ancap-lang", value: "en", url: test.info().project.use.baseURL as string }]);
  await page.addInitScript(() => {
    localStorage.setItem("ancap-lang-v3", "en");
    localStorage.setItem("ancap_cookie_consent_v1", JSON.stringify({ necessary: true, analytics: false, marketing: false }));
  });
});

test("Studio queues only confirmed text instructions and displays the buyer result", async ({page})=>{
  let submitted=false;
  await page.route("**/v1/**",route=>{
    const path=new URL(route.request().url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if(path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if(path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if(path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[],runs:[]});
    if(path.endsWith("/ai-models")) return ok(["alpha","beta"].map(id=>({id,model:"text",paid_available:true,price_eur:"0.15"})));
    if(path.endsWith("/ai-models/quotes")) return ok({id:"order",status:"current",estimate:{charge_acp:"30.00"},offer_terms:["alpha","beta"].map(id=>({id,model:"text",price_eur:"0.15"}))});
    if(path.endsWith("/compute/orders")) return ok({items:[{id:"result-id",status:"paid",operation:"lengths",counts:{4:3}}]});
    if(path.endsWith("/order/workflow")){
      const body=route.request().postDataJSON();
      expect(body.compute_order_id).toBe("result-id");
      expect(body.steps).toEqual([{offer_id:"alpha",instruction:"Draft",fallback_id:null},{offer_id:"beta",instruction:"Verify",fallback_id:null}]);
      expect(JSON.stringify(body)).not.toContain("Brand evidence");
      submitted=true;
      return ok({quote_id:"order",status:"reserved"});
    }
    if(path.endsWith("/orders") && submitted) return ok([{quote_id:"order",status:"review",answer:"Verified report",model:"text",charge_acp:"30.00",created_at:"2026-12-01T10:00:00Z"}]);
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:"Add step",exact:true}).click();
  await page.getByLabel("Step model 1").selectOption("alpha");
  await page.getByLabel("Step model 2").selectOption("beta");
  await page.getByText("Workflow · 2 · 30 ACP").click();
  await page.getByLabel("Instruction 1").fill("Draft");
  await page.getByLabel("Instruction 2").fill("Verify");
  await page.getByRole("button",{name:/Attach verified/}).click();
  await page.getByLabel("Attach verified Compute result").selectOption("result-id");
  const reserve=page.getByRole("button",{name:/Reserve €0.30/});
  await expect(reserve).toBeDisabled();
  await page.getByLabel(/Forward the previous/).check();
  await reserve.click();
  await expect(page.locator("#orders")).toContainText("Verified report");
});

test("Studio explains authentication and mobile has no horizontal overflow", async ({ page }) => {
  await page.route("**/v1/users/me", route => route.fulfill({ status: 401, json: { detail: "Sign in" } }));
  await page.route("**/v1/workflow-ops/capabilities", route => route.fulfill({ json: { workflow_slugs: ["token-listing-pack"] } }));
  await page.route("**/v1/workflow-store/templates", route => route.fulfill({ json: { items: [{ slug: "token-listing-pack", title: "Listing pack", price: { amount: "10", currency: "ACP" } }] } }));
  await page.setViewportSize({ width: 390, height: 844 });
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/ai/studio");
  await expect(page.getByRole("heading", { name: "Workflow Studio", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in to use the workspace" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.goto("/docs/workflow-operations");
  await expect(page.getByRole("link", { name: "Download Python example" })).toHaveAttribute("href", /ancap-workflow-example\.py$/);
  expect(errors).toEqual([]);
});

test("import preserves step inputs and extra context; publishing alone cannot spend", async ({ page }) => {
  const definition = { name: "Agency report", project_id: project.id, steps: [{ slug: "token-listing-pack", inputs: { audience: "Founders" } }], inputs: { project_name: "Agency", task_description: "Review context", custom_field: "Keep me", language: "de" }, coin_ids: [], require_review: true, connection_ids: [], provider_connection_id: null, test_cases: [{name:"Brand",required_text:["first, exact phrase"]},{name:"Sources",required_text:["second","third"]}] };
  const automation = { id: "33333333-3333-4333-8333-333333333333", owner_user_id: owner, project_id: project.id, name: definition.name, versions: [{ version: 1, definition, hash: "fixture" }, { version: 2, definition: {...definition,name:"Second version"}, hash: "fixture2" }], published_version: 2, enabled: false, interval_minutes: 1440, monthly_budget_acp: "0", spent_acp: "0" };
  const writes: unknown[] = [];
  const exports: string[] = [];
  const offerId = "44444444-4444-4444-8444-444444444444";
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/ai-providers")) return route.fulfill({ json: [{id:offerId, status:"verified", model:"own-model"}] });
    if (path.endsWith("/ai-models")) return route.fulfill({ json: [{id:"55555555-5555-4555-8555-555555555555", model:"other-model", price_eur:"0.15"}] });
    if (path.endsWith("/ai-models/estimate")) {
      expect(route.request().postDataJSON()).toEqual({offer_ids:["55555555-5555-4555-8555-555555555555"],rows:1});
      return route.fulfill({json:{requests:1,price_eur:"0.15",charge_acp:"15.00",fee_acp:"1.50",provider_acp:"13.50",racp_equivalent:"150.00"}});
    }
    if (path.endsWith("/users/me")) return route.fulfill({ json: { id: owner, email: "ui-fixture@example.test", display_name: "UI fixture" } });
    if (path.endsWith("/workflow-ops/capabilities")) return route.fulfill({ json: { workflow_slugs: ["token-listing-pack"] } });
    if (path.endsWith("/workflow-store/templates")) return route.fulfill({ json: { items: [{ slug: "token-listing-pack", title: "Listing pack", price: { amount: "10", currency: "ACP" } }] } });
    if (path.endsWith("/workflow-ops")) return route.fulfill({ json: { user_id: owner, is_operator: false, projects: [project], connections: [], automations: [automation], runs: [] } });
    if (path.endsWith("/export")) {
      exports.push(new URL(route.request().url()).searchParams.get("version") || "missing");
      return route.fulfill({ json: { format: "ancap-workflow-plan/v1", definition } });
    }
    if (route.request().method() === "POST") { writes.push(route.request().postDataJSON()); return route.fulfill({ json: automation }); }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/ai/studio");
  await page.getByRole("button", { name: "Builder", exact: true }).click();
  await page.getByRole("button", { name: "Agency report", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Queue paid run/ })).toBeDisabled();
  await expect(page.getByLabel("Version", {exact:true})).toHaveValue("2");
  await page.getByLabel("Version", {exact:true}).selectOption("1");
  const comparison=page.locator("#studio-version-comparison");
  await comparison.locator("summary").click();
  await expect(comparison).toContainText("Published version 2 → Selected version 1");
  await expect(comparison.getByText("Name · Changed",{exact:true})).toBeVisible();
  await expect(comparison.getByText("Workflow inputs · Unchanged",{exact:true})).toBeVisible();
  await expect(comparison.getByText("Step 1 · Unchanged",{exact:true})).toBeVisible();
  await expect(comparison).not.toContainText("Keep me");
  expect(writes).toEqual([]);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", {name:"Download",exact:true}).click();
  expect((await downloadPromise).suggestedFilename()).toBe("ancap-workflow-plan-v1.json");
  expect(exports).toEqual(["1"]);
  await expect(page.getByRole("button", {name:"Download",exact:true})).toBeEnabled();
  expect(writes).toEqual([]);
  const imported = {...definition, steps: [{...definition.steps[0], model_offer_id: offerId}]};
  await page.getByLabel("Import workflow plan", { exact: true }).setInputFiles({ name: "plan.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ format: "ancap-workflow-plan/v1", definition: imported })) });
  const planPreview=page.locator("#studio-plan-import");
  await expect(planPreview.getByRole("status")).toContainText("Review the imported plan");
  await planPreview.getByText("Show exact imported inputs and checks").click();
  await expect(planPreview.locator("pre")).toContainText("Founders");
  await expect(planPreview.locator("pre")).not.toContainText(offerId);
  await expect(planPreview.locator("pre")).not.toContainText(project.id);
  await expect(page.getByLabel("Automation name")).toHaveValue("Agency report");
  await planPreview.getByRole("button",{name:"Replace editor with imported plan",exact:true}).click();
  const model = (n: number) => page.getByRole("combobox", {name: "Step model " + n});
  await expect(model(1)).toHaveValue("");
  await expect(page.getByLabel("Workflow language")).toHaveValue("de");
  await model(1).selectOption(offerId);
  await page.getByRole("button", {name:"Add step", exact:true}).click();
  await model(2).selectOption("55555555-5555-4555-8555-555555555555");
  await expect(page.getByText(/External offers cannot be published/)).toBeVisible();
  await page.getByRole("button", {name:/Estimate external model fees/}).click();
  await expect(page.getByText(/Provider share · 13.50 ACP/)).toBeVisible();
  await page.getByRole("button", {name:"↑ 2"}).click();
  await expect(model(2)).toHaveValue(offerId);
  await page.getByRole("button", {name:"Remove", exact:true}).first().click();
  await expect(model(1)).toHaveValue(offerId);
  await expect(page.getByText(/Provider share · 13.50 ACP/)).toHaveCount(0);
  await page.getByLabel("Automation name").fill("Unsaved Agency draft");
  const qualityPreview=page.locator("#studio-quality-preview");
  await qualityPreview.getByLabel("Sample result for local check").fill("first, exact phrase ORIGINAL_PRIVATE_SAMPLE_SENTINEL");
  await qualityPreview.getByRole("button",{name:"Compare with revised result",exact:true}).click();
  const qualityCompare=page.getByRole("region",{name:"Before / after criteria comparison"});
  await qualityCompare.getByLabel("Revised result for local check").fill("second third REVISED_PRIVATE_SAMPLE_SENTINEL");
  await expect(qualityCompare).toContainText("Newly passing: 1");
  await expect(qualityCompare).toContainText("Newly failing: 1");
  const observed=qualityCompare.getByRole("region",{name:"Optional observed run measurements"});
  await observed.getByLabel("Original: Elapsed time (seconds)",{exact:true}).fill("86754.321");
  await observed.getByLabel("Revised: Elapsed time (seconds)",{exact:true}).fill("12345.678");
  await observed.getByLabel("Original: Actual cost",{exact:true}).fill("87654.12345678");
  await observed.getByLabel("Revised: Actual cost",{exact:true}).fill("23456.12345678");
  await expect(observed).toContainText("Cost change (after − before): −64198 EUR");
  const reportDownloadPromise=page.waitForEvent("download");
  await qualityCompare.getByRole("button",{name:"Download local evaluation summary",exact:true}).click();
  const reportDownload=await reportDownloadPromise;
  expect(reportDownload.suggestedFilename()).toBe("ancap-studio-local-evaluation-v1.json");
  const rawEvaluation=await readFile((await reportDownload.path())!,"utf8");
  const evaluation=JSON.parse(rawEvaluation);
  expect(evaluation).toMatchObject({
    schema:"ancap.studio.local-evaluation.v1",verified:false,
    criteria:{groups:{newly_matching:1,newly_missing:1,still_matching:0,still_missing:0}},
    elapsed_seconds:{before:{status:"valid",value:"86754.321"},after:{status:"valid",value:"12345.678"},after_minus_before:"-74408.643"},
    total_cost:{before:{status:"valid",value:"87654.12345678",currency:"EUR"},after:{status:"valid",value:"23456.12345678",currency:"EUR"},after_minus_before:"-64198",delta_currency:"EUR"},
  });
  for(const secret of ["ORIGINAL_PRIVATE_SAMPLE_SENTINEL","REVISED_PRIVATE_SAMPLE_SENTINEL","first, exact phrase","second third",project.id,offerId,"Unsaved Agency draft","Keep me"]) expect(rawEvaluation).not.toContain(secret);
  expect(writes).toEqual([]);
  const draftDownloadPromise=page.waitForEvent("download");
  await page.getByRole("button",{name:"Download editor draft",exact:true}).click();
  const draftDownload=await draftDownloadPromise;
  expect(draftDownload.suggestedFilename()).toBe("ancap-workflow-draft.json");
  const rawDraft=await readFile((await draftDownload.path())!,"utf8");
  const portable=JSON.parse(rawDraft);
  expect(portable).toMatchObject({format:"ancap-workflow-plan/v1",definition:{
    name:"Unsaved Agency draft",project_id:"",steps:[{slug:"token-listing-pack",inputs:{audience:"Founders"}}],
    inputs:{custom_field:"Keep me",language:"de",task_description:"Review context"},
    connection_ids:[],provider_connection_id:null,test_cases:definition.test_cases,
  }});
  expect(portable.definition.steps[0]).not.toHaveProperty("model_offer_id");
  expect(rawDraft).not.toContain(offerId);
  expect(rawDraft).not.toContain(project.id);
  expect(rawDraft).not.toContain("Brand evidence");
  expect(rawDraft).not.toContain("ORIGINAL_PRIVATE_SAMPLE_SENTINEL");
  expect(rawDraft).not.toContain("REVISED_PRIVATE_SAMPLE_SENTINEL");
  const localStorageSnapshot=await page.evaluate(()=>JSON.stringify([Object.entries(localStorage),Object.entries(sessionStorage)]));
  expect(localStorageSnapshot).not.toContain("ORIGINAL_PRIVATE_SAMPLE_SENTINEL");
  expect(localStorageSnapshot).not.toContain("REVISED_PRIVATE_SAMPLE_SENTINEL");
  for(const measurement of ["86754.321","12345.678","87654.12345678","23456.12345678"]) {
    expect(rawDraft).not.toContain(measurement);
    expect(localStorageSnapshot).not.toContain(measurement);
  }
  expect(writes).toEqual([]);
  expect(exports).toEqual(["1"]);
  const projectField=page.getByRole("combobox",{name:"Project",exact:true});
  // Import keeps the selected project, while portable export intentionally
  // removes its ID. Switch away from that real selection, then restore it.
  await expect(projectField).toHaveValue(project.id);
  await projectField.selectOption("");
  await expect(projectField).toHaveValue("");
  await expect(qualityPreview.getByLabel("Sample result for local check")).toHaveValue("");
  await expect(qualityCompare).toHaveCount(0);
  await projectField.selectOption(project.id);
  await expect(projectField).toHaveValue(project.id);
  await expect(qualityPreview.getByLabel("Sample result for local check")).toHaveValue("");
  await expect(qualityCompare).toHaveCount(0);
  // A malformed replacement may not silently change the current editor.
  const importPlan = page.getByLabel("Import workflow plan",{exact:true});
  await importPlan.setInputFiles({
    name:"ambiguous-plan.json",mimeType:"application/json",
    buffer:Buffer.from(rawDraft.replace('"name": "Unsaved Agency draft"', '"name": "Lost draft", "name": "Changed draft"')),
  });
  await expect(page.getByText(/Plan contains duplicate JSON keys/)).toBeVisible();
  await expect(page.getByLabel("Automation name")).toHaveValue("Unsaved Agency draft");
  await expect(model(1)).toHaveValue(offerId);
  await importPlan.setInputFiles({
    name:"lossy-plan.json",mimeType:"application/json",
    buffer:Buffer.from(JSON.stringify({...portable,definition:{...portable.definition,coin_ids:["bitcoin, ethereum"]}})),
  });
  await expect(page.getByText(/Invalid workflow plan fields/)).toBeVisible();
  await expect(page.getByLabel("Automation name")).toHaveValue("Unsaved Agency draft");
  await expect(model(1)).toHaveValue(offerId);
  expect(writes).toEqual([]);
  // Reproduce a file read which finishes after the user edits the draft.
  await page.evaluate(() => {
    const native=File.prototype.arrayBuffer;
    File.prototype.arrayBuffer=async function() {
      if (this.name==="slow-plan.json") {
        await new Promise<void>(resolve => { (window as any).releasePlanRead=resolve; });
      }
      const bytes=await native.call(this);
      if (this.name==="slow-plan.json") (window as any).slowPlanReadComplete=true;
      return bytes;
    };
  });
  await importPlan.setInputFiles({
    name:"slow-plan.json",mimeType:"application/json",buffer:Buffer.from(rawDraft),
  });
  await expect(planPreview.getByRole("status")).toContainText("Reading workflow plan");
  await page.getByLabel("Automation name").fill("Later edit");
  await expect(planPreview.getByRole("status")).toContainText("The editor changed");
  await page.evaluate(() => (window as any).releasePlanRead());
  await expect.poll(() => page.evaluate(() => (window as any).slowPlanReadComplete)).toBe(true);
  await expect(planPreview.getByRole("button",{name:"Replace editor with imported plan",exact:true})).toHaveCount(0);
  await expect(page.getByLabel("Automation name")).toHaveValue("Later edit");
  await expect(model(1)).toHaveValue(offerId);

  const file={name:"ancap-workflow-draft.json",mimeType:"application/json",buffer:Buffer.from(rawDraft)};
  await importPlan.setInputFiles(file);
  await expect(planPreview.getByRole("status")).toContainText("Review the imported plan");
  await expect(page.getByLabel("Automation name")).toHaveValue("Later edit");
  await expect(model(1)).toHaveValue(offerId);
  await planPreview.getByRole("button",{name:"Discard import",exact:true}).click();
  await expect(planPreview).toHaveCount(0);
  await expect(page.getByLabel("Automation name")).toHaveValue("Later edit");
  // The same file can be selected again. An editor change also revokes a
  // completed preview, not just a pending read.
  await importPlan.setInputFiles(file);
  await expect(planPreview.getByRole("status")).toContainText("Review the imported plan");
  await page.getByLabel("Automation name").fill("Another edit");
  await expect(planPreview.getByRole("status")).toContainText("The editor changed");
  await expect(planPreview.getByRole("button",{name:"Replace editor with imported plan",exact:true})).toHaveCount(0);
  await importPlan.setInputFiles(file);
  await expect(planPreview.getByRole("status")).toContainText("Review the imported plan");
  expect(writes).toEqual([]);
  await planPreview.getByRole("button",{name:"Replace editor with imported plan",exact:true}).click();
  await expect(page.getByLabel("Automation name")).toHaveValue("Unsaved Agency draft");
  await expect(model(1)).toHaveValue("");
  await model(1).selectOption(offerId);
  await expect(page.getByRole("button", { name: "Save", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  const saved = writes[0] as typeof definition;
  expect(saved.name).toBe("Unsaved Agency draft");
  expect(saved.steps[0]).toHaveProperty("model_offer_id", offerId);
  expect(saved.steps[0].inputs.audience).toBe("Founders");
  expect(saved.inputs.custom_field).toBe("Keep me");
  expect(saved.inputs.language).toBe("de");
  expect(saved.require_review).toBe(true);
  expect(saved.test_cases).toEqual(definition.test_cases);
  const cases=page.locator("#studio-quality-cases");
  await expect(cases.getByLabel("Required phrase 1.1")).toHaveValue("first, exact phrase");
  await expect(cases.getByLabel("Group name 2")).toHaveValue("Sources");
  await cases.getByLabel("Required phrase 1.1").fill(" first, exact phrase ");
  await cases.getByRole("button",{name:"Add phrase 1",exact:true}).click();
  await expect(page.getByRole("button",{name:"Save",exact:true})).toBeDisabled();
  await expect(page.getByRole("button",{name:"Download editor draft",exact:true})).toBeDisabled();
  await cases.getByLabel("Required phrase 1.2").fill("literal, comma");
  await cases.getByRole("button",{name:"Add test group",exact:true}).click();
  await cases.getByLabel("Group name 3").fill("Temporary");
  await cases.getByRole("button",{name:"Remove test group 3",exact:true}).click();
  await expect(cases.getByLabel("Group name 2")).toHaveValue("Sources");
  await expect(cases.getByLabel("Required phrase 2.2")).toHaveValue("third");
  await expect(writes).toHaveLength(1);
  await page.getByRole("button",{name:"Save",exact:true}).click();
  await expect.poll(()=>writes.length).toBe(2);
  expect((writes[1] as typeof definition).test_cases).toEqual([
    {name:"Brand",required_text:[" first, exact phrase ","literal, comma"]},
    definition.test_cases[1],
  ]);

});

test("Studio distinguishes editor changes from saved and published revisions", async ({page}) => {
  const definition={name:"Editor status report",project_id:project.id,steps:[{slug:"token-listing-pack",inputs:{}}],inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
  const automation={id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,versions:[{version:1,definition,hash:"first"},{version:2,definition:{...definition,name:"Second saved"},hash:"second"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"};
  const writes:{path:string;body:unknown}[]=[];
  await page.route("**/v1/**",route=>{
    const path=new URL(route.request().url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if(path.endsWith("/workflow-ops/capabilities"))return ok({workflow_slugs:["token-listing-pack"]});
    if(path.endsWith("/workflow-store/templates"))return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if(path.endsWith("/workflow-ops"))return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if(route.request().method()==="POST"){
      const body=route.request().postDataJSON();writes.push({path,body});
      if(path.endsWith("/versions")){automation.versions.push({version:3,definition:body,hash:"third"});return ok(automation);}
      if(path.endsWith("/publish")){automation.published_version=body.version;return ok(automation);}
    }
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  const status=page.locator("#studio-editor-status");
  await expect(status).toContainText("New editor draft");
  await page.getByRole("button",{name:definition.name,exact:true}).click();
  await expect(status).toContainText("Editor matches saved version 1");
  const name=page.getByLabel("Automation name");
  await name.fill("Edited report");
  await expect(status).toContainText("Unsaved editor changes");
  await name.fill(definition.name);
  await expect(status).toContainText("Editor matches saved version 1");
  await page.getByLabel("Version",{exact:true}).selectOption("2");
  await expect(status).toContainText("Editor matches saved version 2");
  await page.getByLabel("Workflow language").selectOption("de");
  await expect(status).toContainText("Unsaved editor changes");
  expect(writes).toEqual([]);
  await page.getByRole("button",{name:"Publish / Select / roll back",exact:true}).click();
  await expect(page.getByText(/Paid run uses saved published version 2/)).toBeVisible();
  await expect(status).toContainText("Unsaved editor changes");
  expect(writes[0].body).toEqual({version:2});
  await page.getByRole("button",{name:"Save",exact:true}).click();
  await expect(status).toContainText("Editor matches saved version 3");
  await expect(page.getByText(/Paid run uses saved published version 2/)).toBeVisible();
  expect(writes).toHaveLength(2);
  expect(writes[1].body).toMatchObject({name:"Second saved",inputs:{language:"de"}});
});

test("manual runs show the published version and require fresh consent", async ({page}) => {
  const definition = { name: "Published report", project_id: project.id, steps: [{slug:"token-listing-pack",inputs:{}}], inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[] };
  const automation = { id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,versions:[{version:1,definition,hash:"first"}, {version:2,definition:{...definition,steps:[...definition.steps,...definition.steps]},hash:"second"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0" };
  const queued: unknown[] = [];
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json:unknown) => route.fulfill({json});
    if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if (path.endsWith("/publish")) {automation.published_version=2; return ok(automation);}
    if (path.endsWith("/runs") && route.request().method()==="POST") {
      const body=route.request().postDataJSON(); queued.push(body);
      return ok({id:"44444444-4444-4444-8444-444444444444",request_id:body.idempotency_key,owner_user_id:owner,automation_id:automation.id,
        kind:body.kind,state:"queued",version:body.expected_version,rows:1,max_cost_acp:body.max_cost_acp});
    }
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:definition.name,exact:true}).click();
  await expect(page.getByText(/Paid run uses saved published version 1.*10 ACP/)).toBeVisible();
  const maxCost=page.getByLabel("Maximum total cost (ACP)");
  const consent=page.getByLabel(/I authorize ACP spending/);
  const queue=page.getByRole("button",{name:"Queue paid run",exact:true});
  await maxCost.fill("100");
  await consent.check();
  await expect(queue).toBeEnabled();
  await page.getByLabel("Version",{exact:true}).selectOption("2");
  await expect(page.getByText(/Paid run uses saved published version 1.*10 ACP/)).toBeVisible();
  await expect(consent).not.toBeChecked();
  await consent.check();
  await page.getByRole("button",{name:"Publish / Select / roll back",exact:true}).click();
  await expect(page.getByText(/Paid run uses saved published version 2.*20 ACP/)).toBeVisible();
  await expect(consent).not.toBeChecked();
  await expect(queue).toBeDisabled();
  expect(queued).toHaveLength(0);
  await consent.check();
  await queue.click();
  expect(queued).toHaveLength(1);
  expect(queued[0]).toMatchObject({kind:"manual",max_cost_acp:"100",expected_version:2,rows:[]});
});

test("schedule requires consent to the displayed version and pause never edits its cap", async ({page}) => {
  const definition = {name:"Scheduled report",project_id:project.id,steps:[{slug:"token-listing-pack",inputs:{}}],inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
  const automation = {id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,
    versions:[{version:1,definition,hash:"first"},{version:2,definition:{...definition,name:"Updated"},hash:"second"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0",budget_month:"2026-12"};
  const requests: {path:string,body:unknown}[] = [];
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json:unknown) => route.fulfill({json});
    if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if (path.endsWith("/publish")) {automation.published_version=2;automation.enabled=false;return ok(automation);}
    if (path.endsWith("/schedule")) {
      const body=route.request().postDataJSON(); requests.push({path,body});
      automation.enabled=body.enabled;automation.monthly_budget_acp=body.monthly_budget_acp;automation.interval_minutes=body.interval_minutes;
      return ok(automation);
    }
    if (path.endsWith("/pause")) {requests.push({path,body:route.request().postDataJSON()});automation.enabled=false;return ok(automation);}
    return ok([]);
  });
  await page.clock.install();
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:definition.name,exact:true}).click();
  const cap=page.getByLabel("Monthly spending cap (ACP)");
  const interval=page.getByLabel("Interval (minutes)");
  const consent=page.getByLabel(/I authorize recurring ACP spending/);
  const enable=page.getByRole("button",{name:"Enable schedule",exact:true});
  await expect(page.getByText("Scheduled version 1",{exact:true})).toBeVisible();
  await cap.fill("50");
  await consent.check();
  await expect(enable).toBeEnabled();
  await interval.fill("60");
  await expect(consent).not.toBeChecked();
  await consent.check();
  await cap.fill("75");
  await expect(consent).not.toBeChecked();
  await consent.check();
  await page.getByLabel("Version",{exact:true}).selectOption("2");
  await expect(consent).not.toBeChecked();
  await expect(page.getByText("Scheduled version 1",{exact:true})).toBeVisible();
  await consent.check();
  await page.getByRole("button",{name:"Publish / Select / roll back",exact:true}).click();
  await expect(page.getByText("Scheduled version 2",{exact:true})).toBeVisible();
  await expect(enable).toBeDisabled();
  await expect(consent).not.toBeChecked();
  expect(requests).toHaveLength(0);
  await consent.check();
  await enable.click();
  await expect.poll(()=>requests.length).toBe(1);
  expect(requests[0].body).toEqual({enabled:true,interval_minutes:60,monthly_budget_acp:"75",expected_version:2});
  await expect(cap).toBeDisabled();
  await expect(interval).toBeDisabled();
  const pause=page.getByRole("button",{name:"Pause",exact:true});
  await expect(pause).toBeEnabled();
  await pause.click();
  await expect.poll(()=>requests.length).toBe(2);
  expect(requests[1].path).toMatch(/\/pause$/);
  expect(requests[1].body).toEqual({});
  await expect(cap).toHaveValue("75");
  await expect(interval).toHaveValue("60");
  await expect(enable).toBeDisabled();

  // A spend-only poll must not overwrite an unsaved edit.
  await cap.fill("85");
  await consent.check();
  automation.spent_acp="10";
  await page.clock.fastForward(10_001);
  await expect(page.getByText(/Recorded spend \(UTC month\) \(2026-12\): 10 ACP/)).toBeVisible();
  await expect(cap).toHaveValue("85");
  await expect(consent).toBeChecked();

  // Another tab enables the schedule on different terms.
  automation.enabled=true;
  automation.interval_minutes=120;
  automation.monthly_budget_acp="50";
  await page.clock.fastForward(10_001);
  await expect(cap).toHaveValue("50");
  await expect(interval).toHaveValue("120");
  await expect(cap).toBeDisabled();

  // The scheduler exhausts the cap and pauses without a user action.
  automation.spent_acp="50";
  automation.enabled=false;
  await page.clock.fastForward(10_001);
  await expect(page.getByText(/50 ACP.*Saved monthly cap: 50 ACP.*Paused/)).toBeVisible();
  await expect(cap).toBeEnabled();
  await expect(cap).toHaveValue("50");
  await expect(interval).toHaveValue("120");
  await expect(consent).not.toBeChecked();
  await expect(enable).toBeDisabled();
  expect(requests).toHaveLength(2); // No restart or cap update.
});

test("switching saved plans clears run-only inputs and new drafts require review", async ({page}) => {
  const definition = { name: "First report", project_id: project.id, steps: [{slug:"token-listing-pack",inputs:{}}], inputs:{language:"de"},coin_ids:["bitcoin"],require_review:false,connection_ids:[],provider_connection_id:null,test_cases:[] };
  const makeAutomation = (id: string, name: string, language: string) => ({
    id,owner_user_id:owner,project_id:project.id,name,
    versions:[{version:1,definition:{...definition,name,inputs:{language}},hash:id}],
    published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"
  });
  const automations = [
    makeAutomation("33333333-3333-4333-8333-333333333333","First report","de"),
    makeAutomation("44444444-4444-4444-8444-444444444444","Other report","uk")
  ];
  const writes: unknown[] = [];
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json:unknown) => route.fulfill({json});
    if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations,runs:[]});
    if (route.request().method()==="POST") {writes.push(route.request().postDataJSON()); return ok(automations[0]);}
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:"First report",exact:true}).click();
  const maxCost=page.getByLabel("Maximum total cost (ACP)");
  const review=page.getByLabel("Human review required");
  const language=page.getByLabel("Workflow language");
  const consent=page.getByLabel(/I authorize ACP spending/);
  await expect(review).not.toBeChecked();
  await expect(language).toHaveValue("de");
  await maxCost.fill("100");
  await page.getByLabel("Batch CSV",{exact:true}).setInputFiles({name:"rows.csv",mimeType:"text/csv",buffer:Buffer.from("project_name\nOne\nTwo")});
  await expect(page.getByRole("button",{name:"Remove CSV (2)",exact:true})).toBeVisible();
  await consent.check();
  await page.getByRole("button",{name:"Other report",exact:true}).click();
  await expect(maxCost).toHaveValue("");
  await expect(consent).not.toBeChecked();
  await expect(page.getByRole("button",{name:"Remove CSV (2)",exact:true})).toHaveCount(0);
  await expect(language).toHaveValue("uk");
  const assets = page.getByLabel("Market assets (CoinGecko IDs, optional)");
  await expect(assets).toHaveValue("bitcoin");
  await expect(page.getByRole("button",{name:"Queue paid run",exact:true})).toBeDisabled();
  await page.getByRole("button",{name:"Builder +",exact:true}).click();
  await expect(review).toBeChecked();
  await expect(language).toHaveValue("en");
  await expect(assets).toHaveValue("");
  await page.getByLabel("Automation name").fill("New draft");
  await language.selectOption("ru");
  await page.getByRole("button",{name:"Save",exact:true}).click();
  await expect.poll(()=>writes.length).toBe(1);
  expect(writes[0]).toMatchObject({name:"New draft",inputs:{language:"ru"},coin_ids:[],require_review:true});
});

test("template replacements and explicit clearing remove only affected step overrides", async ({page}) => {
  const definition = {name:"Two steps",project_id:project.id,
    steps:[{slug:"token-listing-pack",inputs:{task_description:"First step only"}},{slug:"token-listing-pack",inputs:{audience:"Second step only"}}],
    inputs:{task_description:"Shared instructions"},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
  const automation = {id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,
    versions:[{version:1,definition,hash:"fixture"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"};
  const writes: unknown[]=[];
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json:unknown) => route.fulfill({json});
    if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack","risk-report"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[
      {slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}},
      {slug:"risk-report",title:"Risk report",price:{amount:"15",currency:"ACP"}}
    ]});
    if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if (route.request().method()==="POST") {writes.push(route.request().postDataJSON());return ok(automation);}
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:"Two steps",exact:true}).click();
  await page.getByText("Step overrides 1",{exact:true}).click();
  await page.getByText(/First step only/).waitFor({state:"visible"});
  await page.getByLabel("Workflow steps 1",{exact:true}).selectOption("risk-report");
  await expect(page.getByText("Step overrides 1",{exact:true})).toHaveCount(0);
  await expect(page.getByText("Step overrides 2",{exact:true})).toBeVisible();
  await page.getByLabel("Workflow steps 1",{exact:true}).selectOption("token-listing-pack");
  await expect(page.getByText("Step overrides 1",{exact:true})).toHaveCount(0);
  await page.getByRole("button",{name:"Save",exact:true}).click();
  await expect.poll(()=>writes.length).toBe(1);
  expect((writes[0] as typeof definition).steps).toEqual([{slug:"token-listing-pack",inputs:{}},{slug:"token-listing-pack",inputs:{audience:"Second step only"}}]);
  expect(writes[0]).toMatchObject({inputs:{task_description:"Shared instructions"}});
  await expect(page.getByRole("button",{name:"Save",exact:true})).toBeEnabled();
  await page.getByText("Step overrides 2",{exact:true}).click();
  await page.getByRole("button",{name:"Clear overrides 2",exact:true}).click();
  await expect(page.getByText("Step overrides 2",{exact:true})).toHaveCount(0);
  await page.getByRole("button",{name:"Save",exact:true}).click();
  await expect.poll(()=>writes.length).toBe(2);
  expect((writes[1] as typeof definition).steps).toEqual([{slug:"token-listing-pack",inputs:{}},{slug:"token-listing-pack",inputs:{}}]);
});

test("review edits stay isolated to their report", async ({ page }) => {
  const runs = ["report-one", "report-two"].map(id => ({ id, owner_user_id: owner, automation_id: null, state: "awaiting_review", kind: "manual", cost_acp: "10", progress: {} }));
  const reviews: { path: string; body: Record<string, unknown> }[] = [];
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/users/me")) return route.fulfill({ json: { id: owner, email: "ui-fixture@example.test" } });
    if (path.endsWith("/workflow-ops/capabilities")) return route.fulfill({ json: { workflow_slugs: [] } });
    if (path.endsWith("/workflow-store/templates")) return route.fulfill({ json: { items: [] } });
    if (path.endsWith("/workflow-ops")) return route.fulfill({ json: { user_id: owner, is_operator: false, projects: [], connections: [], automations: [], runs } });
    if (path.endsWith("/review")) reviews.push({ path, body: route.request().postDataJSON() });
    return route.fulfill({ json: {} });
  });
  await page.goto("/ai/studio");
  await page.getByRole("button", { name: "Runs & review", exact: true }).click();
  const first = page.locator("article").filter({ hasText: "report-one" });
  const second = page.locator("article").filter({ hasText: "report-two" });
  await first.getByLabel("Review note", { exact: true }).fill("Only first report");
  await first.getByLabel("Edited result (optional JSON)", { exact: true }).fill('{"summary":"First edit"}');
  await expect(second.getByLabel("Review note", { exact: true })).toHaveValue("");
  await expect(second.getByLabel("Edited result (optional JSON)", { exact: true })).toHaveValue("");
  await second.getByRole("button", { name: "Reject", exact: true }).click();
  await expect.poll(() => reviews.length).toBe(1);
  expect(reviews[0].path).toMatch(/report-two\/review$/);
  expect(reviews[0].body).toEqual({ decision: "reject", note: "", edited_output: null });
});

for (const kind of ["manual", "batch"] as const) {
  test(`Studio ${kind} response loss locks new submissions until the exact run is found`, async ({page}) => {
    const definition = {name:"Recovery report",project_id:project.id,steps:[{slug:"token-listing-pack",inputs:{}}],inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
    const automation = {id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,
      versions:[{version:1,definition,hash:"first"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"};
    const runId = "44444444-4444-4444-8444-444444444444";
    let key = "", posts = 0, checks = 0;
    await page.route("**/v1/**", async route => {
      const path = new URL(route.request().url()).pathname;
      const ok = (json:unknown) => route.fulfill({json});
      if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
      if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
      if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
      if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
      if (path.endsWith("/runs") && route.request().method()==="POST") {
        posts += 1;
        const body = route.request().postDataJSON();
        expect(body).toMatchObject({kind,expected_version:1,max_cost_acp:"100"});
        expect(body.rows).toHaveLength(kind==="batch"?2:0);
        key = body.idempotency_key;
        // The server could have committed the run before the browser lost the response.
        return route.abort("failed");
      }
      if (path.includes("/runs/by-request/")) {
        expect(route.request().method()).toBe("GET");
        expect(path).toContain(`/automations/${automation.id}/runs/by-request/${key}`);
        checks += 1;
        if (checks===1) return route.fulfill({status:404,json:{detail:"Run not found"}});
        return ok({id:runId,request_id:key,owner_user_id:checks===2?"other":owner,automation_id:automation.id,
          kind,state:"queued",version:1,rows:kind==="batch"?2:1,max_cost_acp:"100.00"});
      }
      return ok([]);
    });
    await page.goto("/ai/studio");
    const builder = page.getByRole("button",{name:"Builder",exact:true});
    await builder.click();
    await page.getByRole("button",{name:definition.name,exact:true}).click();
    await page.getByLabel("Maximum total cost (ACP)").fill("100");
    if (kind==="batch") await page.locator('input[accept=".csv"]').setInputFiles({
      name:"rows.csv",mimeType:"text/csv",buffer:Buffer.from("project_name\nFirst\nSecond"),
    });
    const consent = page.getByLabel(/I authorize ACP spending/);
    // The file input has the same accessible name and role as the batch action.
    const queue = page.locator("button").and(page.getByRole("button",{name:kind==="batch"?"Batch CSV":"Queue paid run",exact:true}));
    await consent.check();
    await queue.click();
    const check = page.getByRole("button",{name:"Check submitted run",exact:true});
    await expect(check).toBeEnabled();
    await expect(consent).toBeDisabled();
    await expect(queue).toBeDisabled();
    expect(posts).toBe(1);
    // Only minimal metadata is persisted before POST, never CSV contents.
    const stored = await page.evaluate(() => JSON.parse(sessionStorage.getItem("ancap-studio-submitted-run-v1:" + "11111111-1111-4111-8111-111111111111") || "null"));
    expect(stored).toEqual({requestId:key,ownerId:owner,automationId:automation.id,
      kind,version:1,rows:kind==="batch"?2:1,maxCost:"100"});
    // Navigation within Studio cannot discard the pending request.
    await page.getByRole("button",{name:"Runs & review",exact:true}).click();
    await builder.click();
    await expect(queue).toBeDisabled();
    // A real page reload resets the draft, not the unresolved paid request.
    await page.reload();
    await expect(check).toBeEnabled();
    await builder.click();
    await page.getByRole("button",{name:definition.name,exact:true}).click();
    await page.getByLabel("Maximum total cost (ACP)").fill("100");
    if (kind==="batch") await page.locator('input[accept=".csv"]').setInputFiles({
      name:"rows.csv",mimeType:"text/csv",buffer:Buffer.from("project_name\nFirst\nSecond"),
    });
    await expect(consent).toBeDisabled();
    await expect(queue).toBeDisabled();
    for (let attempt=0;attempt<2;attempt++) {
      await check.click();
      await expect(check).toBeEnabled();
      await expect(queue).toBeDisabled();
      expect(posts).toBe(1);
    }
    await check.click();
    await expect(check).toHaveCount(0);
    expect(checks).toBe(3);
    expect(posts).toBe(1);
    expect(await page.evaluate(() => sessionStorage.getItem("ancap-studio-submitted-run-v1:" + "11111111-1111-4111-8111-111111111111"))).toBeNull();
    await builder.click();
    await expect(consent).not.toBeChecked();
    await expect(consent).toBeEnabled();
    await expect(queue).toBeDisabled();
  });
}

test("Studio does not send paid manual runs when the recovery record cannot be saved", async ({page}) => {
  const definition = {name:"Storage protection",project_id:project.id,steps:[{slug:"token-listing-pack",inputs:{}}],inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
  const automation = {id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,
    versions:[{version:1,definition,hash:"first"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"};
  let posts = 0;
  await page.addInitScript(() => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = function(key, value) {
      if (key.startsWith("ancap-studio-submitted-run-v1:")) throw new Error("storage write denied");
      original.call(this,key,value);
    };
  });
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const ok = (json:unknown) => route.fulfill({json});
    if (path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if (path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if (path.endsWith("/runs") && route.request().method()==="POST") posts += 1;
    return ok([]);
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:definition.name,exact:true}).click();
  await page.getByLabel("Maximum total cost (ACP)").fill("100");
  const consent = page.getByLabel(/I authorize ACP spending/);
  const queue = page.getByRole("button",{name:"Queue paid run",exact:true});
  await consent.check();
  await queue.click();
  await expect(page.getByRole("status").filter({hasText:"Paid manual and CSV runs are disabled here."}).first()).toBeVisible();
  await expect(consent).toBeDisabled();
  await expect(queue).toBeDisabled();
  expect(posts).toBe(0);
});

test("guest can download and preview a starter without saving, replacing only after confirmation", async ({page}) => {
  const writes:string[] = [];
  const privateReads:string[] = [];
  const sampleLeaks:string[] = [];
  const starter = {id:"listing-pack", title:"Listing pack draft", summary:"Reusable listing answers.",
    steps:[{slug:"token-listing-pack",inputs:{audience:"listing editors"}}],
    test_cases:[{name:"Listing sections",required_text:["Token bio","Listing answers, exact"]}],
    require_review:true,sellable:false,executes:false,connection_ids:[],provider_connection_id:null};
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if((req.url()+String(req.postData()??"")).includes("QUALITY_SAMPLE_SENTINEL")) sampleLeaks.push(path);
    const ok=(json:unknown)=>route.fulfill({json});
    if (req.method()!=="GET") writes.push(path);
    if (path.endsWith("/workflow-ops") || path.endsWith("/ai-providers")) privateReads.push(path);
    if (path.endsWith("/users/me")) return route.fulfill({status:401,json:{}});
    if (path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if (path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if (path.endsWith("/workflow-ops/templates")) return ok({items:[starter]});
    return ok([]);
  });
  await page.goto("/ai/studio");
  const download=page.waitForEvent("download");
  await page.getByRole("button",{name:"Download starter plan",exact:true}).click();
  const file=await download;
  expect(file.suggestedFilename()).toBe("ancap-starter-plan.json");
  const plan=JSON.parse(await readFile((await file.path())!,"utf8"));
  expect(plan).toMatchObject({format:"ancap-workflow-plan/v1",definition:{
    name:starter.title,project_id:"",steps:starter.steps,test_cases:starter.test_cases,
    inputs:{task_description:starter.summary,language:"en"},require_review:true,
    coin_ids:[],connection_ids:[],provider_connection_id:null,
  }});
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByLabel("Automation name").fill("Keep this draft");
  page.once("dialog", dialog=>dialog.dismiss());
  await page.getByRole("button",{name:"Preview in editor",exact:true}).click();
  await expect(page.getByLabel("Automation name")).toHaveValue("Keep this draft");
  page.once("dialog",dialog=>dialog.accept());
  await page.getByRole("button",{name:"Preview in editor",exact:true}).click();
  await expect(page.getByLabel("Automation name")).toHaveValue(starter.title);
  await expect(page.getByLabel("Task description")).toHaveValue(starter.summary);
  await expect(page.getByLabel("Workflow language")).toHaveValue("en");
  await expect(page.getByLabel("Step model 1")).toHaveValue("");
  await expect(page.getByText("New editor draft")).toBeVisible();
  await expect(page.getByRole("button",{name:"Save",exact:true})).toBeDisabled();
  const preview=page.locator("#studio-quality-preview");
  const sample=preview.getByLabel("Sample result for local check");
  await sample.fill('{"text":"TOKEN BIO"}');
  await expect(preview).toContainText("Groups matched: 0/1");
  await expect(preview).toContainText("Missing: Listing answers, exact");
  await sample.fill('{"text":"TOKEN BIO; listing answers, exact"}');
  await expect(preview).toContainText("Groups matched: 1/1");
  const compareButton=preview.getByRole("button",{name:"Compare with revised result",exact:true});
  await compareButton.click();
  const comparison=page.getByRole("region",{name:"Before / after criteria comparison"});
  const revised=comparison.getByLabel("Revised result for local check");
  await expect(comparison).not.toContainText("Newly failing:");
  await revised.fill("TOKEN BIO QUALITY_SAMPLE_SENTINEL");
  await expect(comparison).toContainText("Groups: Before 1/1 · After 0/1");
  await expect(comparison).toContainText("Newly failing: 1");
  await expect(comparison).toContainText("Lost: Listing answers, exact");
  const measurements=comparison.getByRole("region",{name:"Optional observed run measurements"});
  const beforeTime=measurements.getByLabel("Original: Elapsed time (seconds)",{exact:true});
  const afterTime=measurements.getByLabel("Revised: Elapsed time (seconds)",{exact:true});
  const beforeCost=measurements.getByLabel("Original: Actual cost",{exact:true});
  const afterCost=measurements.getByLabel("Revised: Actual cost",{exact:true});
  await expect(measurements).toContainText("Time change (after − before): Two valid measurements required");
  await beforeTime.fill("3.125");
  await afterTime.fill("2,1");
  await beforeCost.fill("0.30000001");
  await afterCost.fill("0.1");
  await expect(measurements).toContainText("Time change (after − before): −1.025 s");
  await expect(measurements).toContainText("Cost change (after − before): −0.20000001 EUR");
  await afterCost.fill("0.000000001");
  await expect(afterCost).toHaveAttribute("aria-invalid","true");
  await expect(measurements).toContainText("Cost change (after − before): Two valid measurements required");
  const revisedCurrency=measurements.getByRole("combobox",{name:"Revised: Currency",exact:true});
  await expect(revisedCurrency).toHaveValue("EUR");
  await revisedCurrency.selectOption("ACP");
  await expect(revisedCurrency).toHaveValue("ACP");
  await expect(afterCost).toHaveValue("");
  await afterCost.fill("0");
  await expect(measurements).toContainText("Different currencies: no cost comparison or conversion.");
  const downloadEvaluation=comparison.getByRole("button",{name:"Download local evaluation summary",exact:true});
  async function readEvaluation() {
    const pending=page.waitForEvent("download");
    await downloadEvaluation.click();
    const file=await pending;
    expect(file.suggestedFilename()).toBe("ancap-studio-local-evaluation-v1.json");
    const raw=await readFile((await file.path())!,"utf8");
    expect(raw).not.toContain("QUALITY_SAMPLE_SENTINEL");
    expect(raw).not.toContain("Listing answers, exact");
    return JSON.parse(raw);
  }
  expect(await readEvaluation()).toMatchObject({total_cost:{delta_status:"different_currencies",after_minus_before:null,delta_currency:null,after:{status:"valid",value:"0",currency:"ACP"}}});
  await revisedCurrency.selectOption("EUR");
  await expect(revisedCurrency).toHaveValue("EUR");
  await afterCost.fill("0");
  await expect(measurements).toContainText("Cost change (after − before): −0.30000001 EUR");
  await sample.fill("TOKEN BIO QUALITY_SAMPLE_SENTINEL");
  await expect(beforeTime).toHaveValue("");
  await expect(beforeCost).toHaveValue("");
  await expect(afterTime).toHaveValue("2,1");
  await expect(afterCost).toHaveValue("0");
  await expect(measurements).toContainText("Time change (after − before): Two valid measurements required");
  await revised.fill("TOKEN BIO; listing answers, exact");
  await expect(afterTime).toHaveValue("");
  await expect(afterCost).toHaveValue("");
  expect(await readEvaluation()).toMatchObject({criteria:{groups:{newly_matching:1,newly_missing:0}},elapsed_seconds:{before:{status:"empty",value:null},after:{status:"empty",value:null},after_minus_before:null},total_cost:{before:{status:"empty",value:null,currency:null},after:{status:"empty",value:null,currency:null},after_minus_before:null}});
  await expect(comparison).toContainText("Groups: Before 0/1 · After 1/1");
  await expect(comparison).toContainText("Newly passing: 1");
  await expect(comparison).toContainText("Gained: Listing answers, exact");
  await sample.fill('{"text":"TOKEN BIO; listing answers, exact"}');
  await expect(comparison).toContainText("Still passing: 1");
  await page.getByLabel("Required phrase 1.2").fill("Different evidence");
  await expect(preview).toContainText("Groups matched: 0/1");
  await expect(preview).toContainText("Missing: Different evidence");
  await expect(comparison).toContainText("Still failing: 1");
  await page.getByLabel("Required phrase 1.2").fill("");
  await expect(preview).toContainText("Complete or remove invalid test groups first.");
  await expect(preview).not.toContainText("Groups matched:");
  await expect(comparison).not.toContainText("Still failing:");
  await expect(comparison).toContainText("Complete or remove invalid test groups first.");
  await sample.fill("中".repeat(21334));
  await expect(preview).toContainText("exceeds 64 KB");
  await expect(sample).toHaveValue("");
  await sample.fill("TOKEN BIO");
  await page.getByLabel("Required phrase 1.2").fill("Listing answers, exact");
  await revised.fill("中".repeat(21334));
  await expect(revised).toHaveValue("");
  await expect(comparison).toContainText("After: Sample or test phrase exceeds 64 KB");
  await expect(downloadEvaluation).toHaveCount(0);
  await expect(comparison).not.toContainText("Newly passing:");
  await revised.fill("TOKEN BIO; Listing answers, exact");
  await expect(comparison).toContainText("Newly passing: 1");
  await preview.getByRole("button",{name:"Close comparison",exact:true}).click();
  await expect(comparison).toHaveCount(0);
  await compareButton.click();
  await expect(revised).toHaveValue("");
  await revised.fill("TOKEN BIO; Listing answers, exact");
  await expect(comparison).toContainText("Newly passing: 1");
  await beforeTime.fill("111.123");
  await afterTime.fill("222.234");
  await page.once("dialog", dialog=>dialog.accept());
  await page.getByRole("button",{name:"Preview in editor",exact:true}).click();
  await expect(sample).toHaveValue("");
  await expect(comparison).toHaveCount(0);
  await expect(preview).toContainText("Paste a nonblank sample to check.");
  expect(sampleLeaks).toEqual([]);
  expect(writes).toEqual([]);
  expect(privateReads).toEqual([]);
});

test("Studio previews exact CSV cells and invalid replacement revokes paid confirmation", async ({page}) => {
  const definition={name:"CSV preview report",project_id:project.id,steps:[{slug:"token-listing-pack",inputs:{}}],inputs:{},coin_ids:[],require_review:true,connection_ids:[],provider_connection_id:null,test_cases:[]};
  const automation={id:"33333333-3333-4333-8333-333333333333",owner_user_id:owner,project_id:project.id,name:definition.name,
    versions:[{version:1,definition,hash:"first"}],published_version:1,enabled:false,interval_minutes:1440,monthly_budget_acp:"0",spent_acp:"0"};
  let posts=0;
  await page.route("**/v1/**",route=>{
    const path=new URL(route.request().url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me")) return ok({id:owner,email:"ui@example.test",display_name:"Owner"});
    if(path.endsWith("/workflow-ops/capabilities")) return ok({workflow_slugs:["token-listing-pack"]});
    if(path.endsWith("/workflow-store/templates")) return ok({items:[{slug:"token-listing-pack",title:"Listing pack",price:{amount:"10",currency:"ACP"}}]});
    if(path.endsWith("/workflow-ops")) return ok({user_id:owner,projects:[project],connections:[],automations:[automation],runs:[]});
    if(route.request().method()==="POST"&&path.endsWith("/runs")) {posts++;return ok({});}
    return ok([]);
  });
  // A deliberately delayed file tests that removing a selection invalidates the read.
  await page.addInitScript(()=>{
    const native=File.prototype.arrayBuffer;
    File.prototype.arrayBuffer=async function(this:File){
      if(this.name==="slow.csv") {
        await new Promise<void>(resolve=>Object.assign(window,{releaseStudioCsvRead:resolve}));
        const result=await native.call(this);
        Object.assign(window,{studioCsvReadFinished:true});
        return result;
      }
      return native.call(this);
    };
  });
  await page.goto("/ai/studio");
  await page.getByRole("button",{name:"Builder",exact:true}).click();
  await page.getByRole("button",{name:definition.name,exact:true}).click();
  await page.getByLabel("Maximum total cost (ACP)").fill("100");
  const file=page.locator('input[accept=".csv"]');
  const consent=page.getByLabel(/I authorize ACP spending/);
  const batch=page.locator("button").and(page.getByRole("button",{name:"Batch CSV",exact:true}));
  const manual=page.getByRole("button",{name:"Queue paid run",exact:true});
  const preview=page.locator("#studio-csv-preview");
  await file.setInputFiles({name:"good.csv",mimeType:"text/csv",buffer:Buffer.from('name,note\n"First, Inc.","line 1\nline 2"\nSecond,')});
  await expect(preview.getByRole("table")).toBeVisible();
  await expect(preview.getByRole("columnheader",{name:"note",exact:true})).toBeVisible();
  await expect(preview.getByRole("cell",{name:"First, Inc.",exact:true})).toBeVisible();
  await expect(preview.getByRole("cell",{name:"line 1 line 2",exact:true})).toBeVisible();
  await expect(preview.getByRole("row")).toHaveCount(3);
  await page.setViewportSize({width:390,height:844});
  expect(await preview.evaluate(el=>el.getBoundingClientRect().right<=innerWidth)).toBe(true);
  await page.setViewportSize({width:1280,height:800});
  await consent.check();
  await expect(batch).toBeEnabled();
  await file.setInputFiles({name:"bad.csv",mimeType:"text/csv",buffer:Buffer.from('name,note\n"Wrong"x,other')});
  await expect(preview.getByRole("status")).toContainText("CSV could not be imported");
  await expect(preview.getByRole("cell",{name:"First, Inc.",exact:true})).toBeVisible();
  await expect(consent).not.toBeChecked();
  await expect(consent).toBeDisabled();
  await expect(batch).toBeDisabled();
  await expect(manual).toHaveCount(0);
  await file.setInputFiles({name:"valid.csv",mimeType:"text/csv",buffer:Buffer.from("name,note\nReplacement,actual")});
  await expect(preview.getByRole("cell",{name:"Replacement",exact:true})).toBeVisible();
  await expect(preview.getByRole("cell",{name:"First, Inc.",exact:true})).toHaveCount(0);
  await expect(consent).not.toBeChecked();
  await expect(batch).toBeDisabled();
  await consent.check();
  await file.setInputFiles({name:"slow.csv",mimeType:"text/csv",buffer:Buffer.from("name,note\nNever restore,late")});
  await expect(preview.getByRole("status")).toContainText("Reading CSV");
  await expect(batch).toBeDisabled();
  await expect(consent).not.toBeChecked();
  await preview.getByRole("button",{name:"Remove CSV (1)",exact:true}).click();
  await expect(preview).toHaveCount(0);
  // Resolve the pending read only after clearing; it must not repopulate the editor.
  await page.evaluate(()=>(window as unknown as {releaseStudioCsvRead:()=>void}).releaseStudioCsvRead());
  await page.waitForFunction(()=>(window as unknown as {studioCsvReadFinished?:boolean}).studioCsvReadFinished===true);
  await expect(preview).toHaveCount(0);
  await expect(manual).toBeDisabled();
  await expect(consent).not.toBeChecked();
  await consent.check();
  await expect(manual).toBeEnabled();
  expect(posts).toBe(0);
  expect(await page.evaluate(()=>JSON.stringify(sessionStorage))).not.toContain("First, Inc.");
});
