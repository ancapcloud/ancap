import { pageMetadata, publicPageMetadata } from "@/lib/siteSeo";

export type ReportSearchParams = Record<string, string | string[] | undefined>;

export function isReportRecovery(query: ReportSearchParams) {
  // Any presence of the order parameter (even empty or malformed) denotes a
  // private recovery URL, never a separate public landing page.
  return Object.hasOwn(query, "run");
}

export function reportPageMetadata(query: ReportSearchParams) {
  return isReportRecovery(query)
    ? pageMetadata("/ai/reports", "Business report order", "Sign in to review an existing report order in your own account.", false)
    : publicPageMetadata("/ai/reports");
}
