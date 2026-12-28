/** Public, historical catalogue observations only; never reusable checkout terms. */
export type ComparableOffer = {
  id: string;
  model: string;
  price_eur: string;
  checked_at: string;
  latency_ms: number;
  runtime?: "hosted" | "local";
  per_request: { charge_acp: string };
};

export type OfferSnapshot = {
  id: string;
  model: string;
  priceEur: string;
  chargeAcp: string;
  runtime: "hosted" | "local";
  lastCheck: string;
  latencyMs: number;
  selectedAt: string;
};

export const maxComparedOffers = 5;

export function toggleOfferSnapshot(
  selected: readonly OfferSnapshot[], offer: ComparableOffer, selectedAt: string,
): OfferSnapshot[] {
  if (selected.some(item => item.id === offer.id)) {
    return selected.filter(item => item.id !== offer.id);
  }
  if (selected.length >= maxComparedOffers) return [...selected];
  // Copy only the displayed public facts, not the live offer or its order state.
  return [...selected, {
    id: offer.id,
    model: offer.model,
    priceEur: offer.price_eur,
    chargeAcp: offer.per_request.charge_acp,
    runtime: offer.runtime === "local" ? "local" : "hosted",
    lastCheck: offer.checked_at,
    latencyMs: offer.latency_ms,
    selectedAt,
  }];
}
