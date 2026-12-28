import { describe, expect, it } from "vitest";
import { maxComparedOffers, toggleOfferSnapshot, type OfferSnapshot } from "./offerSnapshots";

const time = "2026-12-28T19:00:00Z";
const row = {
  id: "one", model: "Qwen", price_eur: "0.13", latency_ms: 52,
  checked_at: "2026-12-28T18:00:00Z", runtime: "local" as const,
  per_request: { charge_acp: "13.00", fee_acp: "1.30" },
  paid_available: true, connection_id: "not-a-public-comparison-field",
};

describe("public offer snapshots", () => {
  it("copies only public comparison fields, not mutable checkout/connection data", () => {
    const input = {...row, per_request: {...row.per_request}};
    const selected = toggleOfferSnapshot([], input, time);
    input.per_request.charge_acp = "99.00";
    input.price_eur = "0.99";
    expect(selected).toEqual([{
      id: "one", model: "Qwen", priceEur: "0.13", chargeAcp: "13.00",
      runtime: "local", lastCheck: row.checked_at, latencyMs: 52, selectedAt: time,
    }]);
  });
  it("does not silently replace a snapshot when the same listing changes", () => {
    const selected = toggleOfferSnapshot([], row, time);
    const changed = {...row, price_eur:"0.20", per_request:{charge_acp:"20.00"}};
    const removed = toggleOfferSnapshot(selected, changed, time);
    expect(removed).toEqual([]);
    expect(selected[0].chargeAcp).toBe("13.00");
    expect(toggleOfferSnapshot(removed, changed, time)[0].chargeAcp).toBe("20.00");
  });
  it("keeps up to five distinct listings, even when model names match", () => {
    let selected: OfferSnapshot[] = [];
    for(let i=0; i<10; i++) selected = toggleOfferSnapshot(selected,{...row,id:String(i)},time);
    expect(selected.map(o=>o.id)).toEqual(["0","1","2","3","4"]);
    expect(selected).toHaveLength(maxComparedOffers);
    selected = toggleOfferSnapshot(selected,{...row,id:"2"},time);
    expect(selected.map(o=>o.id)).toEqual(["0","1","3","4"]);
    expect(toggleOfferSnapshot(selected,{...row,id:"new"},time)).toHaveLength(5);
  });
  it("matches the catalogue's default external runtime label", () => {
    expect(toggleOfferSnapshot([],{...row,runtime:undefined},time)[0].runtime).toBe("hosted");
  });
});
