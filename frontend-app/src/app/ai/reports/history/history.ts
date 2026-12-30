export const reportHistoryLimit = 50;
export const reportNames = {
  "agency-cart-review": "AI Quality Manager",
  "agency-lead-review": "AI Sales",
} as const;

export const reportStatuses = {
  quoted: ["Quote", "Цена согласуется"],
  paid: ["Paid", "Оплачен"],
  queued: ["Queued", "В очереди"],
  running: ["Running", "Выполняется"],
  completed: ["Completed", "Завершён"],
  failed: ["Failed", "Не выполнен"],
  cancelled: ["Cancelled", "Отменён"],
} as const;

export type HistoryItem = {
  id: string;
  workflow_slug: keyof typeof reportNames;
  status: keyof typeof reportStatuses;
  created_at: string;
};

export type HistorySnapshot = {items: HistoryItem[]; has_more: boolean};

export function parseReportHistory(value: unknown, ownerId: string): HistorySnapshot {
  if (!ownerId || !value || typeof value !== "object") throw Error("History unavailable");
  const data = value as Record<string, unknown>;
  if (data.owner_user_id !== ownerId || typeof data.has_more !== "boolean" ||
      !Array.isArray(data.items) || data.items.length > reportHistoryLimit ||
      (data.has_more && data.items.length !== reportHistoryLimit)) throw Error("History unavailable");
  const seen = new Set<string>();
  const items = data.items.map((row: HistoryItem) => {
    if (!row || typeof row.id !== "string" ||
        !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(row.id) ||
        seen.has(row.id.toLowerCase()) ||
        typeof row.workflow_slug !== "string" || !Object.hasOwn(reportNames, row.workflow_slug) ||
        typeof row.status !== "string" || !Object.hasOwn(reportStatuses, row.status) ||
        typeof row.created_at !== "string" || !Number.isFinite(Date.parse(row.created_at))) throw Error("History unavailable");
    seen.add(row.id.toLowerCase());
    return {id: row.id, workflow_slug: row.workflow_slug, status: row.status, created_at: row.created_at};
  });
  return {items, has_more: data.has_more};
}
