import {describe,expect,it} from "vitest";
import {optimizerCents, readOptimizerPlan, sameOptimizerOffer, sameOptimizerPlan} from "./optimizerEvidence";

const offer=(id:string,price_eur:string)=>({id,model:"same",price_eur,latency_ms:25,paid:9,refunded:1,rating:90});
const payload=()=>({original_offers:[offer("a","0.13"),offer("b","0.15")],offers:[offer("c","0.09"),offer("c","0.09")],initial_price_eur:"0.28",price_eur:"0.18",saving_acp:"10.00"});
const read=(data:unknown)=>readOptimizerPlan(data,["a","b"],"balanced","2026-12-29T00:00:00Z");
describe("optimizer comparison evidence",()=>{
  it("accepts exact decimal equivalents and drops unknown fields",()=>{
    const p=payload();
    const result=read({...p,offers:p.offers.map(x=>({...x,price_eur:"0.09000",private_field:"hidden"})),private_field:"hidden"});
    expect(result.offers[0]).toEqual(offer("c","0.09000"));
    expect(result).not.toHaveProperty("private_field");
    expect(sameOptimizerOffer(offer("a","0.1300"),offer("a","0.13"))).toBe(true);
    for(const bad of ["0x0d","1.3e-1","0.130000000000000001"," 0.13","0.13 ","0.13\n","-0.13","Infinity","9999999999999999999999"])
      expect(optimizerCents(bad)).toBeNull();
  });
  it("rejects increased step prices despite lower total and other model names",()=>{
    for(const rows of [[offer("d","0.14"),offer("c","0.01")],[{...offer("c","0.09"),model:"other"},offer("e","0.09")]])
      expect(()=>read({...payload(),offers:rows,price_eur:rows[0].price_eur==="0.14"?"0.15":"0.18"})).toThrow();
  });
  it("rejects incorrect totals and inconsistent savings",()=>{
    for(const patch of [{initial_price_eur:"0.29"},{price_eur:"0.17"},{saving_acp:"0"},{saving_acp:"-10"}])
      expect(()=>read({...payload(),...patch})).toThrow();
  });
  it("rejects changed order and mismatched repeated IDs",()=>{
    const p=payload();
    expect(()=>read({...p,original_offers:[...p.original_offers].reverse()})).toThrow();
    expect(()=>read({...p,offers:[offer("c","0.09"),{...offer("c","0.09"),latency_ms:33}]})).toThrow();
  });
  it("rejects malformed or contradictory observations while accepting unknown history and latency",()=>{
    for(const patch of [{rating:40},{paid:1.5},{refunded:-1},{latency_ms:-1},{paid:0,refunded:0,rating:0}])
      expect(()=>read({...payload(),offers:[{...offer("c","0.09"),...patch},offer("e","0.09")]})).toThrow();
    const unknown={...offer("c","0.09"),paid:0,refunded:0,rating:null,latency_ms:null};
    expect(read({...payload(),offers:[unknown,unknown]}).offers).toEqual([unknown,unknown]);
  });
});

describe("repeat optimizer inspection before apply",()=>{
  it("accepts only the same ordered evidence, ignoring decimal representation and receipt time",()=>{
    const original=read(payload());
    const p=payload();
    const refreshed=readOptimizerPlan({...p,price_eur:"0.1800",saving_acp:"10",offers:p.offers.map(x=>({...x,price_eur:"0.0900"}))},["a","b"],"balanced","2026-12-30T12:00:00Z");
    expect(sameOptimizerPlan(original,refreshed)).toBe(true);
    for(const patch of [
      {offers:[offer("other","0.09"),offer("c","0.09")]},
      {offers:[offer("c","0.08"),offer("c","0.08")],price_eur:"0.16",saving_acp:"12"},
      {offers:p.offers.map(x=>({...x,latency_ms:99}))},
      {offers:p.offers.map(x=>({...x,rating:80,paid:8,refunded:2}))},
      {saving_acp:"11"},
    ]) expect(sameOptimizerPlan(original,read({...p,...patch}))).toBe(false);
    expect(sameOptimizerPlan(original,readOptimizerPlan(p,["a","b"],"price","2026-12-30T12:00:00Z"))).toBe(false);
  });
});
