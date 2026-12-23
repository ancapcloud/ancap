import { describe, expect, it } from "vitest";
import { oauthErrorMessage } from "../oauthLogin";
import { auth } from "../api";

describe("oauth login helpers", () => {
  it("explains fail-closed Google configuration", () => {
    expect(oauthErrorMessage("not_configured", "google")).toContain("Google");
    expect(oauthErrorMessage("not_configured", "google")).not.toContain("Twitter");
  });

  it("builds Google start URLs on the existing API base", () => {
    const url = auth.oauthStartUrl("google", "/dashboard", "REF1");
    expect(url).toContain("/auth/oauth/google/start");
    expect(url).toContain("next=%2Fdashboard");
    expect(url).toContain("ref=REF1");
  });
});
