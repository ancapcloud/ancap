import { describe, expect, it } from "vitest";
import { snapshotMatches, snapshotReportHref, type SnapshotResult } from "./snapshotEvidence";

const address = "0x" + "1".repeat(40);
const result: SnapshotResult = {
  subject: address, chain: "BSC", score: 20, risk_level: "high",
  is_contract_address: true, onchain_verified: false,
  token_name: null, token_symbol: null, token_decimals: null, total_supply: null,
  checks: [], disclaimer: "",
};

describe("snapshot evidence handoff", () => {
  it("only accepts the exact submitted subject and chain", () => {
    expect(snapshotMatches(result, { subject: address, chain: "BSC" })).toBe(true);
    expect(snapshotMatches(result, { subject: "Other", chain: "BSC" })).toBe(false);
    expect(snapshotMatches(result, { subject: address, chain: "Ethereum" })).toBe(false);
  });
  it("does not invent metadata, liquidity or token type, or select full unlock", () => {
    const url = new URL(snapshotReportHref(result), "https://ancap.cloud");
    expect(url.pathname).toBe("/ai/run/token-risk-report-pro");
    expect(url.searchParams.get("unlockFullResult")).toBe("0");
    expect(JSON.parse(url.searchParams.get("inputs")!)).toEqual({
      project_name: address, contract_address: address, chain: "BSC",
      token_symbol: "Unknown — confirm token symbol",
      token_type: "Unknown — confirm token type",
      liquidity_model: "Unknown — liquidity evidence required",
    });
  });
  it("preserves observed metadata and does not invent an address for a name", () => {
    const url = new URL(snapshotReportHref({ ...result, subject: "Example", is_contract_address: false, token_name: "Example & Co", token_symbol: "EX" }), "https://ancap.cloud");
    const inputs = JSON.parse(url.searchParams.get("inputs")!);
    expect(inputs).toMatchObject({ project_name: "Example & Co", token_symbol: "EX", chain: "BSC" });
    expect(inputs).not.toHaveProperty("contract_address");
  });
});
