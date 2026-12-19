import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.services.marketplace_baseline import CAPTURES, summarize


END = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE workflow_runs (id, owner_user_id, workflow_slug, status, receipt_json);
        CREATE TABLE ledger_events (id, ts, amount_value, amount_currency);
        CREATE TABLE payment_intents (workflow_run_id, owner_user_id, capture_ledger_event_id,
            intent_type, status, refund_ledger_event_id, amount_currency, amount_value, provider_payload_json);
        CREATE TABLE workflow_operation_runs (id, owner_user_id, kind, state, snapshot_json);
    """)
    yield conn
    conn.close()


def add(
    db,
    key,
    days,
    buyer="a",
    slug="brief",
    op=None,
    bundle=None,
    fallback=False,
    fee="1",
):
    receipt = {
        "proof": {
            "llm_usage": {
                "status": "fallback" if fallback else "succeeded",
                "fallback_used": fallback,
            },
            "bundle_checkout_id": bundle,
        }
    }
    if op:
        receipt = {"workflow_operation": {"id": op}}
    db.execute(
        "INSERT INTO workflow_runs VALUES (?,?,?,'completed',?)",
        (key, buyer, slug, json.dumps(receipt)),
    )
    db.execute(
        "INSERT INTO ledger_events VALUES (?,?,10,'ACP')",
        (key, (END - timedelta(days=days)).isoformat()),
    )
    db.execute(
        "INSERT INTO payment_intents VALUES (?,?,?,'workflow_run','captured',NULL,'ACP',10,?)",
        (key, buyer, key, json.dumps({"platform_fee_amount": fee})),
    )


def read(db, costs=None):
    return summarize(db.execute(CAPTURES, {"until": END.isoformat()}), END, costs)


def test_cohort_history_and_exclusions(db):
    add(db, 1, 45)
    add(db, 2, 30)
    add(db, 3, 10, slug="other")
    add(db, 4, 5, buyer="b")
    add(db, 5, 0)
    add(db, 6, 1, fallback=True)
    add(db, 7, 1)
    add(db, 8, 1)
    add(db, 9, 1)
    db.execute(
        "UPDATE payment_intents SET refund_ledger_event_id='refund' WHERE workflow_run_id=7"
    )
    db.execute("UPDATE payment_intents SET status='cancelled' WHERE workflow_run_id=8")
    db.execute(
        "UPDATE payment_intents SET owner_user_id='other' WHERE workflow_run_id=9"
    )
    report = read(db, Decimal("1.25"))
    assert report["direct_orders"] == 3
    assert report["direct_repeats"] == 1
    assert (
        report["previous_cohort_buyers"] == report["previous_cohort_returned_30d"] == 1
    )
    assert report["verified_gmv_acp"] == "30"
    assert report["unverified_acp"] == "10"
    assert report["net_acp"] == "1.75"
    assert read(db)["net_acp"] is None


def test_scheduled_manual_kind_and_bundle(db):
    for key, kind in [("job", "manual"), ("trial", "test")]:
        db.execute(
            "INSERT INTO workflow_operation_runs VALUES (?,'a',?,'completed',?)",
            (key, kind, json.dumps({"scheduled": True})),
        )
    add(db, 1, 3, op="job")
    add(db, 2, 3, op="job")
    add(db, 3, 3, op="trial")
    add(db, 4, 2, bundle="package")
    add(db, 5, 2, bundle="package", fee=None)
    report = read(db, Decimal(0))
    assert report["bundle_checkouts"] == report["scheduled_operations"] == 1
    assert report["direct_orders"] == 0
    assert report["verified_gmv_acp"] == "40"
    assert report["missing_fees"] == 1
    assert report["net_acp"] is None


def test_duplicate_capture_is_flagged(db):
    add(db, 1, 1)
    db.execute("INSERT INTO payment_intents SELECT * FROM payment_intents")
    report = read(db, Decimal(0))
    assert report["duplicate_captures"] == 1
    assert report["direct_orders"] == 1
    assert report["net_acp"] is None
