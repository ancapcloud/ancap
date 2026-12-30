export type ReportReadiness = "checking" | "configured" | "provider_not_configured" | "eur_pricing_unavailable" | "unknown";

// Configuration does not establish provider reachability, quota, or quality.
export function parseReportReadiness(value: unknown): ReportReadiness {
  if (!value || typeof value !== "object" || Array.isArray(value)) return "unknown";
  const row = value as Record<string, unknown>;
  if (row.live_verified !== false) return "unknown";
  if (row.status === "configured" && row.reason === "configuration_present") return "configured";
  if (row.status === "unavailable" &&
      (row.reason === "provider_not_configured" || row.reason === "eur_pricing_unavailable")) return row.reason;
  return "unknown";
}
