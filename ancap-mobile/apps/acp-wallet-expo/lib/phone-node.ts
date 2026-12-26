import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";

const STORE_OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

export const KEY_PHONE_SESSION = "ancap_phone_session";
export const KEY_PHONE_NODE = "ancap_phone_node";
export const PHONE_HEARTBEAT_MS = 30_000;

export const NODE_CONSENT = {
  terms_version: "2026-12-24",
  unified_system: true,
  spare_capacity: true,
  acp_completed_work: true,
  checked_model_classes: true,
  pause_and_ceiling: true,
  reassembly_opted_in: true,
} as const;

export type PhonePlatform = "android" | "ios";

export type StoredPhoneNode = {
  id: string;
  token: string;
  platform: PhonePlatform;
};

export function walletApiBase(): string {
  const raw = process.env.EXPO_PUBLIC_ANCAP_API_BASE?.trim();
  return raw || "https://api.ancap.cloud/v1";
}

export function phonePlatformFromOs(os: string = Platform.OS): PhonePlatform | null {
  if (os === "android") return "android";
  if (os === "ios") return "ios";
  return null;
}

export function phoneHeartbeatMetrics(cpuCount = 1): {
  cpu_count: number;
  cpu_percent: number;
  ram_total_mb: number;
  ram_used_mb: number;
} {
  return {
    cpu_count: Math.max(1, cpuCount),
    cpu_percent: 90,
    ram_total_mb: 1,
    ram_used_mb: 1,
  };
}

async function readJson(key: string): Promise<unknown> {
  const raw = await SecureStore.getItemAsync(key, STORE_OPTIONS);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export async function loadPhoneSession(): Promise<string | null> {
  const value = await SecureStore.getItemAsync(KEY_PHONE_SESSION, STORE_OPTIONS);
  return value && value.length > 10 ? value : null;
}

export async function savePhoneSession(token: string): Promise<void> {
  await SecureStore.setItemAsync(KEY_PHONE_SESSION, token, STORE_OPTIONS);
}

export async function clearPhoneSession(): Promise<void> {
  await SecureStore.deleteItemAsync(KEY_PHONE_SESSION);
}

export async function loadStoredPhoneNode(): Promise<StoredPhoneNode | null> {
  const parsed = (await readJson(KEY_PHONE_NODE)) as StoredPhoneNode | null;
  if (
    parsed &&
    typeof parsed.id === "string" &&
    typeof parsed.token === "string" &&
    parsed.token.length >= 30 &&
    (parsed.platform === "android" || parsed.platform === "ios")
  ) {
    return parsed;
  }
  return null;
}

export async function saveStoredPhoneNode(node: StoredPhoneNode): Promise<void> {
  await SecureStore.setItemAsync(KEY_PHONE_NODE, JSON.stringify(node), STORE_OPTIONS);
}

export async function clearStoredPhoneNode(): Promise<void> {
  await SecureStore.deleteItemAsync(KEY_PHONE_NODE);
}

async function api(
  path: string,
  options: RequestInit & { session?: string | null; nodeToken?: string | null } = {},
) {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.body ? { "Content-Type": "application/json" } : {}),
  };
  if (options.session) headers.Authorization = `Bearer ${options.session}`;
  if (options.nodeToken) headers["X-Node-Token"] = options.nodeToken;
  const response = await fetch(`${walletApiBase()}${path}`, {
    ...options,
    headers,
  });
  if (response.status === 204) return null;
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : `HTTP ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

export async function loginPhoneOwner(email: string, password: string): Promise<string> {
  const data = await api("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  const token = String(data?.access_token || "");
  if (!token) throw new Error("Sign-in did not return a session");
  await savePhoneSession(token);
  return token;
}

export async function readPhoneConsent(session: string) {
  return api("/compute/node-consent", { session });
}

export async function recordPhoneConsent(session: string, modelDownload = false) {
  return api("/compute/node-consent", {
    method: "POST",
    session,
    body: JSON.stringify({ ...NODE_CONSENT, model_download: modelDownload === true }),
  });
}

export async function readPhoneOwner(session: string) {
  return api("/phone-node/me", { session });
}

export async function joinThisPhone(session: string, platform: PhonePlatform) {
  const created = await api("/phone-node/join", {
    method: "POST",
    session,
    body: JSON.stringify({
      name: platform === "ios" ? "iPhone" : "Android phone",
      platform,
    }),
  });
  const stored = {
    id: String(created.id),
    token: String(created.token),
    platform,
  };
  await saveStoredPhoneNode(stored);
  return stored;
}

export async function heartbeatPhoneNode(node: StoredPhoneNode) {
  try {
    await api(`/compute/nodes/${node.id}/heartbeat`, {
      method: "POST",
      nodeToken: node.token,
      body: JSON.stringify(phoneHeartbeatMetrics()),
    });
  } catch (error) {
    if (error instanceof Error && /credential|403/i.test(error.message)) {
      await clearStoredPhoneNode();
    }
    throw error;
  }
}

export async function setPhonePaused(session: string, nodeId: string, paused: boolean) {
  return api(`/compute/nodes/${nodeId}/controls`, {
    method: "POST",
    session,
    body: JSON.stringify({ paused }),
  });
}
