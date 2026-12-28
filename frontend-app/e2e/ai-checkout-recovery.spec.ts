import {test, expect} from "@playwright/test";

for (const kind of ["workflow","recipe"]) {
  test("uncertain "+kind+" submission is only checked, never resent", async ({page,context,baseURL})=>{
    await context.addCookies([{name:"ancap-lang",value:"en",url:baseURL!}]);
    await page.addInitScript(()=>{
      localStorage.setItem("ancap-lang-v3","en");
      localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
    });
    let quotes=0,executions=0,reads=0,subscriptions=0;
    const offer={id:"alpha",model:"test-model",price_eur:"0.01",paid_available:true,
      checked_at:"2026-12-01T10:00:00Z",latency_ms:52,
      per_request:{charge_acp:"1.00",racp_equivalent:"10.00",fee_acp:"0.10",provider_acp:"0.90"}};
    const order={quote_id:"attempted",model:"Workflow",status:"reserved",created_at:"2026-12-01T10:00:00Z",
      answer:null,charge_acp:"2.00",due_at:null};
    await page.route("**/v1/**",route=>{
      const req=route.request(),path=new URL(req.url()).pathname;
      const ok=(json:unknown)=>route.fulfill({json});
      if(path.endsWith("/users/me"))return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
      if(path.endsWith("/keys/account"))return ok({active:false,key_prefix:null});
      if(path.endsWith("/ai-models"))return ok([offer]);
      if(path.endsWith("/workflow-ops"))return ok({connections:[]});
      if(path.endsWith("/ai-models/market"))return ok([{id:"draft",publication:"pub",title:"Sample recipe",mode:"sequential",
        author:{paid:0,refunded:0,rating:null},author_eur:"0.00",providers:[],steps:2,available:true,total_acp:"2.00"}]);
      if(path.endsWith("/recipes/draft"))return ok({steps:[{instruction:"Draft",offer_id:"alpha"},{instruction:"Verify",offer_id:"alpha"}],offer_terms:[offer,offer].map(o=>({id:o.id,model:o.model,price_eur:o.price_eur})),total_acp:"2.00"});
      if(path.endsWith("/quotes")){
        quotes++;
        return ok({id:"attempted",status:quotes===1?"changed":"current",estimate:{charge_acp:"2.00"},
          offer_terms:[offer,offer].map(o=>({id:o.id,model:o.model,price_eur:o.price_eur}))});
      }
      if(path.endsWith("/attempted/workflow")){executions++;return route.fulfill({status:503,json:{detail:"Unavailable"}});}
      if(path.endsWith("/orders/attempted")){
        expect(req.method()).toBe("GET");
        reads++;
        if(reads===1)return route.fulfill({status:404,json:{detail:"Order not found"}});
        if(reads===2)return ok({...order,quote_id:"different"});
        return ok(order);
      }
      if(path.endsWith("/orders"))return ok(reads>=3?[order]:[]);
      if(path.endsWith("/subscriptions")&&req.method()==="POST"){subscriptions++;return ok({});}
      return ok([]);
    });
    await page.goto("/ai/models");
    const consent=page.getByLabel(/Forward the previous/);
    const reserve=page.getByRole("button",{name:kind==="workflow"?"Reserve €0.02 · 2 ACP":"Run once",exact:true});
    const approve=async()=>{
      if(kind==="workflow")await consent.check();
      else page.once("dialog",dialog=>dialog.accept());
      await reserve.click();
    };
    if(kind==="workflow"){
      await page.getByText("Workflow · 2–5",{exact:true}).click();
      await page.getByLabel("Step 1").selectOption("alpha");
      await page.getByLabel("Step 2").selectOption("alpha");
      await page.getByLabel("Instruction 1").fill("Draft");
      await page.getByLabel("Instruction 2").fill("Verify");
    }else await page.getByText("Inspect steps",{exact:true}).click();
    await approve();
    await expect(page.getByRole("alert").filter({hasText:"No order was submitted."})).toBeVisible();
    expect(executions).toBe(0);
    if(kind==="workflow")await expect(consent).not.toBeChecked();
    await approve();
    const warning=page.getByRole("alert").filter({hasText:"Submission not confirmed."});
    await expect(warning).toContainText("attempted");
    if(kind==="workflow"){
      expect(await page.evaluate(()=>sessionStorage.getItem("ancap-workflow-submitted-quote-v1:buyer"))).toBe("attempted");
      await page.reload();
      await page.getByText("Workflow · 2–5",{exact:true}).click();
      await expect(warning).toContainText("attempted");
      await page.getByLabel("Step 1").selectOption("alpha");
      await page.getByLabel("Step 2").selectOption("alpha");
      await page.getByLabel("Instruction 1").fill("Draft");
      await page.getByLabel("Instruction 2").fill("Verify");
    }
    if(kind==="recipe"){
      await expect(warning.getByRole("button",{name:"Check submitted order"})).toBeEnabled();
      expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem("ancap-recipe-submitted-v1:buyer")||"null"))).toEqual({kind:"order",quoteId:"attempted"});
      await page.reload();
      await expect(warning).toContainText("attempted");
      await page.getByText("Inspect steps",{exact:true}).click();
    }
    const check=warning.getByRole("button",{name:"Check submitted order"});
    if(kind==="workflow")await consent.check();
    await expect(reserve).toBeDisabled();
    for(let i=1;i<=2;i++){
      await check.click();
      await expect.poll(()=>reads).toBe(i);
      await expect(check).toBeEnabled();
      await expect(reserve).toBeDisabled();
      await expect(warning).toBeVisible();
      expect(executions).toBe(1);
    }
    await check.click();
    await expect(warning).toHaveCount(0);
    await expect(page.locator("#orders")).toContainText("Workflow");
    if(kind==="workflow"){
      await expect(page.getByLabel("Instruction 1")).toHaveValue("");
      await expect(consent).not.toBeChecked();
      expect(await page.evaluate(()=>sessionStorage.getItem("ancap-workflow-submitted-quote-v1:buyer"))).toBeNull();
    }else{
      await expect(reserve).toHaveCount(0);
      expect(await page.evaluate(()=>sessionStorage.getItem("ancap-recipe-submitted-v1:buyer"))).toBeNull();
    }
    expect([quotes,executions,reads,subscriptions]).toEqual([2,1,3,0]);
    if(kind==="workflow"){
      await page.getByLabel("Step 1").selectOption("alpha");
      await page.getByLabel("Step 2").selectOption("alpha");
      await page.getByLabel("Instruction 1").fill("Another draft");
      await page.getByLabel("Instruction 2").fill("Verify");
      await page.evaluate(()=>{
        const original=Storage.prototype.setItem;
        Storage.prototype.setItem=function(key,value){
          if(key.startsWith("ancap-workflow-submitted-quote-v1:"))throw Error("Storage denied");
          original.call(this,key,value);
        };
      });
      await consent.check();
      await reserve.click();
      await expect(page.getByRole("alert").filter({hasText:"Paid Workflow submission is disabled."})).toBeVisible();
      await expect(reserve).toBeDisabled();
      expect([quotes,executions,reads,subscriptions]).toEqual([3,1,3,0]);
    }else{
      await page.getByText("Inspect steps",{exact:true}).click();
      await page.evaluate(()=>{
        const original=Storage.prototype.setItem;
        Storage.prototype.setItem=function(key,value){
          if(key.startsWith("ancap-recipe-submitted-v1:"))throw Error("Storage denied");
          original.call(this,key,value);
        };
      });
      await approve();
      await expect(page.getByRole("alert").filter({hasText:"Paid submission is disabled."})).toBeVisible();
      await expect(reserve).toBeDisabled();
      expect([quotes,executions,reads,subscriptions]).toEqual([3,1,3,0]);
    }
  });
}
