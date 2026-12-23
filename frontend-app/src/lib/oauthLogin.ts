export type OAuthProviderName = "google" | "twitter";

export function oauthErrorMessage(code: string | null | undefined, provider: string | null | undefined): string {
  const label = provider === "twitter" || provider === "x" ? "Twitter/X" : provider === "google" ? "Google" : "Social";
  switch ((code || "").trim()) {
    case "not_configured":
      return `${label} sign-in is not configured on this ANCAP deployment yet.`;
    case "provider_denied":
      return `${label} sign-in was cancelled.`;
    case "invalid_state":
    case "invalid_callback":
      return `${label} sign-in expired. Please try again.`;
    case "identity_conflict":
      return `This ANCAP account is already linked to a different ${label} identity.`;
    case "provider_error":
      return `${label} sign-in failed. Please try again.`;
    default:
      return code ? `${label} sign-in failed.` : "";
  }
}
