import { describe,it,expect } from "vitest";
import { checkOwnedRun,checkRunArtifacts,checkRunRefund,RunResponseError } from "./runIdentity";
const id="11111111-1111-4111-8111-111111111111";
const other="22222222-2222-4222-8222-222222222222";
const own={id,owner_user_id:"buyer",status:"completed",workflow_slug:"test",price:{amount:"5",currency:"ACP"},inputs:{},preview:{},receipt:{proof:{}}};
const trail={workflow_run_id:id,chain_receipts:[]};
const bundle={workflow_run_id:id,run:own,chain_receipts:[],summary:{},proof_hash:"a".repeat(64)};
describe("private Workflow run identity",()=>{
  it("accepts the exact owned run and its embedded proof run",()=>{
    expect(checkOwnedRun(own,"buyer",id)).toBe(id);
    expect(()=>checkRunArtifacts(trail,bundle,"buyer",id)).not.toThrow();
  });
  for (const bad of [null, {...own,owner_user_id:"other"}, {...own,owner_user_id:undefined}, {...own,id:other}, {...own,id:"bad"}, {...own,status:"other"}, {...own,receipt:null}])
    it("rejects an invalid or foreign run",()=>expect(()=>checkOwnedRun(bad,"buyer",id)).toThrow(RunResponseError));
  it("rejects mismatched trail, bundle, or embedded run before export",()=>{
    expect(()=>checkRunArtifacts({...trail,workflow_run_id:other},bundle,"buyer",id)).toThrow();
    expect(()=>checkRunArtifacts(trail,{...bundle,workflow_run_id:other},"buyer",id)).toThrow();
    expect(()=>checkRunArtifacts(trail,{...bundle,run:{...own,owner_user_id:"other"}},"buyer",id)).toThrow();
    expect(()=>checkRunArtifacts(trail,{...bundle,run:{...own,id:other}},"buyer",id)).toThrow();
    expect(()=>checkRunArtifacts(trail,{...bundle,run:undefined},"buyer",id)).toThrow();
  });
  it("rejects refund details for a different payment or owner",()=>{
    const refund={user_id:"buyer",payment_intent_id:id};
    expect(()=>checkRunRefund(refund,"buyer",id)).not.toThrow();
    expect(()=>checkRunRefund({...refund,user_id:"other"},"buyer",id)).toThrow();
    expect(()=>checkRunRefund({...refund,payment_intent_id:other},"buyer",id)).toThrow();
  });
});
