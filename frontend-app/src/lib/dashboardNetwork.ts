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

export type LiveSample = {
  at: number;
  online: number | null;
  idle: number | null;
  cpu_threads: number | null;
  gpus: number | null;
  free_ram_mb: number | null;
};

function finiteCount(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}

export function dashboardNetworkView(data: NetworkPublic | null) {
  const measured = Boolean(data?.measured);
  const online = measured ? finiteCount(data?.online) : null;
  const idle = measured ? finiteCount(data?.idle) : null;
  const cpuReported = measured && data?.cpu_reported !== false;
  const ramReported = measured && data?.ram_reported !== false;
  const gpuReported =
    measured &&
    (data?.gpu_reported === true || (data?.gpu_reported !== false && idle === 0));
  return {
    measured,
    online,
    idle,
    cpu_threads: cpuReported ? finiteCount(data?.cpu_threads) : null,
    free_ram_mb: ramReported ? finiteCount(data?.free_ram_mb) : null,
    gpus: gpuReported ? finiteCount(data?.gpus) : null,
    models:
      measured && Array.isArray(data?.models)
        ? data.models.filter((item) => typeof item === "string" && item)
        : [],
    reserve: measured ? data?.reserve ?? "unknown" : "unknown",
    public_chat_free: data?.public_chat_free !== false,
    computer_help_free: data?.computer_help_free !== false,
    eur_acp_rate: data?.eur_acp_rate === 100 ? 100 : null,
  };
}

export function sampleFromView(view: ReturnType<typeof dashboardNetworkView>, at = Date.now()): LiveSample {
  return {
    at,
    online: view.online,
    idle: view.idle,
    cpu_threads: view.cpu_threads,
    gpus: view.gpus,
    free_ram_mb: view.free_ram_mb,
  };
}

export function formatRam(mb: number) {
  if (mb >= 1024) return `${(mb / 1024).toFixed(mb % 1024 === 0 ? 0 : 1)} GiB`;
  return `${mb} MiB`;
}

export function pageCount(payload: { items?: unknown[]; next_cursor?: string | null } | null) {
  if (!payload || !Array.isArray(payload.items)) return null;
  return {
    count: payload.items.length,
    more: Boolean(payload.next_cursor),
  };
}
