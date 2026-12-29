import {describe,it,expect} from "vitest";
import {readTeamSelection} from "./teamSelection";
const ids=["a","b"];
const a={id:"a",model:"first",price_eur:"0.20",paid_available:true,check_fresh:true,secret:"not retained"};
const b={...a,id:"b",model:"second",price_eur:"0.34"};
describe("fresh comparison team terms",()=>{
  it("uses only exact ordered freshly inspected public terms",()=>{
    expect(readTeamSelection(ids,[a,b])).toEqual([{id:"a",model:"first",price_eur:"0.20"},{id:"b",model:"second",price_eur:"0.34"}]);
  });
  it("rejects partial, reordered, duplicate, unavailable, stale or invalid terms",()=>{
    for(const result of [[],[a],[b,a],[a,a],[a,{...b,paid_available:false}],[a,{...b,check_fresh:false}],
      [a,{...b,checked_at:"today",check_fresh:undefined}],[a,{...b,price_eur:"0.001"}],[a,{...b,price_eur:"0"}],[a,{...b,model:" "}],null])
      expect(()=>readTeamSelection(ids,result)).toThrow();
    expect(()=>readTeamSelection(["a","a"],[a,a])).toThrow();
  });
});
