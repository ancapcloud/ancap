"""Aggregate settled AI Marketplace orders without loading prompts or returning buyer IDs."""

import argparse
import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

# Each ledger stage is aggregated per quote before joining orders. The escrow
# allocator emits several payout rows for a workflow, but only one purchase.
SETTLEMENTS = """
WITH stages AS (
    SELECT metadata ->> 'ai_order_id' AS quote_id,
           SUM(CASE WHEN metadata ->> 'stage' = 'reserve' THEN amount_value ELSE 0 END) AS reserved,
           SUM(CASE WHEN metadata ->> 'stage' = 'payout' THEN amount_value ELSE 0 END) AS payout,
           SUM(CASE WHEN metadata ->> 'stage' = 'fee' THEN amount_value ELSE 0 END) AS fee,
           SUM(CASE WHEN metadata ->> 'stage' = 'refund' THEN amount_value ELSE 0 END) AS refunded,
           SUM(CASE WHEN metadata ->> 'stage' = 'reserve' THEN 1 ELSE 0 END) AS reserve_events,
           MAX(CASE WHEN metadata ->> 'stage' IN ('payout','fee','refund') THEN ts END) AS settled_at
    FROM ledger_events
    WHERE amount_currency = 'ACP' AND metadata ->> 'ai_order_id' IS NOT NULL
    GROUP BY metadata ->> 'ai_order_id'
)
SELECT CAST(o.quote_id AS TEXT) AS order_id, CAST(q.buyer_id AS TEXT) AS buyer,
       o.status, o.charge_acp, o.routing -> 'bundle' ->> 'recipe' AS recipe,
       o.routing ->> 'subscription' AS subscription,
       EXISTS (
          SELECT 1 FROM workflow_recipes r
          WHERE r.steps -> 'qwen_pair' ->> 'operator_order' = CAST(o.quote_id AS TEXT)
       ) AS operator_test, s.reserved, s.payout, s.fee, s.refunded,
       s.reserve_events, s.settled_at
FROM ai_model_orders o JOIN ai_model_quotes q ON q.id = o.quote_id
LEFT JOIN stages s ON s.quote_id = CAST(o.quote_id AS TEXT)
WHERE o.status IN ('paid', 'refunded') AND o.created_at < :until
ORDER BY s.settled_at, o.quote_id
"""


def aggregate(rows, *, until, excluded_buyers=(), excluded_orders=(), costs_acp=None):
    """Report unflagged demand, not certified external customers or EUR revenue."""
    if until.tzinfo is None:
        raise ValueError("UTC offset required")
    if costs_acp is not None and (not costs_acp.is_finite() or costs_acp < 0):
        raise ValueError("Invalid costs")
    end = until.astimezone(timezone.utc)
    start = end - timedelta(days=30)
    buyers, seen_buyers, seen_pairs, repeat_buyers = set(), set(), set(), set()
    paid = repeat = recipe_repeats = subscriptions = refunds = tests = unmatched = missing_timing = 0
    gross = payouts = fees = refunded = Decimal(0)
    excluded_buyers, excluded_orders = set(map(str, excluded_buyers)), set(map(str, excluded_orders))
    for row in rows:
        at = row["settled_at"]
        if at is None:
            missing_timing += 1
            continue
        if isinstance(at, str):
            at = datetime.fromisoformat(at)
        if at >= end:
            continue
        in_window = at >= start
        # The operator marker and explicitly supplied internal IDs are exclusions,
        # not proof that all remaining accounts are independent customers.
        if row["operator_test"] or row["buyer"] in excluded_buyers or row["order_id"] in excluded_orders:
            tests += int(in_window)
            continue
        charge = Decimal(str(row["charge_acp"]))
        reserved, provider, fee, refund = (
            Decimal(str(row[key] or 0)) for key in ("reserved", "payout", "fee", "refunded")
        )
        valid = (
            charge > 0 and reserved == charge and row["reserve_events"] == 1
            and min(provider, fee, refund) >= 0
            and (
                (row["status"] == "paid" and provider > 0 and provider + fee == charge and refund == 0)
                or (row["status"] == "refunded" and refund == charge and provider == fee == 0)
            )
        )
        if not valid:
            unmatched += int(in_window)
            continue
        if row["status"] == "refunded":
            if in_window:
                refunds += 1
                refunded += refund
            continue
        buyer, recipe = row["buyer"], row["recipe"]
        pair = (buyer, recipe)
        if in_window:
            paid += 1
            buyers.add(buyer)
            if buyer in seen_buyers:
                repeat += 1
                repeat_buyers.add(buyer)
            recipe_repeats += int(bool(recipe) and pair in seen_pairs)
            subscriptions += int(bool(row["subscription"]))
            gross += charge
            payouts += provider
            fees += fee
        seen_buyers.add(buyer)
        if recipe:
            seen_pairs.add(pair)
    return {
        "from_utc": start.isoformat(),
        "until_exclusive": end.isoformat(),
        "scope": "AI Marketplace ACP ledger; unflagged orders are not independently verified customers",
        "unflagged_reconciled_paid_orders": paid,
        "unflagged_distinct_buyers": len(buyers),
        "repeat_orders": repeat,
        "repeat_buyers": len(repeat_buyers),
        "same_recipe_repeat_orders": recipe_repeats,
        "subscription_orders": subscriptions,
        "excluded_internal_orders": tests,
        "unreconciled_orders": unmatched,
        "missing_settlement_timestamp": missing_timing,
        "refunded_orders": refunds,
        "refunded_acp": str(refunded),
        "verified_gross_acp": str(gross),
        "recorded_provider_payout_acp": str(payouts),
        "recorded_platform_fee_acp": str(fees),
        "net_after_supplied_costs_acp": (
            None if costs_acp is None or unmatched or missing_timing else str(fees - costs_acp)
        ),
    }


async def report(args):
    from app.db.session import engine
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            await conn.execute(text("SET LOCAL statement_timeout = '60s'"))
            result = await conn.execute(text(SETTLEMENTS), {"until": args.until})
            return aggregate(
                result.mappings(), until=args.until, excluded_buyers=args.exclude_buyer,
                excluded_orders=args.exclude_order, costs_acp=args.costs_acp,
            )
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", type=datetime.fromisoformat, default=datetime.now(timezone.utc))
    parser.add_argument("--exclude-buyer", type=UUID, action="append", default=[])
    parser.add_argument("--exclude-order", type=UUID, action="append", default=[])
    parser.add_argument("--costs-acp", type=Decimal, help="Reconciled additional operating costs only")
    args = parser.parse_args()
    if args.until.tzinfo is None:
        parser.error("--until requires a timezone")
    print(json.dumps(asyncio.run(report(args)), indent=2))


if __name__ == "__main__":
    main()
