/** Display ACP amounts with two decimal places. */
export function formatAcp(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  return Number.isFinite(amount) ? amount.toFixed(2) : "—";
}
