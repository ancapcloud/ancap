import { describe, expect, it } from "vitest";
import {
  detectPhonePlatform,
  phoneHeartbeatMetrics,
  readStoredPhoneNode,
  writeStoredPhoneNode,
} from "./phoneNode";

describe("phone node helpers", () => {
  it("detects android and ios and ignores a desktop browser", () => {
    expect(detectPhonePlatform("Mozilla/5.0 (Linux; Android 14)")).toBe("android");
    expect(detectPhonePlatform("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)")).toBe("ios");
    expect(detectPhonePlatform("Mozilla/5.0 (Windows NT 10.0; Win64; x64)")).toBeNull();
  });

  it("does not invent spare capacity when the browser cannot measure load", () => {
    const unknown = phoneHeartbeatMetrics({ hardwareConcurrency: 6 });
    expect(unknown.cpu_percent).toBe(90);
    expect(unknown.ram_total_mb).toBe(1);
    expect(unknown.ram_used_mb).toBe(1);
    const measured = phoneHeartbeatMetrics({ hardwareConcurrency: 8, deviceMemory: 4 });
    expect(measured.ram_total_mb).toBe(4096);
    expect(measured.ram_used_mb).toBe(4096);
  });

  it("stores the node token only in local storage and never as a page field", () => {
    const memory = new Map<string, string>();
    const storage = {
      getItem: (key: string) => memory.get(key) ?? null,
      setItem: (key: string, value: string) => {
        memory.set(key, value);
      },
    };
    writeStoredPhoneNode(
      {
        id: "11111111-1111-1111-1111-111111111111",
        token: "a".repeat(32),
        platform: "android",
      },
      storage,
    );
    expect(readStoredPhoneNode(storage)?.token).toHaveLength(32);
    expect([...memory.values()][0]).toContain("token");
  });
});
