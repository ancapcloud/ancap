import { beforeEach, describe, expect, it, vi } from "vitest";

const connect = vi.fn();
const getProvider = vi.fn();
const createEVMClient = vi.fn(async () => ({ connect, getProvider }));
const getPreferredEvmProvider = vi.fn();

vi.mock("@metamask/connect-evm", () => ({
  createEVMClient,
}));

vi.mock("@/lib/evmProvider", () => ({
  getPreferredEvmProvider,
}));

describe("resolveEvmProvider", () => {
  it.each(["123", "xyz", "0xGG", " 0x1237", "0x1237 "])("rejects malformed chain ID %s before connecting", async chainId => {
    getPreferredEvmProvider.mockReturnValue(undefined);
    const { resolveEvmProvider } = await import("../metamaskConnect");
    await expect(resolveEvmProvider([chainId])).rejects.toThrow("chainIds array is empty");
    expect(createEVMClient).not.toHaveBeenCalled();
  });
  beforeEach(() => {
    vi.resetModules();
    connect.mockReset();
    getProvider.mockReset();
    createEVMClient.mockClear();
    getPreferredEvmProvider.mockReset();
    Object.defineProperty(globalThis, "window", {
      value: { location: { origin: "https://ancap.cloud" } },
      configurable: true,
      writable: true,
    });
  });

  it("returns an injected provider without opening MetaMask Connect", async () => {
    const injected = { request: vi.fn() };
    getPreferredEvmProvider.mockReturnValue(injected);
    const { resolveEvmProvider } = await import("../metamaskConnect");
    await expect(resolveEvmProvider(["0x1237"])).resolves.toBe(injected);
    expect(createEVMClient).not.toHaveBeenCalled();
  });

  it("deeplinks MetaMask Connect when Chrome has no injected ethereum", async () => {
    getPreferredEvmProvider.mockReturnValue(undefined);
    const connected = { request: vi.fn() };
    getProvider.mockReturnValue(connected);
    connect.mockResolvedValue({ accounts: ["0x1"], chainId: "0x1237" });
    const { resolveEvmProvider } = await import("../metamaskConnect");
    await expect(resolveEvmProvider(["0x1237"])).resolves.toBe(connected);
    expect(createEVMClient).toHaveBeenCalled();
    expect(connect).toHaveBeenCalledWith({ chainIds: ["0x1237"] });
  });

  it("throws an error when chainIds is an empty array", async () => {
    getPreferredEvmProvider.mockReturnValue(undefined);
    const { resolveEvmProvider } = await import("../metamaskConnect");
    await expect(resolveEvmProvider([])).rejects.toThrow("chainIds array is empty");
  });

  it("throws an error when chainIds contains empty strings or '0x'", async () => {
    getPreferredEvmProvider.mockReturnValue(undefined);
    const { resolveEvmProvider } = await import("../metamaskConnect");
    await expect(resolveEvmProvider([''])).rejects.toThrow("chainIds array is empty");
    await expect(resolveEvmProvider(['0x'])).rejects.toThrow("chainIds array is empty");
    await expect(resolveEvmProvider(['   '])).rejects.toThrow("chainIds array is empty");
    await expect(resolveEvmProvider(['0X'])).rejects.toThrow("chainIds array is empty");
  });
});
