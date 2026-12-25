import { beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, string>();

vi.mock("expo-secure-store", () => ({
  WHEN_UNLOCKED_THIS_DEVICE_ONLY: "WHEN_UNLOCKED_THIS_DEVICE_ONLY",
  getItemAsync: async (key: string) => store.get(key) ?? null,
  setItemAsync: async (key: string, value: string) => {
    store.set(key, value);
  },
  deleteItemAsync: async (key: string) => {
    store.delete(key);
  },
}));

vi.mock("react-native", () => ({
  Platform: { OS: "android" },
}));

import {
  KEY_PHONE_NODE,
  joinThisPhone,
  loadStoredPhoneNode,
  phoneHeartbeatMetrics,
  phonePlatformFromOs,
} from "./phone-node";

describe("wallet phone node", () => {
  beforeEach(() => {
    store.clear();
    vi.unstubAllGlobals();
  });

  it("maps android and ios and ignores other platforms", () => {
    expect(phonePlatformFromOs("android")).toBe("android");
    expect(phonePlatformFromOs("ios")).toBe("ios");
    expect(phonePlatformFromOs("web")).toBeNull();
  });

  it("does not invent spare capacity", () => {
    const metrics = phoneHeartbeatMetrics(4);
    expect(metrics.cpu_percent).toBe(90);
    expect(metrics.ram_total_mb).toBe(metrics.ram_used_mb);
  });

  it("stores the node token only in secure storage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        status: 201,
        text: async () =>
          JSON.stringify({
            id: "11111111-1111-1111-1111-111111111111",
            token: "b".repeat(32),
          }),
      })),
    );
    const stored = await joinThisPhone("session-token-value", "android");
    expect(stored.token).toHaveLength(32);
    expect(store.get(KEY_PHONE_NODE)).toContain(stored.token);
    expect((await loadStoredPhoneNode())?.id).toBe(stored.id);
  });
});
