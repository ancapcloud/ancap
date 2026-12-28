import {describe,expect,it} from "vitest";
import {compareJson,compareSavedDefinitions} from "./savedVersionDiff";
const base={name:"Draft",project_id:"project",inputs:{a:1,b:[2,3]},coin_ids:["asset"],require_review:true,
  connection_ids:["hidden-connection"],provider_connection_id:"hidden-provider",test_cases:[{name:"test",required_text:["private-test"]}],
  steps:[{slug:"first",inputs:{nested:{a:"private-value",b:3}},model_offer_id:"hidden-model"},{slug:"second",inputs:{}}]};
describe("saved version comparison",()=>{
  it("ignores JSON object key order, not array order, type, or missing fields",()=>{
    expect(compareJson({a:1,b:[2,3]},{b:[2,3],a:1})).toBe("same");
    expect(compareJson({a:[1,2]},{a:[2,1]})).toBe("changed");
    expect(compareJson({a:1},{a:"1"})).toBe("changed");
    expect(compareJson({a:null},{})).toBe("changed");
  });
  it("shows configuration and positional changes without returning values or IDs",()=>{
    const result=compareSavedDefinitions(base,{...base,name:"Updated",inputs:{a:2,b:[2,3]},require_review:false,
      steps:[{...base.steps[0],inputs:{nested:{a:"changed-private",b:3}},model_offer_id:"new-hidden-model"}]});
    expect(result?.rows.filter(r=>r.status==="changed").map(r=>r.section)).toEqual(["name","inputs","require_review","steps"]);
    expect(result?.steps).toEqual([{position:1,status:"changed",template:"same",inputs:"changed",model:"changed"},{position:2,status:"removed"}]);
    expect(JSON.stringify(result)).not.toMatch(/hidden|private|Draft|Updated/);
    const reverse=compareSavedDefinitions({...base,steps:[]},base);
    expect(reverse?.steps).toEqual([{position:1,status:"added"},{position:2,status:"added"}]);
  });
  it("detects reordered steps and other saved properties",()=>{
    const result=compareSavedDefinitions(base,{...base,steps:base.steps.slice().reverse(),extra:"value"});
    expect(result?.rows).toContainEqual({section:"other",status:"changed"});
    expect(result?.steps.map(s=>s.template)).toEqual(["changed","changed"]);
    expect(compareSavedDefinitions(base,base)?.rows.every(r=>r.status==="same")).toBe(true);
    expect(compareSavedDefinitions(base,{steps:null})).toBeNull();
  });
  it("bounds exceptional structures rather than claiming equality",()=>{
    expect(compareJson(Array.from({length:50001},()=>0),Array.from({length:50001},()=>0))).toBe("unknown");
    let a:unknown=0,b:unknown=0;
    for(let i=0;i<10000;i++){a={next:a};b={next:b};}
    expect(compareJson(a,b)).toBe("same");
  });
});
