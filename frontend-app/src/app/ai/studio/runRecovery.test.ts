import { describe, expect, it } from "vitest";
import { clearStudioRun, isRejectedBeforeEnqueue, matchesStudioRun, persistStudioRun, restoreStudioRun, type SubmittedStudioRun } from "./runRecovery";

const submitted: SubmittedStudioRun = {
  requestId: "request", ownerId: "buyer", automationId: "automation",
  kind: "batch", version: 2, rows: 3, maxCost: "100",
};
const saved = {
  id: "44444444-4444-4444-8444-444444444444", request_id: "request", owner_user_id: "buyer", automation_id: "automation",
  kind: "batch", version: 2, rows: 3, max_cost_acp: "100.00", state: "queued",
};

describe("Studio lost submission recovery", () => {
  it("recognizes the exact run even after its status changes", () => {
    for (const state of ["queued", "awaiting_review", "approved", "completed", "failed", "cancelled", "rejected"])
      expect(matchesStudioRun({...saved,state}, submitted)).toBe(true);
  });
  it("compares exact decimal values and accepts equivalent notation", () => {
    expect(matchesStudioRun(saved, {...submitted,maxCost:"1e2"})).toBe(true);
    expect(matchesStudioRun({...saved,max_cost_acp:"100.000000000000000001"}, submitted)).toBe(false);
  });
  it("releases only specifically recognized pre-enqueue rejections", () => {
    expect(isRejectedBeforeEnqueue(409, "Workflow version changed; refresh and confirm again")).toBe(true);
    expect(isRejectedBeforeEnqueue(409, {message:"Maximum cost below current quote"})).toBe(true);
    expect(isRejectedBeforeEnqueue(422, [{loc:["body"]}])).toBe(true);
    expect(isRejectedBeforeEnqueue(429, "Wait for queued work to complete")).toBe(true);
    expect(isRejectedBeforeEnqueue(422, "Payload exceeds workflow limits")).toBe(true);
    expect(isRejectedBeforeEnqueue(422, "Invalid JSON")).toBe(true);
    const rate = {code:"RATE_LIMITED",message:"Too many requests. Try again later.",retry_after_seconds:12};
    expect(isRejectedBeforeEnqueue(429, rate)).toBe(true);
    expect(isRejectedBeforeEnqueue(429, {...rate,retry_after_seconds:0})).toBe(false);
    expect(isRejectedBeforeEnqueue(429, {...rate,retry_after_seconds:"12"})).toBe(false);
    expect(isRejectedBeforeEnqueue(429, {...rate,code:"UNKNOWN"})).toBe(false);
    expect(isRejectedBeforeEnqueue(429, {code:"RATE_LIMITED"})).toBe(false);
    expect(isRejectedBeforeEnqueue(503, rate)).toBe(false);
    expect(isRejectedBeforeEnqueue(422, "Unrecognized error")).toBe(false);
    expect(isRejectedBeforeEnqueue(409, "Model offer unavailable or expired. Refresh verification or change the step.")).toBe(true);
    expect(isRejectedBeforeEnqueue(409, "Third-party offers are available for draft comparison only")).toBe(true);
    expect(isRejectedBeforeEnqueue(503, "Model offer unavailable or expired. Refresh verification or change the step.")).toBe(false);
    expect(isRejectedBeforeEnqueue(409, "Idempotency key conflict")).toBe(false);
    expect(isRejectedBeforeEnqueue(500, "Maximum cost below current quote")).toBe(false);
    expect(isRejectedBeforeEnqueue(404, "Run not found")).toBe(false);
  });
  it("does not unlock on a missing, expired, malformed or different run", () => {
    for (const value of [null, [], {}, {...saved,id:""}, {...saved,id:"invalid"}, {...saved,request_id:"other"},
      {...saved,owner_user_id:"other"}, {...saved,automation_id:"other"}, {...saved,kind:"manual"},
      {...saved,version:3}, {...saved,rows:2}, {...saved,max_cost_acp:"101"},
      {...saved,max_cost_acp:""}, {...saved,max_cost_acp:null}, {...saved,state:"expired"},
      {...saved,version:null,rows:0}, {...saved,state:"unknown"}])
      expect(matchesStudioRun(value, submitted)).toBe(false);
  });
});

describe("Studio tab-session recovery", () => {
  const valid = {...submitted, ownerId:"11111111-1111-4111-8111-111111111111",
    automationId:"22222222-2222-4222-8222-222222222222", requestId:"33333333-3333-4333-8333-333333333333"};
  const other = "55555555-5555-4555-8555-555555555555";
  function fixture() {
    const records = new Map<string,string>();
    const storage = {
      getItem: (key:string) => records.get(key) ?? null,
      setItem: (key:string,value:string) => { records.set(key,value); },
      removeItem: (key:string) => { records.delete(key); },
    };
    return {records,source:()=>storage};
  }
  it("restores only the exact buyer metadata and does not replace an unresolved run", () => {
    const {records,source} = fixture();
    expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"empty"});
    expect(persistStudioRun(valid,source)).toBe(true);
    expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"pending",run:valid});
    expect(restoreStudioRun(other,source)).toEqual({status:"empty"});
    expect(persistStudioRun({...valid,requestId:other},source)).toBe(false);
    expect(clearStudioRun({...valid,requestId:other},source)).toBe(false);
    expect(clearStudioRun({...valid,maxCost:"101"},source)).toBe(false);
    expect(persistStudioRun({...valid,ownerId:other},source)).toBe(true);
    expect(clearStudioRun(valid,source)).toBe(true);
    expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"empty"});
    expect(restoreStudioRun(other,source)).toEqual({status:"pending",run:{...valid,ownerId:other}});
    expect(records.size).toBe(1);
  });
  it("fails closed on unavailable, corrupt, foreign, or oversized stored metadata", () => {
    const {records,source} = fixture();
    const unavailable = () => { throw new Error("storage denied"); };
    expect(restoreStudioRun(valid.ownerId,unavailable)).toEqual({status:"blocked"});
    expect(persistStudioRun(valid,unavailable)).toBe(false);
    expect(clearStudioRun(valid,unavailable)).toBe(false);
    expect(persistStudioRun({...valid,extra:"private"} as SubmittedStudioRun,source)).toBe(false);
    expect(persistStudioRun(valid,source)).toBe(true);
    const key = [...records.keys()][0];
    for (const raw of ["{", "x".repeat(1025), JSON.stringify({...valid,ownerId:other}),
      JSON.stringify({...valid,rows:0}), JSON.stringify({...valid,kind:"manual",rows:2}),
      JSON.stringify({...valid,extra:"private"})]) {
      records.set(key,raw);
      expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"blocked"});
      expect(persistStudioRun(valid,source)).toBe(false);
      expect(clearStudioRun(valid,source)).toBe(false);
      expect(records.get(key)).toBe(raw);
    }
  });
  it("never reports success when writing or removing metadata is denied", () => {
    const {source} = fixture();
    const readOnly = () => ({...source(),setItem:()=>{throw new Error("quota");}});
    expect(persistStudioRun(valid,readOnly)).toBe(false);
    expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"empty"});
    expect(persistStudioRun(valid,source)).toBe(true);
    const noRemove = () => ({...source(),removeItem:()=>{throw new Error("denied");}});
    expect(clearStudioRun(valid,noRemove)).toBe(false);
    expect(restoreStudioRun(valid.ownerId,source)).toEqual({status:"pending",run:valid});
  });
});
