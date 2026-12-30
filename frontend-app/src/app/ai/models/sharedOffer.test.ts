import {describe,expect,it} from "vitest";
import {offerHref,readSharedOffer,sameSharedOffer} from "./sharedOffer";
const id="b21354ec-667f-418c-92b8-d2b627cbc446",other="b21354ec-667f-418c-92b8-d2b627cbc447";
const offer={id,model:"Qwen",price_eur:"0.13",runtime:"local",checked_at:"2026-12-30T12:00:00Z",latency_ms:25,
  paid_available:true,check_fresh:true,per_request:{charge_acp:"13.00",racp_equivalent:"130.00",fee_acp:"1.30",provider_acp:"11.70"},
  connection_id:"secret",owner:"private"};
describe("exact public offer links",()=>{
  it("uses only the public opaque UUID, never URL fragments or query values",()=>{
    expect(offerHref(id.toUpperCase())).toBe("/ai/models/offer/"+id);
    for(const bad of [null,{},"../offers","https://example.test",id+"?secret=1",id+"#x"])expect(offerHref(bad)).toBeNull();
  });
  it("requires a fresh, orderable exact public offer and whitelists display fields",()=>{
    expect(readSharedOffer(offer,id)).toMatchObject({id,model:"Qwen",price_eur:"0.13"});
    expect(readSharedOffer(offer,id)).not.toHaveProperty("connection_id");
    expect(readSharedOffer(offer,id)).not.toHaveProperty("owner");
    for(const bad of [{...offer,id:other},{...offer,paid_available:false},{...offer,check_fresh:false},
      {...offer,check_fresh:undefined},{...offer,price_eur:"0"},{...offer,price_eur:"NaN"},
      {...offer,model:""},{...offer,runtime:undefined},{...offer,checked_at:"invalid"},
      {...offer,per_request:{...offer.per_request,charge_acp:"0"}},{...offer,latency_ms:-1}]) {
      expect(readSharedOffer(bad,id)).toBeNull();
    }
  });
  it("blocks changed buyer terms instead of substituting a model or price",()=>{
    const exact=readSharedOffer(offer,id)!;
    expect(sameSharedOffer(exact,exact)).toBe(true);
    expect(sameSharedOffer(exact,null)).toBe(false);
    for(const changed of [{...exact,model:"different"},{...exact,price_eur:"0.14"},{...exact,checked_at:"2026-12-30T13:00:00Z"},
      {...exact,per_request:{...exact.per_request,charge_acp:"14.00"}}])expect(sameSharedOffer(exact,changed)).toBe(false);
  });
});
