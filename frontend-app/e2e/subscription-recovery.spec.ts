import {test, expect} from "@playwright/test";

for(const failure of ["lost response","wrong response"]){
  test("subscription "+failure+" requires exact read-only recovery",async({page,context,baseURL})=>{
    await context.addCookies([{name:"ancap-lang",value:"en",url:baseURL!}]);
    await page.addInitScript(()=>{
      localStorage.setItem("ancap-lang-v3","en");
      localStorage.setItem("ancap_cookie_consent_v1",JSON.stringify({necessary:true,analytics:false,marketing:false}));
    });
    let submissions=0,quotes=0,checks=0,phase=0,submitted="";
    const offerTerms=[{id:"alpha",model:"first",price_eur:"0.13"},{id:"beta",model:"second",price_eur:"0.13"}];
    const matched=()=>({id:submitted,recipe_id:"draft",interval_hours:24,per_run:"27.00",cap_acp:"54.00",
      status:"paused",remaining:1,used_acp:"27",next_at:"2027-01-01",pause_reason:"price"});
    await page.route("**/v1/**",route=>{
      const req=route.request(),path=new URL(req.url()).pathname;
      const ok=(json:unknown)=>route.fulfill({json});
      if(path.endsWith("/users/me"))return ok({id:"buyer",email:"sample@example.test"});
      if(path.endsWith("/keys/account"))return ok({active:false,key_prefix:null});
      if(path.endsWith("/workflow-ops"))return ok({connections:[]});
      if(path.endsWith("/ai-models/market"))return ok([{id:"draft",publication:"pub",title:"Weekly notes",mode:"sequential",
        author:{paid:0,refunded:0,rating:null},author_eur:"0.01",providers:[],steps:2,available:true,total_acp:"27.00"}]);
      if(path.endsWith("/recipes/draft"))return ok({steps:offerTerms.map(o=>({offer_id:o.id,instruction:"Draft"})),offer_terms:offerTerms,total_acp:"27.00"});
      if(path.endsWith("/recipes/draft/subscriptions")){
        submissions++;
        const body=req.postDataJSON();
        expect(body).toMatchObject({interval_hours:24,runs:2,per_run:"27.00",cap_acp:"54.00",publication:"pub",inspected_offer_terms:offerTerms});
        submitted=body.request_id;
        return failure==="lost response"?route.fulfill({status:503,json:{detail:"Unavailable"}}):ok({...matched(),id:"wrong-id"});
      }
      if(path.endsWith("/subscriptions")){
        expect(req.method()).toBe("GET");
        checks++;
        if(phase===1)return route.fulfill({status:503,json:{detail:"Unavailable"}});
        if(phase===2)return ok([{...matched(),id:"other"}]);
        if(phase===3)return ok([{...matched(),cap_acp:"55.00"}]);
        if(phase===4)return ok([matched(),matched()]);
        if(phase===5)return ok([matched()]);
        return ok([]);
      }
      if(path.endsWith("/quotes"))quotes++;
      return ok([]);
    });
    await page.goto("/ai/models");
    await page.getByText("Inspect steps",{exact:true}).click();
    const subscribe=page.getByRole("button",{name:"Subscribe, cap 54.00 ACP",exact:true});
    const run=page.getByRole("button",{name:"Run once",exact:true});
    page.once("dialog",d=>d.accept());
    await subscribe.click();
    const warning=page.getByRole("alert").filter({hasText:"Subscription creation not confirmed."});
    await expect.poll(()=>submitted).not.toBe("");
    await expect(warning).toContainText(submitted);
    await expect(warning).toBeVisible();
    await expect(warning.getByRole("button",{name:"Check submitted subscription"})).toBeEnabled();
    expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem("ancap-recipe-submitted-v1:buyer")||"null"))).toEqual({
      kind:"subscription",subscription:{id:submitted,recipeId:"draft",intervalHours:24,perRun:"27.00",capAcp:"54.00"}});
    await page.reload();
    await expect(warning).toContainText(submitted);
    await page.getByText("Inspect steps",{exact:true}).click();
    const check=warning.getByRole("button",{name:"Check submitted subscription"});
    for(let i=0;i<5;i++){
      phase=i;
      const before=checks;
      await check.click();
      await expect.poll(()=>checks).toBeGreaterThan(before);
      await expect(check).toBeEnabled();
      await expect(warning).toBeVisible();
      await expect(subscribe).toBeDisabled();
      await expect(run).toBeDisabled();
      expect([submissions,quotes]).toEqual([1,0]);
    }
    phase=5;
    await check.click();
    await expect(warning).toHaveCount(0);
    await expect(page.getByText("draft · Paused",{exact:true})).toBeVisible();
    await expect(page.getByText("Price changed",{exact:true})).toBeVisible();
    expect([submissions,quotes]).toEqual([1,0]);
    expect(await page.evaluate(()=>sessionStorage.getItem("ancap-recipe-submitted-v1:buyer"))).toBeNull();
    await page.getByText("Inspect steps",{exact:true}).click();
    await page.evaluate(()=>{
      const original=Storage.prototype.setItem;
      Storage.prototype.setItem=function(key,value){
        if(key.startsWith("ancap-recipe-submitted-v1:"))throw Error("Storage denied");
        original.call(this,key,value);
      };
    });
    page.once("dialog",d=>d.accept());
    await subscribe.click();
    await expect(page.getByRole("alert").filter({hasText:"Paid submission is disabled."})).toBeVisible();
    await expect(subscribe).toBeDisabled();
    await expect(run).toBeDisabled();
    expect([submissions,quotes]).toEqual([1,0]);
  });
}
