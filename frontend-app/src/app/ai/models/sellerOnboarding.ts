// Only opaque identifiers survive an interrupted two-request onboarding.
// No credential, form value, or provider response is stored for recovery.
export type SellerRecovery = { owner: string; connectionId: string | null };
const uuid = (value: unknown): value is string =>
  typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function savedConnectionId(value: unknown, kind: string, model: string, name: string): string | null {
  return record(value) && uuid(value.id) && value.kind === kind && value.name === name &&
    value.credential_stored === true && value.allow_delivery === false &&
    record(value.config) && value.config.model === model ? value.id : null;
}

export function savedPrivateOffer(value: unknown, connectionId: string, model: string): boolean {
  return record(value) && uuid(value.id) && value.connection_id === connectionId &&
    value.model === model && value.status === "pending";
}

// The workspace snapshot explicitly names the authenticated owner. The other
// endpoint is owner-scoped; reject incomplete/ambiguous identities before
// allowing the recovery UI to say whether a specific connection was listed.
export function recoverySnapshotValid(workspace: unknown, offers: unknown, owner: string): boolean {
  if (!record(workspace) || workspace.user_id !== owner ||
      !Array.isArray(workspace.connections) || !Array.isArray(offers)) return false;
  const ids = new Set<string>();
  for (const row of workspace.connections) {
    if (!record(row) || !uuid(row.id) || ids.has(row.id) ||
        typeof row.name !== "string" || typeof row.kind !== "string" ||
        typeof row.credential_stored !== "boolean") return false;
    ids.add(row.id);
  }
  const offerIds = new Set<string>();
  const listed = new Set<string>();
  for (const row of offers) {
    if (!record(row) || !uuid(row.id) || offerIds.has(row.id) ||
        !uuid(row.connection_id) || !ids.has(row.connection_id) || listed.has(row.connection_id) ||
        typeof row.model !== "string" || typeof row.price_eur !== "string" ||
        !["pending", "published", "verified", "failed", "expired"].includes(String(row.status))) return false;
    offerIds.add(row.id);
    listed.add(row.connection_id);
  }
  return true;
}
