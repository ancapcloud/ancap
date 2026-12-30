import { describe, expect, it } from "vitest";
import { recoverySnapshotValid, savedConnectionId, savedPrivateOffer } from "./sellerOnboarding";

const id = "11111111-1111-4111-8111-111111111111";
const otherId = "22222222-2222-4222-8222-222222222222";
const connection = { id, name: "My connection", kind: "anthropic",
  credential_stored: true, allow_delivery: false, config: { model: "demo" } };
const offer = { id: otherId, connection_id: id, model: "demo", price_eur: "0.13", status: "pending" };
const snapshot = { user_id: "seller", connections: [connection] };

describe("seller onboarding recovery", () => {
  it("accepts only the confirmed configured connection and exact private offer", () => {
    expect(savedConnectionId(connection, "anthropic", "demo", "My connection")).toBe(id);
    expect(savedConnectionId({...connection, id: "invalid"}, "anthropic", "demo", "My connection")).toBeNull();
    expect(savedConnectionId({...connection, credential_stored: false}, "anthropic", "demo", "My connection")).toBeNull();
    expect(savedConnectionId({...connection, allow_delivery: true}, "anthropic", "demo", "My connection")).toBeNull();
    expect(savedConnectionId(connection, "openai", "demo", "My connection")).toBeNull();
    expect(savedConnectionId(connection, "anthropic", "changed", "My connection")).toBeNull();
    expect(savedConnectionId(connection, "anthropic", "demo", "Different")).toBeNull();
    expect(savedPrivateOffer(offer, id, "demo")).toBe(true);
    expect(savedPrivateOffer({...offer, connection_id: otherId}, id, "demo")).toBe(false);
    expect(savedPrivateOffer({...offer, status: "published"}, id, "demo")).toBe(false);
    expect(savedPrivateOffer({...offer, model: "different"}, id, "demo")).toBe(false);
    expect(savedPrivateOffer({id: otherId}, id, "demo")).toBe(false);
  });
  it("requires the current owner's structurally complete, unambiguous snapshots", () => {
    expect(recoverySnapshotValid(snapshot, [], "seller")).toBe(true);
    expect(recoverySnapshotValid(snapshot, [offer], "seller")).toBe(true);
    expect(recoverySnapshotValid(snapshot, [offer], "other")).toBe(false);
    expect(recoverySnapshotValid({connections: [connection]}, [offer], "seller")).toBe(false);
    expect(recoverySnapshotValid({...snapshot, connections: [connection, connection]}, [], "seller")).toBe(false);
    expect(recoverySnapshotValid({...snapshot, connections: []}, [offer], "seller")).toBe(false);
    expect(recoverySnapshotValid(snapshot, [offer, {...offer, id}], "seller")).toBe(false);
    expect(recoverySnapshotValid(snapshot, [{...offer, status: "unknown"}], "seller")).toBe(false);
    expect(recoverySnapshotValid(snapshot, null, "seller")).toBe(false);
  });
});
