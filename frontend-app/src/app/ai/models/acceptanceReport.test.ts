import { describe, expect, it } from "vitest";
import fixture from "../../../../e2e/fixtures/offline-acceptance-report.json";
import { readAcceptanceReport, maxReportBytes } from "./acceptanceReport";

const clone = () => structuredClone(fixture);
const read = (x: unknown) => readAcceptanceReport(JSON.stringify(x));
describe("offline acceptance report", () => {
  it("reads actual CLI output, preserves complete vs incomplete measurements and distinct currencies", () => {
    const rows = read(fixture);
    expect(rows?.[0].counts).toEqual({passed:8,failed:0,missing:0,unreadable:0});
    expect(rows?.[0].observations).toMatchObject({currency:"EUR",timed:8,costed:8,median:350,total:280,knownSubtotal:280});
    expect(rows?.[1].counts).toEqual({passed:1,failed:1,missing:6,unreadable:0});
    expect(rows?.[1].observations).toMatchObject({currency:"ACP",timed:2,costed:2,median:null,total:null,knownSubtotal:10});
    expect(rows?.[0].rows[0].observation).toMatchObject({duration:0,cost:0});
  });
  it("does not display invented aggregate counts or totals", () => {
    const x=clone();
    x.candidates[1].counts.passed=8;
    x.candidates[1].measurements.total_cost_minor_units=0;
    x.candidates[1].measurements.median_duration_ms=0;
    expect(read(x)?.[1]).toMatchObject({counts:{passed:1},observations:{total:null,median:null}});
  });
  it("accepts a legacy quality-only report without inventing performance", () => {
    const {measurement_format,measurement_source,measurements_complete,...rest}=clone();
    const x={...rest,candidates:rest.candidates.map(({measurements,...c})=>c)};
    expect(read(x)?.every(c=>c.observations===null)).toBe(true);
  });
  it("rejects changed suite, case identifiers, prompt fingerprints and duplicate JSON", () => {
    const x=clone(); x.prompt_sha256["shop-before"]="0".repeat(64);
    expect(read(x)).toBeNull();
    expect(read({...fixture,suite:"other"})).toBeNull();
    expect(read({...fixture,case_ids:fixture.case_ids.slice(1)})).toBeNull();
    expect(readAcceptanceReport(JSON.stringify(fixture).replace('"suite":','"suite":"wrong","suite":'))).toBeNull();
    expect(readAcceptanceReport(" ".repeat(maxReportBytes+1))).toBeNull();
  });
  it("rejects inconsistent observations, unknown currencies and unmatched measurements", () => {
    const x=clone();
    x.candidates[0].measurements.cases["shop-before"].status="mismatch";
    expect(read(x)).toBeNull();
    const y=clone(); y.candidates[0].measurements.currency="USD";
    expect(read(y)).toBeNull();
    const z=clone(); z.candidates[0].measurements.cases["shop-before"].duration_ms=-1;
    expect(read(z)).toBeNull();
    const w=clone(); w.candidates[0].measurements.cases["shop-before"].cost_minor_units=0.1;
    expect(read(w)).toBeNull();
  });
  it("ignores untrusted text and never returns raw input or answer payloads", () => {
    const x=clone();
    const y={...x,candidates:[{...x.candidates[0],name:"<script>PRIVATE</script>"}]};
    expect(JSON.stringify(read(y))).not.toContain("PRIVATE");
    expect(JSON.stringify(read(y))).not.toContain("answer_sha256");
    expect(JSON.stringify(read(y))).not.toContain("prompt_sha256");
  });
});
