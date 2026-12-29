import { describe, expect, it } from "vitest";
import { updateDraftQualityCase, validDraftQualityCases, previewDraftQuality } from "./qualityCases";

describe("Studio draft quality test groups", () => {
  it("preserves literal punctuation, whitespace and unrelated groups", () => {
    const original = [{name:"Brand",required_text:["first, exact phrase"]},{name:"Sources",required_text:["second","third"]}];
    const changed = updateDraftQualityCase(original,0,{required_text:[" first, exact phrase ","source: 2"]});
    expect(changed).toEqual([{name:"Brand",required_text:[" first, exact phrase ","source: 2"]},original[1]]);
    expect(original[0].required_text).toEqual(["first, exact phrase"]);
    expect(changed[1]).toBe(original[1]);
    expect(validDraftQualityCases(changed)).toBe(true);
  });
  it("allows no tests, but rejects blank names, empty groups and blank phrases", () => {
    expect(validDraftQualityCases([])).toBe(true);
    for(const invalid of [{name:" ",required_text:["yes"]},{name:"Test",required_text:[]},{name:"Test",required_text:["yes","\t "]}])
      expect(validDraftQualityCases([invalid])).toBe(false);
  });
  it("enforces group and phrase bounds", () => {
    const group={name:"Test",required_text:Array(10).fill("yes")};
    expect(validDraftQualityCases(Array(10).fill(group))).toBe(true);
    expect(validDraftQualityCases(Array(11).fill(group))).toBe(false);
    expect(validDraftQualityCases([{...group,required_text:Array(11).fill("yes")}])).toBe(false);
    expect(validDraftQualityCases([{...group,name:"x".repeat(121)}])).toBe(false);
  });
});

describe("local draft text preview", () => {
  const cases=[{name:"A",required_text:["token bio","listing answers, exact"]},{name:"B",required_text:["[literal]"," spaced "]}];
  it("reports all literal matches per group without case or regex interpretation",()=>{
    expect(previewDraftQuality(cases,'{"text": "TOKEN BIO; LISTING ANSWERS, EXACT; literal spaced "}')).toEqual({
      status:"checked",groups:[
        {name:"A",passed:true,phrases:[{text:"token bio",found:true},{text:"listing answers, exact",found:true}]},
        {name:"B",passed:false,phrases:[{text:"[literal]",found:false},{text:" spaced ",found:true}]},
      ],
    });
  });
  it("uses the exact pasted representation and never reports empty checks as passing",()=>{
    expect(previewDraftQuality([], "hello")).toEqual({status:"no_checks"});
    expect(previewDraftQuality(cases,"   ")).toEqual({status:"empty"});
    expect(previewDraftQuality([{name:"A",required_text:[""]}],"hello")).toEqual({status:"invalid_checks"});
    const result=previewDraftQuality([{name:"A",required_text:["a, b"]}], "a,b");
    expect(result).toMatchObject({status:"checked",groups:[{passed:false}]});
  });
  it("bounds UTF-8 bytes before evaluating",()=>{
    expect(previewDraftQuality(cases,"中".repeat(21334))).toEqual({status:"too_large"});
    expect(previewDraftQuality(cases,"a".repeat(64000))).toMatchObject({status:"checked"});
    expect(previewDraftQuality([{name:"A",required_text:["a".repeat(64001)]}],"a")).toEqual({status:"too_large"});
  });
});
