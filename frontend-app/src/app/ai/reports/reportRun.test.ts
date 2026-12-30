import { describe, expect, it } from "vitest";
import { validateReportRun, ReportResponseError } from "./reportRun";

const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
const evidence = "Synthetic checkout observations";
const run = {
  id, owner_user_id:"buyer", workflow_slug:"agency-cart-review", status:"completed",
  inputs:{evidence}, price:{amount:"490.000000000000000000",currency:"ACP"},
  receipt:{proof:{require_model_result:true,pricing_basis:{amount:"4.90",currency:"EUR"}}},
  result:{deliverable:{findings:"Synthetic report"}},
};
const expected = {id,workflow_slug:"agency-cart-review" as const,evidence};
describe("business report response identity", () => {
  it("accepts the exact owned run and decimal terms", () => {
    expect(validateReportRun(run,"buyer",expected)).toBe(run);
    expect(validateReportRun({...run,status:"quoted",result:null},"buyer",expected).status).toBe("quoted");
  });
  it.each([
    null, [], {...run,owner_user_id:"other"}, {...run,owner_user_id:undefined},
    {...run,id:"unknown"}, {...run,id:"a12354ec-667f-418c-92b8-d2b627cbc446"},
    {...run,status:"unknown"}, {...run,status:["paid"]}, {...run,workflow_slug:"other"},
    {...run,workflow_slug:"agency-lead-review"}, {...run,inputs:null},
    {...run,inputs:{evidence:[]}}, {...run,inputs:{evidence:"changed"}},
    {...run,inputs:{evidence,unexpected:"extra"}},
    {...run,price:{amount:[490],currency:"ACP"}},
    {...run,price:{amount:"490.000000000000000001",currency:"ACP"}},
    {...run,result:[]}, {...run,result:{deliverable:"invalid"}},
    {...run,inputs:{evidence:" "}},
  ])("rejects malformed or mismatched response %#", (item) => {
    expect(() => validateReportRun(item,"buyer",expected)).toThrow(ReportResponseError);
  });
  it("requires a nonempty current account even on initial quote", () => {
    expect(() => validateReportRun(run,"")).toThrow(ReportResponseError);
    expect(() => validateReportRun(run,"other")).toThrow(ReportResponseError);
  });
});
