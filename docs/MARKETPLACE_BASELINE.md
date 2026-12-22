# ANCAP marketplace baseline

## Read-only measurements

Run `python -m scripts.marketplace_baseline --until 2026-12-01T00:00:00Z` from the repository root with DATABASE_URL pointing to an authorized PostgreSQL analytics replica. The command uses a read-only transaction with a 60-second statement timeout. Use a replica with test buyers removed. Avoid exporting the underlying rows. The query reads all earlier captures into memory to recognize first purchases. Size the replica and reporting job before running against a large production dataset.

The report covers the preceding 30 days, excluding the upper bound. Refunds and operation states reflect the current snapshot. Re-running after a refund can change an earlier period. It covers ACP workflow charges only. Top-ups, external settlements and standalone compute sales are outside this baseline.

- Direct demand requires a completed run, matching buyer, currency, ledger amount and captured intent without a refund, plus a successful model response without template fallback. A second purchase of the same slug by the same buyer qualifies whether created via catalog or Repeat. Count each run once. Investigate duplicate captures before relying on totals.
- Retention covers buyers whose first verified direct purchase was in the previous 30-day window. Count another direct purchase of any slug strictly within 30 days of that first purchase. Report numerator and denominator separately.
- Studio can store a scheduled operation as manual. Read the scheduled flag from its snapshot. Count approved or completed operations once, summing their captured step values. Count bundles once per checkout. A partial bundle can contribute verified items only. These groups are separate from direct repeat demand. Expired snapshots may no longer establish attribution.
- Unverified ACP includes captured fallback, incomplete and unattributed results. The store can capture after template generation. Studio refunds failed model steps. Review both paths before enabling new settlement rules.
- Known fees use recorded intent metadata. Today gross funds move to the platform account. Metadata alone does not establish a provider payout. For a cost-adjusted estimate pass --costs-acp only with reconciled total expenses for the verified subset, excluding supplier amounts already deducted from gross. Missing fees, duplicate captures or absent costs leave net_acp null. This is not a full financial statement.

## Pilot acceptance samples

| Audience | Synthetic input | Required output | Repeat check |
| --- | --- | --- | --- |
| Shop | Two dated lists, product A at EUR 10 then 12 | A, both timestamps, both prices, +20%, two source references | Replace 12 with 9 and expect -10% |
| Creator | Two supplied announcements with dates | Two drafts with attribution and dates, no publication | Replace one item and check stale copy is absent |
| Developer | Release notes v1 and v2, one API removed | Version pair, removed API, source reference | Add v3 restoring the API and update status |
| Web3 team | Project release and two copies of one update | One dated update per distinct event with public references | Add another event and expect exactly one new entry |

## P1 model-required orders

Set `require_model_result: true` in POST /v1/workflow-store/runs to require successful model execution. The default remains false for existing clients and template-based offers. The receipt proof preserves this preference on repeat orders.

Use ACP and POST /v1/workflow-store/runs/{id}/payment-intents with payment_method set to credits. Manual payment confirmation and manually marking the order completed are unavailable for this mode. Execute with POST /v1/workflow-store/runs/{id}/execute. Check the returned item status even on HTTP 200.

- A successful model invocation follows the existing capture path. This checks model execution only. Content quality and dispute handling still need a separate acceptance step.
- On a reported model failure or template fallback, the order ends as failed, execution_mode is model_unavailable and the credit reservation is refunded. A transport or database exception that interrupts the transaction requires separate recovery.
- Replaying a creation or payment key returns the current owned record. A refunded reservation stays refunded. Use a new order to retry after terminal failure.

The synchronous execution path locks the order during the provider call. Measure contention before widening rollout. The planned queue should move provider calls outside database transactions.

## P1 AI provider catalog

Apply Alembic revision 107_ai_provider_listings before enabling this API. This pilot supports existing Anthropic connections only. No inference orders, GPU access or provider transfers are enabled by publication.

1. Create a private Anthropic connection through POST /v1/workflow-ops/connections. Reuse its ID. Keep the key and private label out of the model name because the model name becomes public.
2. POST /v1/ai-providers with connection_id and price_eur per request. Prices must be positive with at most two decimal places. One pending offer is allowed per owned model connection. GET /v1/ai-providers lists only the caller's offers.
3. POST /v1/ai-providers/{id}/checks with confirm_provider_call set to true. Each check sends a fresh synthetic challenge to the provider using that connection and may incur a provider charge. ANCAP sends no buyer content. A matching complete answer checks connectivity and response format only. It does not certify quality, licensing, or privacy. The check limit is ten requests per minute per account.
4. Set publish_on_success to true on a check to list the offer for up to 24 hours. Omitting it makes a successful check private, including on recheck. Failure removes the offer from public results. GET /v1/ai-models lists published offers in ascending EUR price order, with offset and limit (1–100, default 25). The per_request estimates use standard AI pricing without discounts. For €0.13 the estimate is 13 ACP (130 rACP equivalent), including a 1.30 ACP fee and 11.70 ACP provider share.
5. DELETE /v1/ai-providers/{id} removes the listing while preserving the private connection. Re-register to change price. Deleting the connection also removes its offer. Rolling back migration 107 drops the listings table. Preserve any needed listing data before a rollback.

