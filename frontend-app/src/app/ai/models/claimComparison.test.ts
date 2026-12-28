import { describe, expect, it } from "vitest";
import { compareClaims, claimPrompt, claimComparisonReport } from "./claimComparison";
const fields = ["change_percent", "delivery_date"];
const sources = ["A", "B"];
const make = (value: string | null, ids = value === null ? [] : ["A", "B"]) => JSON.stringify([
  {field: "change_percent", value, sources: ids}, {field: "delivery_date", value: null, sources: []},
]);
const good = make("20");

describe("local claim comparison", () => {
  it("reports strict agreement only including exact source set, and all unknown separately", () => {
    expect(compareClaims(fields, sources, [good, make("20", ["B", "A"])] )).toMatchObject({
      ok: true, rows: [{field: fields[0], status: "agreement"}, {field: fields[1], status: "unknown"}],
    });
  });
  it("does not turn a two-to-one vote into an accepted value", () => {
    const result = compareClaims(fields, sources, [good, make("200"), good]);
    expect(result).toMatchObject({ok:true, rows:[{status:"conflict",answers:[{value:"20"},{value:"200"},{value:"20"}]}, {status:"unknown"}]});
  });
  it("flags source disagreement even if the value agrees", () => {
    expect(compareClaims(fields, sources, [good, make("20", ["A"])] )).toMatchObject({ok:true, rows:[{status:"conflict"},{status:"unknown"}]});
  });
  it("does not turn known plus unknown into agreement", () => {
    expect(compareClaims(fields, sources, [good, make(null)])).toMatchObject({ok:true, rows:[{status:"conflict"},{status:"unknown"}]});
  });
  it("fails closed for malformed or fenced JSON", () => {
    for (const bad of ["not JSON", "```json\n"+good+"\n```"]) {
      expect(compareClaims(fields, sources, [good, bad])).toEqual({ok:false, code:"invalid-json", answer:2});
    }
  });
  it("rejects numeric values, extra properties and other schemas", () => {
    for (const bad of [good.replace('"20"', '20'), good.replace('"value":"20"', '"value":"20","confidence":1'), "{}"]) {
      expect(compareClaims(fields, sources, [good,bad])).toMatchObject({ok:false, code:"invalid-schema", answer:2});
    }
  });
  it("rejects duplicate keys, including escaped equivalents", () => {
    for (const key of ["value", "\\u0076alue"]) {
      const bad = good.replace('"value":"20"', '"value":"200","'+key+'":"20"');
      expect(compareClaims(fields,sources,[good,bad])).toEqual({ok:false,code:"duplicate-key",answer:2});
    }
  });
  it("rejects unknown, duplicate and missing fields", () => {
    for (const [bad,code] of [
      [good.replace("delivery_date","extra"),"unknown-field"],
      [good.replace("delivery_date","change_percent"),"duplicate-field"],
      [JSON.stringify(JSON.parse(good).slice(0,1)),"missing-field"],
    ]) expect(compareClaims(fields,sources,[good,bad])).toEqual({ok:false,code,answer:2});
  });
  it("requires known distinct source IDs for concrete claims, none for null", () => {
    for (const bad of [make("20",["C"]),make("20",["A","A"]),make("20",[]),make(null,["A"])]) {
      expect(compareClaims(fields,sources,[good,bad])).toEqual({ok:false,code:"invalid-sources",answer:2});
    }
  });
  it("bounds and validates inputs before reporting any row", () => {
    expect(compareClaims(fields,sources,[good])).toEqual({ok:false,code:"answer-count"});
    expect(compareClaims(["x","x"],sources,[good,good])).toEqual({ok:false,code:"configuration"});
    expect(compareClaims(fields,[],[good,good])).toEqual({ok:false,code:"configuration"});
    expect(compareClaims(fields,sources,[good," ".repeat(16001)])).toEqual({ok:false,code:"too-long",answer:2});
  });
  it("handles JSON-looking content without confusing text with a property", () => {
    const text = 'literal "value": "quoted" { ["source"] }';
    expect(compareClaims(fields,sources,[make(text),make(text)])).toMatchObject({ok:true,rows:[{status:"agreement"},{status:"unknown"}]});
  });
});

describe("common prompt and local review report",()=>{
  it("uses the exact requested field and source IDs without asserting facts",()=>{
    const prompt=claimPrompt(fields,sources);
    expect(prompt).toContain(JSON.stringify(fields));
    expect(prompt).toContain(JSON.stringify(sources));
    expect(prompt).toContain(JSON.stringify(fields.map(field=>({field,value:null,sources:[]}))));
    expect(prompt).toContain("source material I provide separately");
    expect(claimPrompt(["x","x"],sources)).toBeNull();
    expect(claimPrompt(["x"],["A","A"])).toBeNull();
    expect(claimPrompt(["x"],["bad instruction"])).toBeNull();
    expect(claimPrompt(["x\n"],sources)).toBeNull();
  });
  it("exports only normalized candidate-indexed claims and honest counts",()=>{
    const report=claimComparisonReport(fields,sources,[good,make("200",["B","A"]),good]);
    expect(report).toMatchObject({schema:"ancap.local-claim-comparison.v1",scope:"structural_agreement_only",candidates:3,
      counts:{agreement:0,unknown:1,conflict:1},
      rows:[{field:fields[0],status:"conflict",answers:[{candidate:1,value:"20",source_ids:["A","B"]},{candidate:2,value:"200",source_ids:["A","B"]},{candidate:3,value:"20",source_ids:["A","B"]}]},
        {field:fields[1],status:"unknown"}]});
    expect(report?.limitations.join(" ")).toContain("not verified model identity");
    expect(claimComparisonReport(fields,sources,[good,"bad"])).toBeNull();
    expect(claimComparisonReport(fields,sources,[good,good])?.counts).toEqual({agreement:1,unknown:1,conflict:0});
  });
});
