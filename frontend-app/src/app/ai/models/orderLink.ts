const uuidPattern = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;

export function orderId(value: unknown): string | null {
  return typeof value === "string" && uuidPattern.test(value) ? value.toLowerCase() : null;
}

// Do not trust an arbitrary URL supplied in a notification payload.
export function orderLink(value: unknown): string {
  const id = orderId(value);
  return id ? "/ai/orders/" + id : "/ai/models#orders";
}
