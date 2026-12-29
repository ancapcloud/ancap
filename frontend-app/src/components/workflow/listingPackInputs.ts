// Listing fields are statements supplied by the buyer, not project facts inferred by ANCAP.
export const LISTING_PACK_FIELDS = [
  "project_name", "token_symbol", "token_type", "chain", "contract_address",
  "audience", "market", "liquidity_model", "project_overview", "problem",
  "solution", "token_utility",
] as const;

export type ListingPackForm = Record<(typeof LISTING_PACK_FIELDS)[number], string>;

export function emptyListingPackForm(): ListingPackForm {
  return Object.fromEntries(LISTING_PACK_FIELDS.map(key => [key, ""])) as ListingPackForm;
}

export function readListingPackForm(inputs: unknown): ListingPackForm | null {
  if (!inputs || typeof inputs !== "object" || Array.isArray(inputs)) return null;
  const form = emptyListingPackForm();
  for (const [key, value] of Object.entries(inputs)) {
    // Keep unfamiliar/structured/prefilled input in JSON mode rather than silently deleting it.
    if (!LISTING_PACK_FIELDS.includes(key as keyof ListingPackForm) || typeof value !== "string") return null;
    form[key as keyof ListingPackForm] = value;
  }
  return form;
}

export function listingPackInputs(form: ListingPackForm): Partial<ListingPackForm> {
  return Object.fromEntries(LISTING_PACK_FIELDS.map(key => [key, form[key].trim()]).filter(([, value]) => value !== ""));
}
