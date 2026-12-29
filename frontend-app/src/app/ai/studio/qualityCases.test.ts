import { describe, expect, it } from "vitest";
import { updateDraftQualityCase, validDraftQualityCases } from "./qualityCases";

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
