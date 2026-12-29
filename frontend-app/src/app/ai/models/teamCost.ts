import { optimizerCents } from "./optimizerEvidence";
import { maxComparedOffers, type OfferSnapshot } from "./offerSnapshots";

export const maxScenarioRuns = 100;

export function displayHundredths(value: number): string {
  return `${Math.floor(value / 100)}.${String(value % 100).padStart(2, "0")}`;
}

/** Historical per-request estimates only; no quote, conversion or capacity check. */
export function teamCost(selected: readonly OfferSnapshot[], runsText: string, budgetText: string) {
  if (selected.length < 2 || selected.length > maxComparedOffers ||
      new Set(selected.map(o => o.id)).size !== selected.length ||
      !/^[1-9][0-9]{0,2}$/.test(runsText)) return null;
  const runs = Number(runsText);
  if (runs > maxScenarioRuns) return null;
  const budget = budgetText === "" ? null : optimizerCents(budgetText);
  if (budgetText !== "" && budget === null) return null;

  let eurPerRun = 0, acpPerRun = 0;
  for (const offer of selected) {
    const eur = optimizerCents(offer.priceEur), acp = optimizerCents(offer.chargeAcp);
    if (eur === null || acp === null || eur <= 0 || acp <= 0) return null;
    eurPerRun += eur;
    acpPerRun += acp;
    if (!Number.isSafeInteger(eurPerRun) || !Number.isSafeInteger(acpPerRun)) return null;
  }
  const eurTotal = eurPerRun * runs, acpTotal = acpPerRun * runs;
  if (!Number.isSafeInteger(eurTotal) || !Number.isSafeInteger(acpTotal)) return null;
  return {
    calls: selected.length * runs, eurPerRun, acpPerRun, eurTotal, acpTotal,
    budgetDifference: budget === null ? null : budget - acpTotal,
  };
}
