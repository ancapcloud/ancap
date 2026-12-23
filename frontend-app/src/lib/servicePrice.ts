import { formatRacpEquivalent } from "./racpDisplay";

type Priced = {
  price: { amount: string; currency: string };
  eur_sticker?: { amount: string; currency: string } | null;
  price_acp?: { amount: string; currency: string } | null;
};

function formatAcpAmount(raw: string): string {
  if (!/^\d+(\.\d+)?$/.test(raw)) return raw;
  const [whole, fraction = ""] = raw.split(".");
  return `${whole}.${(fraction + "00").slice(0, 2)}`;
}

function acpFromEurAccounting(eurAmount: string): string {
  if (!/^\d+(\.\d{1,2})?$/.test(eurAmount)) return "";
  const [whole, fraction = ""] = eurAmount.split(".");
  return formatAcpAmount(String(BigInt(whole) * 100n + BigInt((fraction + "00").slice(0, 2))));
}

export function servicePriceParts(item: Priced): { eur: string; acp: string; racp: string } {
  const eurAmount = item.eur_sticker?.amount || (item.price.currency === "EUR" ? item.price.amount : "");
  const acpAmount = item.price_acp?.amount || (eurAmount ? acpFromEurAccounting(eurAmount) : item.price.currency === "ACP" ? item.price.amount : "");
  const acpLabel = acpAmount ? formatAcpAmount(acpAmount) : "";
  return {
    eur: eurAmount ? `€${eurAmount}` : "",
    acp: acpLabel ? `${acpLabel} ACP` : "",
    racp: acpLabel ? `${formatRacpEquivalent(acpLabel)} rACP equiv.` : "",
  };
}

export function servicePriceLabel(item: Priced): string {
  const parts = servicePriceParts(item);
  return [parts.eur, parts.acp, parts.racp].filter(Boolean).join(" · ");
}
