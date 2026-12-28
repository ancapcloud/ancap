import {test, expect} from "@playwright/test";

test("inspected recipe terms must match each quote before execution",async({page,context,baseURL})=>{
  await context.addCookies([{name:"ancap-lang",value:"en",url:baseURL!}]);
  await page.addInitScript(()=>{
    localStorage.setItem("ancap-lang-v3","en");
    localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
  });
  const terms=[{id:"alpha",model:"first-model",price_eur:"0.13"},{id:"beta",model:"second-model",price_eur:"0.13"}];
  const steps=terms.map((o,i)=>({offer_id:o.id,instruction:"Step "+(i+1),fallback_id:null}));
  const mismatches=[
    [{...terms[0],price_eur:"0.12"},{...terms[1],price_eur:"0.14"}],
    [{...terms[0],model:"different"},terms[1]],
    [terms[1],terms[0]],
    [terms[0]],
  ];
  let inspections=0,quotes=0,executions=0;
  await page.route("**/v1/**",route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const ok=(json:unknown)=>route.fulfill({json});
    if(path.endsWith("/users/me"))return ok({id:"buyer",email:"buyer@example.test",display_name:"Buyer"});
    if(path.endsWith("/keys/account"))return ok({active:false,key_prefix:null});
    if(path.endsWith("/workflow-ops"))return ok({connections:[]});
    if(path.endsWith("/ai-models/market"))return ok([{id:"draft",publication:"pub",title:"Sample recipe",mode:"sequential",
      author:{paid:0,refunded:0,rating:null},author_eur:"0.01",providers:[],steps:2,available:true,total_acp:"30.00"}]);
    if(path.endsWith("/recipes/draft"))return ok({id:"draft",steps,offer_terms:++inspections===1?[]:terms,total_acp:"27.00"});
    if(path.endsWith("/quotes")){
      expect(req.postDataJSON().offer_ids).toEqual(["alpha","beta"]);
      return ok({id:"quote",status:"current",estimate:{charge_acp:"26.00"},offer_terms:mismatches[quotes++]??terms});
    }
    if(path.endsWith("/quote/workflow")){
      executions++;
      expect(req.postDataJSON()).toMatchObject({steps,confirmed_acp:"27.00",recipe_id:"draft"});
      return ok({quote_id:"quote",status:"reserved"});
    }
    return ok([]);
  });
  await page.goto("/ai/models");
  const inspect=page.getByRole("button",{name:"Inspect steps",exact:true});
  const run=page.getByRole("button",{name:"Run once",exact:true});
  await inspect.click();
  await expect(run).toBeDisabled();
  await inspect.click();
  await expect(page.getByText("Inspected single-run terms · 27.00 ACP")).toBeVisible();
  await expect(page.getByText("1. first-model · €0.13")).toBeVisible();
  await expect(page.getByText("2. second-model · €0.13")).toBeVisible();
  const confirm=async()=>{
    page.once("dialog",async dialog=>{
      expect(dialog.message()).toContain("Reserve 27.00 ACP");
      await dialog.accept();
    });
    await run.click();
  };
  for(let i=0;i<mismatches.length;i++){
    await confirm();
    await expect(page.getByRole("alert").filter({hasText:"No order was submitted."})).toBeVisible();
    expect(executions).toBe(0);
    await expect(run).toBeEnabled();
  }
  await confirm();
  await expect.poll(()=>executions).toBe(1);
  expect(quotes).toBe(5);
});
