import { describe, expect, it } from "vitest";
import { assessableReport } from "./reportAssessment";

const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
const hash = "a".repeat(64);
const record = {
  id, owner_user_id:"buyer", workflow_slug:"agency-cart-review", status:"completed", result_hash:hash,
  receipt:{proof:{require_model_result:true}},
  result:{status:"completed",workflow_slug:"agency-cart-review",deliverable:{findings:"Synthetic observations",risks:"Synthetic checkout risks",retest:"Synthetic retest steps"}},
};

describe("assessable agency reports", () => {
  it("uses only the exact hash of a complete owned result", () => {
    expect(assessableReport(record,"buyer")).toEqual({id,hash});
    expect(assessableReport({...record, workflow_slug:"agency-lead-review", result:{status:"completed",workflow_slug:"agency-lead-review",deliverable:{
      ranking:"Ranked lead evidence",unknowns:"Unknown lead details",draft:"Unsent synthetic draft"}}},"buyer")).toEqual({id,hash});
  });
  it("rejects foreign, failed, unversioned, degraded or incomplete reports", () => {
    expect(assessableReport(record,"other")).toBeNull();
    for(const run of [
      {...record,status:"failed"}, {...record,result_hash:null}, {...record,result_hash:hash.toUpperCase()},
      {...record,result:{...record.result,degraded_run:true}},
      {...record,result:{...record.result,deliverable:{findings:"Synthetic observations"}}},
      {...record,result:{...record.result,deliverable:{findings:"Synthetic findings",risks:"Synthetic findings",retest:"Synthetic findings"}}},
      {...record,workflow_slug:"token-risk-report"},
      {...record,result:{...record.result,workflow_slug:"agency-lead-review"}},
    ]) expect(assessableReport(run,"buyer")).toBeNull();
  });
});