## P1 Studio step selection

Open the builder in /ai/studio. The model selector for each step lists your verified and published Anthropic offers and up to 100 public offers. Leaving it blank inherits the workflow-level connection or ANCAP. Saving stores the optional model_offer_id on the step in that version. Previously published versions remain unchanged.

An owned offer overrides the workflow-level connection for that step only. The existing workflow fee still applies and the provider may bill the owner's key. The public listing price is a comparison estimate and is not added to the checkout. The worker records the selected offer ID in the step receipt without the key.

Third-party public listings are draft comparisons only. Publication and test execution are blocked until the author replaces those selections. Private listings from another account cannot be selected. Export and import remove model bindings. Explicitly reconnect after import.

Verification is checked at save, publication, enqueue and before the worker starts the selected step. An unavailable offer stops execution without substituting a provider or charging the blocked step. Earlier completed steps keep their charges. Scheduled submissions rejected at enqueue disable the schedule. Recheck the offer and re-enable the schedule if needed.

## Pricing comparison

Studio can request a draft estimate via authenticated POST /v1/ai-models/estimate with offer_ids (one per external step, up to five) and rows (1–20). Duplicate IDs represent distinct calls. The service reads published prices and groups fees by provider. Owned, stale or unpublished IDs invalidate the estimate. The estimate excludes normal workflow charges and does not reserve credits or send content to models. See the [marketplace roadmap](MARKETPLACE_ROADMAP_RU.md).

The isolated calculator in app/services/marketplace_quote.py accepts amounts in a single integer accounting unit and discounts in basis points. Callers must group by recipient and service before quoting. Never include a GPU twice if its cost is bundled into an AI line. At EUR 10, the example splits 1,000 ACP into 200/500/300. A 200 basis-point AI discount yields 995 charged, 85 retained and 170/455/285 allocated. No production fee or transfer is changed.

## Remaining release gates

Measure a sanitized live baseline, verify the sample outputs against real providers, exercise two independent nodes and validate provider permissions. Compare new quotes against historical receipts before enabling payouts. Keep legacy obligations unchanged. Validate acceptance, retries, disputes and refunds in both store and Studio before introducing paid third-party routing.

## AI Marketplace settlement baseline (separate from workflow store captures)

On an authorized read-only PostgreSQL analytics replica, run
`python -m scripts.ai_market_baseline --until 2026-12-22T00:00:00Z`.
The report counts **settlements**, not request creation times, using a trailing
30-day UTC window. It reconciles the ACP reserve with provider payouts and fees
(or the complete refund), once per order even when several providers are paid.
Incomplete or inconsistent amounts are excluded from the reconciled total.

A stored operator order marker is excluded automatically. Use repeatable
`--exclude-buyer UUID` and `--exclude-order UUID` options for other known test
identities; never publish those identifiers. Remaining buyers are *unflagged*,
not necessarily independent paying customers. The output shows direct buyer
repeats and same-recipe repeats separately and reports schedule orders as their
own subset. Missing settlement timestamps are a snapshot-wide data quality
warning for terminal orders created before the cutoff, not a 30-day count.
No prompts, keys, or result payloads are exported.

Gross ACP is not fiat revenue. The platform fee is distinct from provider
payouts. Costs remain unknown unless reconciled additional costs for the same
verified subset are supplied with `--costs-acp`. The output is not an audited
income statement. Keep it separate from the workflow-store baseline above to
avoid double-counting. Use synthetic fixtures for CI.

## Offline Single AI / AI Team / synthesis evidence comparison

Use `python -m scripts.ai_market_benchmark --case shop` to print the same
synthetic prompt for each candidate. Cases: shop, shop_repeat, creator,
developer, web3. The second shop fixture changes the price while leaving
the delivery date unknown. All cards are invented; no customer unit,
account credential, order or provider call is involved.

Capture outputs to a local JSON file with three keys. Each key maps to
a list of answers: exactly one for `single`, two to five for `team`, and
exactly one for `synthesis`. Each answer is either a JSON claims array
(nested inside the group list) or the original raw text string. Do not
repair malformed output before scoring. For example, this is a complete
results file with deliberately partial/malformed answers:

~~~json
{
  "single": [[{"field":"old_price_eur","value":"10","sources":["A"]}]],
  "team": ["not JSON", [{"field":"delivery_date","value":null,"sources":[]}]],
  "synthesis": ["[]"]
}
~~~

Run `python -m scripts.ai_market_benchmark --case shop --results results.json`.
Correct values require the exact expected source IDs; missing facts,
invalid JSON, invented fields, incorrect sources and duplicate claims fail
the rubric. Every team branch is scored independently. Synthesis is
scored against the same source cards, not the majority vote. A test
passing this controlled fact rubric does not prove general factual accuracy.

For an actual comparison, record separately: model/version, machine and
runtime, repeated source prompt, wall-clock time per mode, total tokens if
available, full quoted ACP including the synthesis step, and review time.
Use free local inference only or separately approved paid calls. Do not
substitute illustrative fixture scores for measured model results. Avoid
quoting raw API prices as if they were total marketplace workflow costs.
