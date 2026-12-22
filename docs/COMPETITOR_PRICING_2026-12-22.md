# Competitor-based retail pricing — 2026-12-22

Status: implemented for the live EUR catalogue, field-service desk, and pricing-page tiers.

## Rule

Every public service face is set to:

`new = min(current × 0.70, competitor × 0.70)`

so the ANCAP price falls, and it is at least 30% below the matched published competitor. USD figures use 1 EUR = 1.0696 USD on 2026-12-22. ACP checkout remains 1 EUR = 100 ACP.

## What is compared

ANCAP workflow SKUs sell generated briefs, kits, and intake packs. They are not CEX listing fees, full smart-contract audits, lab DNA kits, or attorney retainers. Field SKUs are compared with published German installer list prices. The €3 platform fee stays on desk quotes.

| ANCAP offer | Competitor anchor | Competitor price |
| --- | --- | --- |
| Simple listing / Telegram / market briefs | ChatGPT Go | $8/mo |
| Campaign builder / KOL kit | Jasper Pro / Copy.ai Chat | $69 / $29 per month |
| Token Risk Report | TokenFetch Tier A | $4.99 |
| Token Risk Report Pro / Markets Radar Pro | TokenFetch Enhanced | $24.99 |
| Launch audit pack | TokenVerdict investor report | $99 |
| Exchange listing submission pack | TokenJury DD report + page | $199 |
| Agent/API readiness | ChatGPT Plus / Claude Pro | $20/mo |
| AI / ISO governance pack | DISC AI Governance starter | $997 |
| AETERNA briefs | Sequencing.com paid report | $59 |
| Counsel AI briefs | ClauseGo-style AI contract review | $4.99 |
| Entity setup brief | Holvi / Qonto formation service | €99 |
| Starlink standard / roof / business | Systemtechnik Frank wall €299, roof €599; Kirmse standard €799 | EUR list |
| Starlink network hour | Systemtechnik Frank network hour | €85 |
| PC setup / WLAN / CCTV / NVR | IT Spezialist LANG, Inkovideo | €149 / €69 / €289 / €90 |
| Device repair / IT maintenance / camera maintenance | LANG Aufrüstkit €79, IT-Zink PC-Check vor Ort €64, Technik daheim visit €79 | EUR list |
| Balcony PV mount | TechRenew Berlin balcony mount | €179 |
| Solar panel service | Sol-Clean PV Check | €149 |
| Pricing Pro / Creator | ChatGPT Plus / Claude Pro | $20/mo → 30% below ≈ €13 |

Field store EUR faces now match the desk total (labor + €3). Space store SKUs remain brief prices; the desk partner faces were cut 30%.

Credit-package ACP balances are unchanged. Seller-set AI marketplace prices are unchanged.

## Sources checked 2026-12-22

- https://tokenfetch.io/pricing
- https://tokenjury.com/en/pricing
- https://www.tokenverdict.com/funnels/investor/
- https://netz-westpfalz.de/preise
- https://kirmse-it.de/starlink/
- https://it-spezialist-lang.de/privatkunden/
- https://techrenew.de/balkonkraftwerk-installation-in-berlin/
- https://inkovideo.de/dienstleistungen-installation-konfiguration-einrichtung
- https://www.it-zink.de/computerhilfe/
- https://www.sol-clean.de/leistungen/pv-check
- https://governancy.com/en/services-and-pricing
- ChatGPT / Claude / Jasper / Copy.ai public monthly prices as of December 2026

## Live files

- `app/services/catalog_eur_prices.json`
- `frontend-app/src/lib/catalogEurPrices.json`
- `app/services/field_services_desk.py`
- `frontend-app/src/locales/translations.ts`
