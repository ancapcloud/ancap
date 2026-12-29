import {describe,expect,it} from "vitest";
import {audiences,sampleAnswer,scoreAnswer,maxAnswerBytes} from "./acceptanceScorer";
describe("browser synthetic acceptance scoring",()=>{
  it("passes correct references and rejects stale answers in every pair",()=>{
    for(const audience of audiences){
      const before=`${audience}-before` as const, after=`${audience}-after` as const;
      expect(scoreAnswer(before,sampleAnswer(before)).passed).toBe(true);
      expect(scoreAnswer(after,sampleAnswer(after)).passed).toBe(true);
      expect(scoreAnswer(after,sampleAnswer(before)).passed).toBe(false);
    }
  });
  it("requires exact integer encoding, values and source sets",()=>{
    const raw=sampleAnswer("shop-before");
    for(const value of ["20.0","2e1","true",'"20"',"200","20.00000000000000001"])
      expect(scoreAnswer("shop-before",raw.replace('"value": 20',`"value": ${value}`)).passed).toBe(false);
    const x=JSON.parse(raw);x.claims[0].sources=["shop-old","shop-old"];
    expect(scoreAnswer("shop-before",JSON.stringify(x)).issues).toContainEqual({code:"wrong_sources",key:"product"});
    x.claims[0].sources=["shop-new","shop-old"];
    expect(scoreAnswer("shop-before",JSON.stringify(x)).passed).toBe(true);
  });
  it("rejects extra/missing/duplicate claims and does not echo arbitrary keys",()=>{
    const raw=sampleAnswer("web3-before"),x=JSON.parse(raw);
    x.claims.push({key:"private-text",value:"not a fact",sources:[]});
    const r=scoreAnswer("web3-before",JSON.stringify(x));
    expect(r.passed).toBe(false);expect(JSON.stringify(r)).not.toContain("private-text");
    x.claims[2]=x.claims[0];expect(scoreAnswer("web3-before",JSON.stringify(x)).issues).toContainEqual({code:"duplicate_claim",key:"release"});
    x.claims=x.claims.slice(0,1);expect(scoreAnswer("web3-before",JSON.stringify(x)).issues).toContainEqual({code:"missing_claim",key:"audit"});
  });
  it("rejects invalid schemas, duplicate JSON and oversized input",()=>{
    for(const bad of ['{"claims":[],"claims":[]}', '{}','{"claims":[NaN]}','{"claims":[],"extra":1}', '[]','界'.repeat(Math.ceil(maxAnswerBytes/3)+1), '['.repeat(5000)+']'.repeat(5000)])
      expect(scoreAnswer("shop-before",bad).passed).toBe(false);
  });
});
