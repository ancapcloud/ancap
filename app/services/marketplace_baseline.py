"""Read-only ACP demand baseline. Never load prompts, artifacts or credentials."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext

# Read the entire preceding history so a purchase before the window can qualify
# a repeat. Scheduled Studio jobs also use kind=manual; use the snapshot flag.
CAPTURES = """
SELECT r.owner_user_id AS buyer, r.workflow_slug AS slug, r.id AS run_id,
       r.status AS result_status, e.ts AS paid_at, e.amount_value AS amount,
       p.provider_payload_json ->> 'platform_fee_amount' AS fee,
       r.receipt_json -> 'proof' ->> 'bundle_checkout_id' AS bundle,
       r.receipt_json -> 'proof' -> 'llm_usage' ->> 'status' AS model_status,
       r.receipt_json -> 'proof' -> 'llm_usage' ->> 'fallback_used' AS degraded,
       r.receipt_json -> 'workflow_operation' ->> 'id' AS operation_id,
       o.kind AS kind, o.state AS operation_state,
       o.snapshot_json ->> 'scheduled' AS scheduled
FROM payment_intents p
JOIN workflow_runs r ON r.id=p.workflow_run_id AND r.owner_user_id=p.owner_user_id
JOIN ledger_events e ON e.id=p.capture_ledger_event_id
LEFT JOIN workflow_operation_runs o
  ON CAST(o.id AS TEXT) = (r.receipt_json -> 'workflow_operation' ->> 'id')
 AND o.owner_user_id=r.owner_user_id
WHERE p.intent_type='workflow_run' AND p.status='captured'
 AND p.refund_ledger_event_id IS NULL AND p.amount_currency='ACP'
 AND e.amount_currency='ACP' AND e.amount_value=p.amount_value AND p.amount_value>0
 AND e.ts < :until
ORDER BY e.ts, r.id
"""


def _channel(row):
    if row["operation_id"]:
        if row["kind"] in ("test", "trial"):
            return "test"
        if row["operation_state"] not in ("approved", "completed"):
            return "unverified"
        if str(row["scheduled"]).lower() in ("true", "1"):
            return "scheduled"
        return "studio"
    if row["model_status"] != "succeeded" or str(row["degraded"]).lower() not in (
        "false",
        "0",
    ):
        return "unverified"
    return "bundle" if row["bundle"] else "direct"


def summarize(rows, until: datetime, costs_acp: Decimal | None = None):
    """Use ordered captures, current refund state, and a closed 30-day cohort."""
    if until.tzinfo is None:
        raise ValueError("UTC offset required")
    if costs_acp is not None and (not costs_acp.is_finite() or costs_acp < 0):
        raise ValueError("Invalid costs")
    with localcontext() as ctx:
        ctx.prec = 60
        return _aggregate(rows, until.astimezone(timezone.utc), costs_acp)


def _aggregate(rows, end, costs):
    window = timedelta(days=30)
    start = end - window
    first, retained, repeats, seen = {}, set(), set(), set()
    scheduled, bundles, studio = set(), set(), set()
    gross = fees = unverified = Decimal(0)
    manual = repeat_count = missing_fees = duplicates = 0
    for row in rows:
        at = row["paid_at"]
        if isinstance(at, str):
            at = datetime.fromisoformat(at)
        if at >= end:
            continue
        if row["run_id"] in seen:
            duplicates += int(at >= start)
            continue
        seen.add(row["run_id"])
        channel = _channel(row)
        if channel == "test":
            continue
        if row["result_status"] != "completed" or channel == "unverified":
            if at >= start:
                unverified += Decimal(str(row["amount"]))
            continue
        buyer = row["buyer"]
        key = (buyer, row["slug"])
        if channel == "direct":
            initial = first.setdefault(buyer, at)
            if start - window <= initial < start and initial < at < initial + window:
                retained.add(buyer)
            if at >= start:
                manual += 1
                repeat_count += int(key in repeats)
            repeats.add(key)
        if at < start:
            continue
        gross += Decimal(str(row["amount"]))
        if row["fee"] is None:
            missing_fees += 1
        else:
            fees += Decimal(str(row["fee"]))
        if channel == "scheduled":
            scheduled.add(row["operation_id"])
        elif channel == "studio":
            studio.add(row["operation_id"])
        elif channel == "bundle":
            bundles.add((buyer, row["bundle"]))
    return {
        "from_utc": start.isoformat(),
        "until_exclusive": end.isoformat(),
        "direct_orders": manual,
        "direct_repeats": repeat_count,
        "previous_cohort_buyers": sum(
            start - window <= t < start for t in first.values()
        ),
        "previous_cohort_returned_30d": len(retained),
        "scheduled_operations": len(scheduled),
        "other_studio_operations": len(studio),
        "bundle_checkouts": len(bundles),
        "duplicate_captures": duplicates,
        "unverified_acp": str(unverified),
        "verified_gmv_acp": str(gross),
        "missing_fees": missing_fees,
        "known_fees_acp": str(fees),
        "net_acp": None
        if costs is None or missing_fees or duplicates
        else str(fees - costs),
    }
