import { describe, expect, it } from "vitest";
import { orderLink, orderId } from "../../models/orderLink";
import { readOrderDetail } from "./orderDetail";

const id = "b21354ec-667f-418c-92b8-d2b627cbc446";
const other = "b21354ec-667f-418c-92b8-d2b627cbc447";
const row = { quote_id:id, status:"review", charge_acp:"1.00", model:"Qwen",
  answer:"Recorded result", created_at:"2026-12-30T10:00:00Z", due_at:"2027-01-01T10:00:00Z",
  receipt:other, mode:"sequential", step_receipts:[], private_field:"secret" };
describe("private AI order links", () => {
  it("uses only the exact opaque UUID, not payload URLs or arbitrary path fragments", () => {
    expect(orderId(id.toUpperCase())).toBe(id);
    expect(orderLink(id)).toBe("/ai/orders/" + id);
    for(const bad of [null, {}, "quote", "../orders", "https://example.test", id+"?secret=1", id+"#foo"]) {
      expect(orderLink(bad)).toBe("/ai/models#orders");
    }
  });
  it("reads only whitelisted fields from the authenticated exact response", () => {
    const actual=readOrderDetail(row,id);
    expect(actual).toMatchObject({quote_id:id,status:"review",answer:"Recorded result",charge_acp:"1.00",receipt:other});
    expect(actual).not.toHaveProperty("private_field");
    expect(readOrderDetail({...row,answer:null,due_at:null,receipt:null,status:"refunded"},id)?.answer).toBeNull();
  });
  it("fails closed on mismatched ID, status, missing required data and invalid types", () => {
    for(const bad of [null, [], {}, {...row,quote_id:other}, {...row,status:"complete"},
      {...row,charge_acp:"NaN"}, {...row,charge_acp:1}, {...row,answer:{}}, {...row,model:""},
      {...row,created_at:"invalid"}, {...row,due_at:{}}, {...row,receipt:"invalid"}, {...row,mode:"unknown"}]) {
      expect(readOrderDetail(bad,id)).toBeNull();
    }
  });
});

describe("stored answer hash", () => {
  it("only keeps a properly formatted server hash with an actual answer", () => {
    const hash="a".repeat(64);
    expect(readOrderDetail({...row,answer_sha256:hash},id)?.answer_sha256).toBe(hash);
    for(const answer_sha256 of [undefined,null,"",hash.toUpperCase(),hash+"a",{}]) {
      expect(readOrderDetail({...row,answer_sha256},id)?.answer_sha256).toBeNull();
    }
    expect(readOrderDetail({...row,answer:null,answer_sha256:hash},id)?.answer_sha256).toBeNull();
  });
});
