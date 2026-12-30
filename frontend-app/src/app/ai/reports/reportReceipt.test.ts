import { describe, expect, it } from "vitest";
import { reportReceiptSnapshot } from "./reportReceipt";

const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
const run = {
  id, owner_user_id: "buyer", workflow_slug: "agency-cart-review", status: "completed",
  result: {deliverable: {findings: "Mobile button missing"}},
  result_hash: "b".repeat(64),
  receipt: {proof: {
    require_model_result: true, input_hash: "a".repeat(64), executed_at: "2026-12-29T10:20:30.123456+00:00",
    payment_intent_status: "captured", payment_confirmation: {payment_amount:{amount:"490.000000000000000000",currency:"ACP"}, reference:"private-ref"},
    llm_usage: {provider:"anthropic",model:"claude-test",status:"succeeded",fallback_used:false,event_id:"private-event",prompt:"not shown"},
  }},
};

describe("read-only business report receipt", () => {
  it("uses only server-recorded fields and distinguishes the input and result records", () => {
    expect(reportReceiptSnapshot(run, "buyer")).toEqual({
      id, status:"completed", payment:"captured", paymentAmount:"490.000000000000000000", inputHash:"a".repeat(64),
      resultHash:"b".repeat(64), executedAt:"2026-12-29T10:20:30.123456+00:00", provider:"anthropic",
      model:"claude-test",modelStatus:"succeeded",templateFallback:false,failureReason:null,
    });
  });
  it("does not mistake a success response with invalid format for an issued report", () => {
    const failed = {...run, status:"failed", result:{status:"failed",reason:"model_result_unavailable"},
      receipt:{proof:{...run.receipt.proof,payment_intent_status:"refunded"}}};
    expect(reportReceiptSnapshot(failed,"buyer")).toMatchObject({
      status:"failed",payment:"refunded",modelStatus:"succeeded",resultHash:null,
    });
  });
  it("distinguishes new server-recorded failures without guessing historical reasons", () => {
    const failed = (reason: unknown, usage = run.receipt.proof.llm_usage) => ({
      ...run, status:"failed", result:{status:"failed",reason},
      receipt:{proof:{...run.receipt.proof,llm_usage:usage,payment_intent_status:"refunded"}},
    });
    expect(reportReceiptSnapshot(failed("report_result_invalid"),"buyer")?.failureReason).toBe("report_result_invalid");
    const unavailable = {...run.receipt.proof.llm_usage,status:"fallback",fallback_used:true};
    expect(reportReceiptSnapshot(failed("report_model_unavailable",unavailable),"buyer")?.failureReason).toBe("report_model_unavailable");
    expect(reportReceiptSnapshot(failed("model_result_unavailable"),"buyer")?.failureReason).toBeNull();
    expect(reportReceiptSnapshot(failed("provider secret or arbitrary text"),"buyer")?.failureReason).toBeNull();
    expect(reportReceiptSnapshot(failed("report_result_invalid",unavailable),"buyer")?.failureReason).toBeNull();
    expect(reportReceiptSnapshot(failed("report_model_unavailable"),"buyer")?.failureReason).toBeNull();
    expect(reportReceiptSnapshot({...failed("report_result_invalid"),status:"cancelled"},"buyer")?.failureReason).toBeNull();
    expect(reportReceiptSnapshot(failed("report_result_invalid"),"other")).toBeNull();
    expect(reportReceiptSnapshot({...failed("report_result_invalid"),receipt:{proof:{...run.receipt.proof,payment_intent_status:undefined}}},"buyer")).toMatchObject({
      failureReason:"report_result_invalid",payment:null,paymentAmount:null,
    });
  });
  it("keeps unavailable fields unknown and does not infer a debit from completion", () => {
    const missing = {...run, receipt:{proof:{require_model_result:true}}, price:{amount:"490",currency:"ACP"}};
    expect(reportReceiptSnapshot(missing,"buyer")).toMatchObject({
      payment:null,paymentAmount:null,inputHash:null,resultHash:run.result_hash,executedAt:null,
      provider:null,model:null,modelStatus:null,templateFallback:null,
    });
    const invalid = {...run,result:null,result_hash:"wrong", receipt:{proof:{require_model_result:true,
      payment_intent_status:"complete",payment_confirmation:{payment_amount:{amount:"490",currency:"ACP"}},
      input_hash:"a",executed_at:"yesterday",llm_usage:{provider:[],model:{},status:"ok",fallback_used:"false"}}}};
    expect(reportReceiptSnapshot(invalid,"buyer")).toMatchObject({
      payment:null,paymentAmount:null,inputHash:null,resultHash:null,executedAt:null,
      provider:null,model:null,modelStatus:null,templateFallback:null,
    });
  });
  it("separates a reservation, a refund, and a missing or invalid amount", () => {
    const reserved = {...run,status:"cancelled",receipt:{proof:{...run.receipt.proof,payment_intent_status:"reserved",
      payment_confirmation:{payment_amount:{amount:"490",currency:"EUR"}}}}};
    expect(reportReceiptSnapshot(reserved,"buyer")).toMatchObject({payment:"reserved",paymentAmount:null,resultHash:null});
  });
  it("preserves database-scale decimal amounts without a float conversion", () => {
    const withAmount = (amount: string) => ({...run, receipt:{proof:{...run.receipt.proof,
      payment_confirmation:{payment_amount:{amount,currency:"ACP"}}}}});
    const exact = "999999999999999999.123456789012345678";
    expect(reportReceiptSnapshot(withAmount(exact),"buyer")?.paymentAmount).toBe(exact);
    expect(reportReceiptSnapshot(withAmount("490.0000000000000000001"),"buyer")?.paymentAmount).toBeNull();
    expect(reportReceiptSnapshot(withAmount("1000000000000000000"),"buyer")?.paymentAmount).toBeNull();
  });
  it("requires the actual account, a valid run ID, report type and terminal state", () => {
    expect(reportReceiptSnapshot(run,"other")).toBeNull();
    expect(reportReceiptSnapshot(run,"")).toBeNull();
    expect(reportReceiptSnapshot({...run,owner_user_id:undefined},"buyer")).toBeNull();
    expect(reportReceiptSnapshot({...run,id:"../unrelated"},"buyer")).toBeNull();
    expect(reportReceiptSnapshot({...run,workflow_slug:"other"},"buyer")).toBeNull();
    expect(reportReceiptSnapshot({...run,status:"paid"},"buyer")).toBeNull();
    expect(reportReceiptSnapshot({...run,receipt:{proof:{}}},"buyer")).toBeNull();
  });
});
