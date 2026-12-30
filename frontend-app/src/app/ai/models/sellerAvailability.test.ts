import { describe, expect, it } from "vitest";
import { sellerAvailability, timestamp, type SellerSnapshot } from "./sellerAvailability";
const row: SellerSnapshot = { status: "published", connection_model_matches:true, checked_at: "2026-12-29T05:30:00.123456Z", paid_enabled: true, paid_consent_at: "2026-12-29T05:30:00+00:00", calls_left: 2 };
describe("seller readiness snapshot", () => {
  it("respects server states even if old consent and capacity remain", () => {
    for (const [status,state] of [["pending","private"],["verified","private"],["failed","failed"],["expired","expired"]])
      expect(sellerAvailability({...row,status})).toBe(state);
  });
  it("never reports a mismatched model as ready even with existing consent",()=>{
    expect(sellerAvailability({...row,connection_model_matches:false})).toBe("mismatch");
    expect(sellerAvailability({...row,status:"pending",connection_model_matches:false})).toBe("mismatch");
    expect(sellerAvailability({...row,connection_model_matches:null})).toBe("unknown");
    expect(sellerAvailability({...row,connection_model_matches:undefined})).toBe("unknown");
  });
  it("distinguishes platform switch, consent, exhausted budget and ready", () => {
    expect(sellerAvailability({...row,paid_enabled:false})).toBe("disabled");
    expect(sellerAvailability({...row,paid_consent_at:null,calls_left:0})).toBe("noConsent");
    expect(sellerAvailability({...row,calls_left:0})).toBe("exhausted");
    expect(sellerAvailability(row)).toBe("ready");
  });
  it("does not imply readiness for missing or invalid fields", () => {
    for (const patch of [{status:"new"},{checked_at:null},{checked_at:"yesterday"},{paid_enabled:undefined},{calls_left:undefined},{calls_left:-1},{calls_left:1.2},{paid_consent_at:undefined},{paid_consent_at:"2026-12-29"}])
      expect(sellerAvailability({...row,...patch})).toBe("unknown");
  });
  it("reads UTC and offset timestamps; rejects missing timezone", () => {
    expect(timestamp("2026-12-29T06:30:00+01:00")).toBe(timestamp("2026-12-29T05:30:00Z"));
    expect(timestamp("2026-12-29T05:30:00")).toBeNull();
    expect(timestamp(null)).toBeNull();
  });
});
