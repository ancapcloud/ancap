import { describe, expect, it } from "vitest";
import { reviewTerms, decisionReply, decisionRead, advanceObserved, sameDecisionOrder } from "./orderDecision";

const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
const other = "b21354ec-667f-418c-92b8-d2b627cbc447";
const order = { quote_id:id, status:"review", charge_acp:"13.00", model:"Qwen",
  answer:"Delivered", created_at:"2026-12-30T10:00:00Z", due_at:"2027-01-01T10:00:00Z" };
const terms = reviewTerms(order)!;

describe("AI acceptance reconciliation", () => {
  it("binds the decision to real review terms and an exact positive cent amount", () => {
    expect(terms).toMatchObject({id,cents:"1300",amount:"13.00",answer:"Delivered"});
    for (const bad of [{...order,quote_id:"quote"},{...order,status:"paid"},
      {...order,charge_acp:"0.00"},{...order,charge_acp:"13.001"},{...order,charge_acp:13},
      {...order,due_at:null},{...order,answer:{}},{...order,created_at:"invalid"}]) expect(reviewTerms(bad)).toBeNull();
  });
  it("confirms only the intended status on the exact decision response", () => {
    const paid = {...order,status:"paid",due_at:null};
    expect(decisionReply(paid,terms,"accept")).toBe("paid");
    expect(decisionReply({...paid,charge_acp:"13.0"},terms,"accept")).toBe("paid");
    expect(decisionReply({...paid,status:"disputed"},terms,"dispute")).toBe("disputed");
    for (const bad of [null, {}, {...paid,quote_id:other}, {...paid,charge_acp:"14.00"},
      {...paid,created_at:"2026-12-29T10:00:00Z"},{...paid,due_at:order.due_at},
      {...paid,status:"disputed"},order]) expect(decisionReply(bad,terms,"accept")).toBeNull();
  });
  it("allows explicit same-action review retry only on matching exact evidence", () => {
    expect(decisionRead(order,terms)).toBe("review");
    for (const bad of [null, {}, {...order,quote_id:other},{...order,charge_acp:"14.00"},
      {...order,model:"Other"},{...order,answer:"Edited"},{...order,due_at:"2027-01-02T10:00:00Z"},
      {...order,status:"reserved"},{...order,status:"unknown"}]) expect(decisionRead(bad,terms)).toBeNull();
    expect(decisionRead({...order,status:"refunded",due_at:null},terms)).toBe("refunded");
  });
  it("accepts only exact terminal progression from a confirmed dispute", () => {
    const state = {terms,action:"dispute",phase:"resolved",observed:"disputed"} as const;
    const final = {...order,status:"paid",due_at:null};
    expect(advanceObserved(final,state)).toBe("paid");
    expect(advanceObserved({...final,quote_id:other},state)).toBeNull();
    expect(advanceObserved({...final,charge_acp:"14.00"},state)).toBeNull();
    expect(advanceObserved(order,state)).toBeNull();
    expect(advanceObserved({...final,status:"refunded"},{...state,observed:"paid"})).toBeNull();
    expect(sameDecisionOrder({...order,quote_id:other},terms)).toBe(false);
  });
});
