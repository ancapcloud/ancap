import {describe,expect,it} from "vitest";
import {localEvaluationReport} from "./localEvaluationReport";
import {compareQualityPreviews,previewDraftQuality} from "./qualityCases";
import {emptyObservation} from "./observedMeasurements";

const criteria=[{name:"PRIVATE_GROUP",required_text:["PRIVATE_OLD","PRIVATE_SHARED"]},{name:"PRIVATE_GROUP_2",required_text:["PRIVATE_NEW"]}];
const before=previewDraftQuality(criteria,"PRIVATE_OLD PRIVATE_SHARED PRIVATE_SAMPLE");
const after=previewDraftQuality(criteria,"PRIVATE_NEW PRIVATE_SHARED PRIVATE_REVISED");
const checked=compareQualityPreviews(before,after);

describe("aggregate local Studio evaluation report",()=>{
  it("exports only aggregate counts, normalized measurements and limitations",()=>{
    const report=localEvaluationReport(checked,{seconds:"03,125",cost:"0.30000001",currency:"EUR"},{seconds:"2.100",cost:"0",currency:"EUR"});
    expect(report).toMatchObject({
      schema:"ancap.studio.local-evaluation.v1",verified:false,
      criteria:{method:"case_insensitive_literal_substrings",groups:{newly_matching:1,newly_missing:1,still_matching:0,still_missing:0},phrases:{newly_matching:1,newly_missing:1,still_matching:1,still_missing:0}},
      elapsed_seconds:{before:{status:"valid",value:"3.125"},after:{status:"valid",value:"2.1"},delta_status:"comparable",after_minus_before:"-1.025"},
      total_cost:{before:{status:"valid",value:"0.30000001",currency:"EUR"},after:{status:"valid",value:"0",currency:"EUR"},delta_status:"comparable",after_minus_before:"-0.30000001",delta_currency:"EUR"},
    });
    expect(Object.keys(report!).sort()).toEqual(["criteria","elapsed_seconds","limitations","schema","source","total_cost","verified"]);
    expect(JSON.stringify(report)).not.toContain("PRIVATE_");
    expect(JSON.stringify(report)).not.toContain("03,125");
    expect(report?.limitations.some(x=>x.includes("not been independently verified"))).toBe(true);
  });
  it("keeps unavailable and invalid observations distinct and omits raw invalid input",()=>{
    const report=localEvaluationReport(checked,emptyObservation(),{seconds:"PRIVATE_INVALID",cost:"0",currency:"ACP"});
    expect(report).toMatchObject({elapsed_seconds:{before:{status:"empty",value:null},after:{status:"invalid",value:null},delta_status:"incomplete",after_minus_before:null},total_cost:{before:{status:"empty",value:null,currency:null},after:{status:"valid",value:"0",currency:"ACP"},delta_status:"incomplete",after_minus_before:null,delta_currency:null}});
    expect(JSON.stringify(report)).not.toContain("PRIVATE_INVALID");
  });
  it("never converts currencies and represents equal measured costs exactly",()=>{
    const a={seconds:"1",cost:"0",currency:"EUR" as const};
    expect(localEvaluationReport(checked,a,{...a,currency:"ACP"})?.total_cost).toMatchObject({delta_status:"different_currencies",after_minus_before:null,delta_currency:null});
    expect(localEvaluationReport(checked,a,a)?.total_cost).toMatchObject({delta_status:"comparable",after_minus_before:"0",delta_currency:"EUR"});
  });
  it("cannot export unavailable comparison; regenerates after changed sample and invalidated observation",()=>{
    expect(localEvaluationReport(compareQualityPreviews(before,previewDraftQuality(criteria,"")),emptyObservation(),emptyObservation())).toBeNull();
    const revised=compareQualityPreviews(before,previewDraftQuality(criteria,"PRIVATE_OLD PRIVATE_SHARED"));
    expect(localEvaluationReport(revised,{seconds:"1",cost:"2",currency:"EUR"},emptyObservation())).toMatchObject({
      criteria:{groups:{newly_matching:0,newly_missing:0,still_matching:1,still_missing:1}},
      elapsed_seconds:{after:{status:"empty",value:null},after_minus_before:null},
      total_cost:{after:{status:"empty",value:null,currency:null},after_minus_before:null},
    });
  });
});
