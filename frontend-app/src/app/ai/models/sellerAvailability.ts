// Describe the owner-only listing snapshot; never probe or change a listing.
export type SellerAvailability = "mismatch" | "private" | "failed" | "expired" | "disabled" | "noConsent" | "exhausted" | "ready" | "unknown";
export type SellerSnapshot = {
  status: string;
  connection_model_matches?: boolean | null;
  checked_at?: string | null;
  paid_enabled?: boolean;
  paid_consent_at?: string | null;
  calls_left?: number;
};

export function timestamp(value: unknown): number | null {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value)) return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : null;
}

export function sellerAvailability(row: SellerSnapshot): SellerAvailability {
  if (row.connection_model_matches === false) return "mismatch";
  if (row.status === "pending" || row.status === "verified") return "private";
  if (row.status === "failed") return "failed";
  if (row.status === "expired") return "expired";
  if (row.status !== "published" || row.connection_model_matches !== true || timestamp(row.checked_at) === null) return "unknown";
  if (row.paid_enabled === false) return "disabled";
  if (row.paid_enabled !== true) return "unknown";
  if (!Number.isSafeInteger(row.calls_left) || row.calls_left! < 0) return "unknown";
  if (row.paid_consent_at === null) return "noConsent";
  if (timestamp(row.paid_consent_at) === null) return "unknown";
  if (row.calls_left === 0) return "exhausted";
  return "ready";
}
