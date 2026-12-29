import { describe, it, expect } from "vitest";
import { teamCost, displayHundredths } from "./teamCost";
import type { OfferSnapshot } from "./offerSnapshots";
const a: OfferSnapshot={id:"a",model:"A",priceEur:"0.13",chargeAcp:"12.34",runtime:"hosted",lastCheck:"",latencyMs:1,selectedAt:""};
const b={...a,id:"b",model:"B",priceEur:"0.20",chargeAcp:"19.99"};

describe("local team cost scenario",()=>{
  it("adds distinct captured prices independently and computes repeated runs",()=>{
    expect(teamCost([a,b],"3","100.00")).toEqual({
      calls:6,eurPerRun:33,acpPerRun:3233,eurTotal:99,acpTotal:9699,budgetDifference:301,
    });
    expect(teamCost([a,b],"3","96.98")?.budgetDifference).toBe(-1);
    expect(teamCost([a,b],"3","96.99")?.budgetDifference).toBe(0);
    expect(teamCost([a,b],"1","")?.budgetDifference).toBeNull();
    expect(teamCost([a,b],"1","0")?.budgetDifference).toBe(-3233);
    expect(teamCost([a,b],"100","")?.calls).toBe(200);
    expect(displayHundredths(1)).toBe("0.01");
    expect(displayHundredths(9699)).toBe("96.99");
  });
  it("rejects unavailable selection, invalid repetitions, budget and fractional prices",()=>{
    expect(teamCost([a],"1","")).toBeNull();
    expect(teamCost([a,a],"1","")).toBeNull();
    for(const text of ["","0","01","101","1e2","2.0"," 2","2\n"]) expect(teamCost([a,b],text,"")).toBeNull();
    for(const text of ["-1","1.001","1e2","0x10"," ","1\n"]) expect(teamCost([a,b],"1",text)).toBeNull();
    for(const price of ["0","-1","1.001","1e2","0x10","NaN","90071992547409.91"])
      expect(teamCost([a,{...b,priceEur:price}],"100","")).toBeNull();
    expect(teamCost([a,{...b,chargeAcp:"bad"}],"1","")).toBeNull();
    expect(teamCost([a,{...b,chargeAcp:"19.9900"}],"1","")?.acpTotal).toBe(3233);
  });
  it("recalculates only after snapshot replacement, without mutating selections",()=>{
    const old=[a,b];
    expect(teamCost(old,"2","")?.acpTotal).toBe(6466);
    expect(teamCost([a,{...b,chargeAcp:"20.00"}],"2","")?.acpTotal).toBe(6468);
    expect(teamCost(old,"2","")?.acpTotal).toBe(6466);
  });
});
