export type NetworkPublic = {
  measured: boolean;
  online: number;
  idle: number;
  cpu_threads: number;
  gpus: number;
  free_ram_mb: number;
  cpu_reported?: boolean;
  gpu_reported?: boolean;
  ram_reported?: boolean;
  models: string[];
  reserve: "sufficient" | "thin" | "unknown";
  eur_acp_rate: number;
  public_chat_free: boolean;
  computer_help_free: boolean;
};

export function measuredCount(value: number | undefined, measured: boolean): number | null {
  if (!measured || typeof value !== "number" || !Number.isFinite(value) || value < 0) {
    return null;
  }
  return value;
}

export function publicPowerView(data: NetworkPublic | null) {
  const measured = Boolean(data?.measured);
  return {
    measured,
    online: measuredCount(data?.online, measured),
    idle: measuredCount(data?.idle, measured),
    cpu_threads: measuredCount(data?.cpu_threads, measured),
    gpus: measuredCount(data?.gpus, measured),
    free_ram_mb: measuredCount(data?.free_ram_mb, measured),
    models: measured && Array.isArray(data?.models) ? data.models.filter((item) => typeof item === "string" && item) : [],
    reserve: measured ? data?.reserve ?? "unknown" : "unknown",
  };
}
