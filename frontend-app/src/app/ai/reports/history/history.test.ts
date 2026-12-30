import { describe, expect, it } from "vitest";
import { parseReportHistory } from "./history";

const item = {id:"b21354ec-667f-418c-92b8-d2b627cbc446", workflow_slug:"agency-cart-review", status:"quoted", created_at:"2026-12-30T01:00:00Z"};

describe("business report history", () => {
  it("uses only the four metadata fields from an owned response", () => {
    expect(parseReportHistory({owner_user_id:"me", items:[{...item, inputs:"Private"}], has_more:false}, "me"))
      .toEqual({items:[item], has_more:false});
  });
  it("rejects foreign ownership, duplicate IDs, bad slugs and invalid link identifiers", () => {
    for (const data of [
      {owner_user_id:"other", items:[item], has_more:false},
      {owner_user_id:"me", items:[item,item], has_more:false},
      {owner_user_id:"me", items:[{...item, workflow_slug:["agency-cart-review"]}], has_more:false},
      {owner_user_id:"me", items:[{...item, id:"../../other"}],has_more:false},
      {owner_user_id:"me", items:[{...item, status:"unknown"}],has_more:false},
      {owner_user_id:"me", items:[item],has_more:true},
    ]) expect(() => parseReportHistory(data, "me")).toThrow();
  });
});
