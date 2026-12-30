import { describe, expect, it } from "vitest";
import { parseReportReadiness } from "./reportReadiness";

describe("report configuration preflight", () => {
  it("only accepts explicit configuration evidence with no live verification", () => {
    expect(parseReportReadiness({status:"configured",reason:"configuration_present",live_verified:false})).toBe("configured");
    expect(parseReportReadiness({status:"unavailable",reason:"provider_not_configured",live_verified:false})).toBe("provider_not_configured");
    expect(parseReportReadiness({status:"unavailable",reason:"eur_pricing_unavailable",live_verified:false})).toBe("eur_pricing_unavailable");
    for(const invalid of [null, [], {}, {status:"configured",reason:"configuration_present"},
      {status:"configured",reason:"configuration_present",live_verified:true},
      {status:"configured",reason:"provider_not_configured",live_verified:false},
      {status:"unavailable",reason:"invalid",live_verified:false}]) {
      expect(parseReportReadiness(invalid)).toBe("unknown");
    }
  });
});
