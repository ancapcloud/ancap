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

### Offline reference suite (P0)

The eight versioned, synthetic prompts in
`scripts/marketplace_acceptance.py` turn those four examples into executable
acceptance checks. No database, credentials, provider call, or purchase is
required. Generate the prompt, obtain an answer separately in an authorized
test environment, and save just the model's JSON answer to a local file:

```sh
python -m scripts.marketplace_acceptance list
python -m scripts.marketplace_acceptance prompt shop-before
python -m scripts.marketplace_acceptance prompt shop-after
python -m scripts.marketplace_acceptance score shop-before first.json
python -m scripts.marketplace_acceptance pair shop first.json repeat.json
```

Available pairs: `shop`, `creator`, `developer`, `web3`. Run each initial
and revised prompt independently against the same candidate model/settings.
The answer contract is a JSON object with a `claims` array; each claim has
an exact key, a typed value and the relevant synthetic source IDs. Ordering
of claims and references does not matter. The checker rejects missing,
duplicated, extra or wrongly sourced facts, wrong arithmetic/types, invalid
JSON (including duplicate object keys) and oversized responses. It reports
counts, known claim keys, issue codes, suite version and SHA-256 hashes of
the prompt and complete in-limit answer; it does not print the answer text.
An oversized input has no answer hash, not a misleading truncated hash.
Exit status 0 requires all facts correct; a pair passes only if both fresh
answers pass. Status 1 means rejection; status 2 is invalid CLI input/file.

For a complete comparison, put the eight answer files into one directory per
candidate, using the exact case IDs from `list` plus `.json` as filenames.
Run the offline report (one to five explicitly supplied candidate directories):

```sh
python -m scripts.marketplace_acceptance report ./candidate-a ./candidate-b
```

The report numbers candidates in argument order, includes all expected prompt
hashes, counts passed, failed, missing and unreadable cases separately, and
requires both answers of a pair to pass. Incomplete pairs are labelled
incomplete; any tested failure remains visible in the case counts and
diagnostics. Paths and answer text are omitted. Missing/unreadable files are
not model failures or zero scores. All candidates must be complete and pass
for exit status 0; a complete report with a rejected answer exits 1, an
incomplete report exits 2. There is no winner or ranking, and no assertion
that source files actually came from different models. Record model/settings,
timing, and verified costs separately.

