export type SnapshotCheck = {
  key: string;
  label: string;
  status: "pass" | "warn" | "needs_evidence";
  note: string;
};

export type SnapshotResult = {
  subject: string;
  chain: string;
  score: number;
  risk_level: "low" | "medium" | "high";
  is_contract_address: boolean;
  onchain_verified: boolean;
  token_name: string | null;
  token_symbol: string | null;
  token_decimals: number | null;
  total_supply: string | null;
  checks: SnapshotCheck[];
  disclaimer: string;
};

// Only evidence matching the exact submitted input is eligible for display.
export function snapshotMatches(result: SnapshotResult, submitted: { subject: string; chain: string }): boolean {
  return result.subject === submitted.subject && result.chain === submitted.chain;
}

export function snapshotReportHref(result: SnapshotResult): string {
  return `/ai/run/token-risk-report-pro?prefill=1&inputs=${encodeURIComponent(JSON.stringify({
    project_name: result.token_name || result.subject,
    token_symbol: result.token_symbol || "Unknown — confirm token symbol",
    chain: result.chain,
    token_type: "Unknown — confirm token type",
    liquidity_model: "Unknown — liquidity evidence required",
    ...(result.is_contract_address ? { contract_address: result.subject } : {}),
  }))}&paymentCurrency=ACP&unlockFullResult=0`;
}
