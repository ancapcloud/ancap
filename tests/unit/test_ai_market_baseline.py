import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from scripts.ai_market_baseline import SETTLEMENTS, aggregate

END = datetime(2026, 12, 22, tzinfo=timezone.utc)


def test_rollup_reconciles_ledger_and_excludes_internal_orders():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE ai_model_orders(quote_id, status, charge_acp, created_at, routing);
        CREATE TABLE ai_model_quotes(id, buyer_id);
        CREATE TABLE ledger_events(metadata, amount_value, amount_currency, ts);
        CREATE TABLE workflow_recipes(steps);
    """)

    def add(key, buyer, paid_days, *, status="paid", recipe="r", sub=False,
            payout=9, fee=1, refund=0, reserve=10):
        paid_at = END - timedelta(days=paid_days)
        created = paid_at - timedelta(days=3)
        db.execute("INSERT INTO ai_model_quotes VALUES (?,?)", (key, buyer))
        db.execute("INSERT INTO ai_model_orders VALUES (?,?,?,?,?)",
                   (key, status, 10, created.isoformat(),
                    json.dumps({"bundle": {"recipe": recipe}, "subscription": "sub" if sub else None})))
        for stage, amount, at in (
            ("reserve", reserve, created),
            ("payout", payout // 2, paid_at),
            ("payout", payout - payout // 2, paid_at),
            ("fee", fee, paid_at),
            ("refund", refund, paid_at),
        ):
            if amount:
                db.execute("INSERT INTO ledger_events VALUES (?,?,?,?)",
                           (json.dumps({"ai_order_id": key, "stage": stage}), amount, "ACP", at.isoformat()))

    add("old", "a", 40)
    add("one", "a", 29, sub=True)
    add("two", "a", 8)
    add("new", "b", 1, recipe=None)
    add("operator", "c", 2)
    add("excluded", "d", 3)
    add("refunded", "e", 4, status="refunded", payout=0, fee=0, refund=10)
    add("broken", "f", 5, payout=8)
    add("future", "g", 0)
    db.execute("INSERT INTO workflow_recipes VALUES (?)",
               (json.dumps({"qwen_pair": {"operator_order": "operator"}}),))
    report = aggregate(db.execute(SETTLEMENTS, {"until": END.isoformat()}),
                       until=END, excluded_buyers=["d"], costs_acp=Decimal("0"))
    db.close()
    assert report["unflagged_reconciled_paid_orders"] == 3
    assert report["unflagged_distinct_buyers"] == 2
    assert report["repeat_orders"] == 2
    assert report["same_recipe_repeat_orders"] == 2
    assert report["repeat_buyers"] == 1
    assert report["subscription_orders"] == 1
    assert report["excluded_internal_orders"] == 2
    assert report["refunded_orders"] == 1
    assert report["refunded_acp"] == "10"
    assert report["unreconciled_orders"] == 1
    assert report["verified_gross_acp"] == "30"
    assert report["recorded_provider_payout_acp"] == "27"
    assert report["recorded_platform_fee_acp"] == "3"
    assert report["net_after_supplied_costs_acp"] is None


def test_empty_report_does_not_invent_costs_or_profit():
    result = aggregate([], until=END)
    assert result["unflagged_distinct_buyers"] == 0
    assert result["net_after_supplied_costs_acp"] is None
