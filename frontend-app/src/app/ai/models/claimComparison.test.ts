import { describe, expect, it } from "vitest";
import { compareClaims } from "./claimComparison";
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