To review either report visually, open **Offline benchmark report** on
[AI Marketplace](https://ancap.cloud/ai/models). Select the JSON output file
(up to 256 KiB) locally. The browser checks the fixed v1 suite and prompt hashes,
recomputes counts and measurement coverage from the case rows, and displays
only fixed labels and numeric observations. It does not upload the file, call
models, create orders, or verify the origin of the report. Unknown measurements
are distinct from zero, and candidates' EUR and ACP totals are never combined.

#### Optional offline timing and cost observations

After collecting the eight answers separately, generate a blank observation
file bound to the exact prompt and answer hashes. This does not run models:

```sh
python -m scripts.marketplace_acceptance measurement-template ./candidate-a > ./candidate-a/observations.json
python -m scripts.marketplace_acceptance report --measurements ./candidate-a ./candidate-b
```

Generate one template per candidate and fill in the observations from your
own measurements. Set `currency` to `EUR` (cents) or `ACP` (hundredths of
ACP) for that candidate, and record nonnegative integer `duration_ms`
(0–86,400,000) and `cost_minor_units` (0–1,000,000,000,000) for each case.
Leave unknown values `null`; zero is a measured zero, not a placeholder.
Use a consistent measurement scope (for example end-to-end response time
and actual cost, including failed attempts for the returned answer). Leave
currency `null` if no cost is known. Do not copy model prompts, secrets,
account IDs or raw answers into this file. The template is printed to stdout;
choose a new output file or preserve existing observations before overwriting.

The explicitly enabled report reads only the fixed `observations.json` in
each nominated directory (16 KiB maximum). It joins measurements to
complete in-limit answer hashes and exact prompt hashes. Stale/missing
hashes, unavailable answers and invalid files contribute no measurements;
failed but hash-matched answers still contribute observed costs. It reports
coverage per candidate, known cost subtotal, total only with all eight
costs, and median duration only with all eight timings. No currency
conversion, cross-currency sum, winner, or ranking. Exit status 2 also
indicates incomplete observations when `--measurements` is requested.
Observations are explicitly operator-supplied and unverified, not provider
receipts, audited cost, proof of model provenance or an estimate of
attempts that never yielded an in-limit saved answer.

The creator case checks the factual skeleton of two drafts, not editorial
quality or actual publication. The Web3 case uses fictional events, not live
investment information. All records and source IDs are synthetic, so a pass
does not establish real-world source authenticity, model quality in general,
provider performance, revenue or customer interest. Keep live provider
measurements and costs separate; never claim an answer has been produced by
a model just because a hand-written test fixture passed.

## P1 model-required orders

Set `require_model_result: true` in POST /v1/workflow-store/runs to require successful model execution. The default remains false for existing clients and template-based offers. The receipt proof preserves this preference on repeat orders.

Use ACP and POST /v1/workflow-store/runs/{id}/payment-intents with payment_method set to credits. Manual payment confirmation and manually marking the order completed are unavailable for this mode. Execute with POST /v1/workflow-store/runs/{id}/execute. Check the returned item status even on HTTP 200.

- A successful model invocation follows the existing capture path. This checks model execution only. Content quality and dispute handling still need a separate acceptance step.
- On a reported model failure or template fallback, the order ends as failed, execution_mode is model_unavailable and the credit reservation is refunded. A transport or database exception that interrupts the transaction requires separate recovery.
- Replaying a creation or payment key returns the current owned record. A refunded reservation stays refunded. Use a new order to retry after terminal failure.

The synchronous execution path locks the order during the provider call. Measure contention before widening rollout. The planned queue should move provider calls outside database transactions.

## P1 AI provider catalog

Apply Alembic revision 107_ai_provider_listings before enabling this API. Listings accept Anthropic, OpenAI and Perplexity connections. Computer nodes are registered separately on `/ai/models`. No inference orders, GPU access or provider transfers are enabled by publication.

1. Create a private Anthropic, OpenAI or Perplexity connection through POST /v1/workflow-ops/connections. Reuse its ID. Keep the key and private label out of the model name because the model name becomes public. Studio execution stays on Anthropic connections.
2. POST /v1/ai-providers with connection_id and price_eur per request. Prices must be positive with at most two decimal places. One pending offer is allowed per owned model connection. GET /v1/ai-providers lists only the caller's offers.
3. POST /v1/ai-providers/{id}/checks with confirm_provider_call set to true. Each check sends a fresh synthetic challenge to the provider using that connection and may incur a provider charge. ANCAP sends no buyer content. A matching complete answer checks connectivity and response format only. It does not certify quality, licensing, or privacy. The check limit is ten requests per minute per account.
4. Set publish_on_success to true on a check to list the offer for up to 24 hours. Omitting it makes a successful check private, including on recheck. Failure removes the offer from public results. GET /v1/ai-models lists published offers in ascending EUR price order, with offset and limit (1–100, default 25). Optional `runtime=all|hosted|local`, `sort=price|latency|freshness` and `q` (1–80 characters, nonblank, no ASCII control characters) apply before pagination. `q` matches a literal case-insensitive substring of the public model name only; no private connection fields are searched. In the browser, name search is explicitly submitted only in Public and cleared in Private/Local; public-name searches already sent cannot be recalled. The per_request estimates use standard AI pricing without discounts. For €0.13 the estimate is 13 ACP (130 rACP equivalent), including a 1.30 ACP fee and 11.70 ACP provider share.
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

### Studio run submission recovery

When a manual or CSV batch run has an ambiguous submission response, the open
Studio page retains minimal original submission metadata per authenticated buyer
in this tab’s session storage before the POST. It blocks
another manual/batch submission until an owner-scoped, read-only GET confirms
the exact automation, key, kind, saved revision, row count and ACP cap. A missing
or failed lookup does not prove a rejection. Explicit pre-enqueue cap/version
or validation errors can be corrected; no automatic retry is sent. The lookup
returns minimal submission metadata, never input or output. Reloading this tab
restores the guard before another paid manual/CSV submission is enabled. No
CSV contents, prompts, credentials or answers are persisted by this guard.
Unavailable or malformed session storage blocks these paid submissions.
The guard is not an account-wide or cross-tab spending lock, and closing the
tab or clearing browser storage can discard it. Existing scheduled work and
cancellation behavior are unchanged.


### Workflow builder tab recovery

The free quote remains separate from the paid Workflow submission. Before
posting from the Workflow builder (including the embedded Studio builder),
the current tab stores only the exact quote ID under the authenticated
buyer's session-storage key. A reload or remount restores that unresolved
ID, and the builder must find the matching order via the buyer-scoped GET
or receive the exact accepted order response before clearing it. A missing
or mismatched response never permits automatic resubmission. Storage
failure or malformed data disables paid builder submission. No prompt,
answer, attachment, or credentials are persisted. This is not a global
account lock, a cross-tab guarantee, or protection after closing/clearing
the tab; published-recipe and subscription forms are separate.
