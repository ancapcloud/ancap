import { describe, expect, it } from "vitest";
import { emptyTokenRiskForm, readTokenRiskForm, tokenRiskInputs, isTokenRiskWorkflow } from "./tokenRiskInputs";

describe("evidence-only token risk form", () => {
  it("does not submit presumed facts", () => {
    expect(tokenRiskInputs(emptyTokenRiskForm())).toEqual({});
    expect(isTokenRiskWorkflow("token-risk-report")).toBe(true);
    expect(isTokenRiskWorkflow("token-risk-report-pro")).toBe(true);
    expect(isTokenRiskWorkflow("token-listing-pack")).toBe(false);
  });

  it("round trips all representable fields and ordered competitors", () => {
    const values = {
      project_name: "Example", token_symbol: "EX", token: "sample-ref",
      contract_address: "sample-address", chain: "ExampleNet",
      token_type: "Unknown — confirm token type",
      liquidity_model: "Unknown — liquidity evidence required",
      geography: "Germany", competitors: ["First", "Second", "First"],
    };
    expect(tokenRiskInputs(readTokenRiskForm(values)!)).toEqual(values);
  });

  it("omits blanks and trims explicit form edits", () => {
    expect(tokenRiskInputs({
      ...emptyTokenRiskForm(), chain: "  ExampleNet ", competitors_text: " First \n\n Second\r\n First ",
    })).toEqual({ chain: "ExampleNet", competitors: ["First", "Second", "First"] });
  });

  it.each([
    { source_urls: ["example"] }, { symbol: "alias" }, { chain: 12 }, { chain: null },
    { chain: "" }, { chain: " padded " }, { chain: "A\nB" }, { competitors: [] },
    { competitors: [1] }, { competitors: [""] }, { competitors: ["A\nB"] },
    { competitors: [" padded "] }, { competitors: "A" }, ["value"], null,
  ])("keeps unrepresentable payloads in raw JSON", input => {
    expect(readTokenRiskForm(input)).toBeNull();
  });
});
