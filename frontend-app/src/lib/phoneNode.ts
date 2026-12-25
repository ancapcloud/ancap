export const PHONE_NODE_STORAGE_KEY = "ancap.phoneNode";
export const PHONE_HEARTBEAT_MS = 30_000;

export type PhonePlatform = "android" | "ios";

export type StoredPhoneNode = {
  id: string;
  token: string;
  platform: PhonePlatform;
};

export function detectPhonePlatform(userAgent: string): PhonePlatform | null {
  if (/Android/i.test(userAgent)) return "android";
  if (/iPhone|iPad|iPod/i.test(userAgent)) return "ios";
  return null;
}

export function phoneHeartbeatMetrics(
  nav: {
    hardwareConcurrency?: number;
    deviceMemory?: number;
  } = typeof navigator === "undefined"
    ? {}
    : (navigator as Navigator & { deviceMemory?: number }),
): {
  cpu_count: number;
  cpu_percent: number;
  ram_total_mb: number;
  ram_used_mb: number;
} {
  const cpuCount = Math.max(1, Number(nav.hardwareConcurrency) || 1);
  const deviceMemory = Number(nav.deviceMemory);
  if (Number.isFinite(deviceMemory) && deviceMemory > 0) {
    const total = Math.max(1, Math.round(deviceMemory * 1024));
    return {
      cpu_count: cpuCount,
      cpu_percent: 90,
      ram_total_mb: total,
      ram_used_mb: total,
    };
  }
  return {
    cpu_count: cpuCount,
    cpu_percent: 90,
    ram_total_mb: 1,
    ram_used_mb: 1,
  };
}

export function readStoredPhoneNode(
  storage: Pick<Storage, "getItem"> | null = typeof localStorage === "undefined"
    ? null
    : localStorage,
): StoredPhoneNode | null {
  if (!storage) return null;
  const raw = storage.getItem(PHONE_NODE_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredPhoneNode;
    if (
      parsed &&
      typeof parsed.id === "string" &&
      typeof parsed.token === "string" &&
      parsed.token.length >= 30 &&
      (parsed.platform === "android" || parsed.platform === "ios")
    ) {
      return parsed;
    }
  } catch {
    return null;
  }
  return null;
}

export function writeStoredPhoneNode(
  node: StoredPhoneNode,
  storage: Pick<Storage, "setItem"> | null = typeof localStorage === "undefined"
    ? null
    : localStorage,
) {
  storage?.setItem(PHONE_NODE_STORAGE_KEY, JSON.stringify(node));
}

export function clearStoredPhoneNode(
  storage: Pick<Storage, "removeItem"> | null = typeof localStorage === "undefined"
    ? null
    : localStorage,
) {
  storage?.removeItem(PHONE_NODE_STORAGE_KEY);
}
