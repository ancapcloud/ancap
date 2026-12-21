from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from app.services import compute_orders as orders
from app.services import offer_renewal as renewal


@pytest.mark.asyncio
async def test_daily_bound_and_offline(monkeypatch):
    stamp = datetime(2026, 12, 22, tzinfo=UTC)
    row = NS(
        id="a",
        calls_left=0,
        model="qwen2.5:3b",
        status="published",
        price_eur=Decimal(".13"),
        checked_at=stamp - timedelta(days=1),
        paid_consent_at=None,
    )
    node = NS(
        enabled=True, id="pc", owner_id="u", metrics={"qwen": True}, seen_at=stamp
    )
    conn = NS(
        kind="pc_qwen",
        owner_user_id="u",
        config_json={
            "node": "pc",
            "renewal": {
                "listing": "a",
                "limit": 100,
                "price": "0.13",
                "day": "2026-12-21",
            },
        },
    )
    probe = AsyncMock(return_value=True)
    monkeypatch.setattr(renewal.ai_providers, "probe", probe)
    await renewal.refresh(row, conn, node, stamp)
    assert row.calls_left == 100 and row.paid_consent_at == stamp
    row.calls_left = 98
    await renewal.refresh(row, conn, node, stamp + timedelta(minutes=2))
    assert row.paid_consent_at is None
    node.seen_at = stamp + timedelta(minutes=3)
    await renewal.refresh(row, conn, node, node.seen_at)
    assert row.calls_left == 98 and row.paid_consent_at == node.seen_at
    probe.assert_awaited_once()
    node.enabled = False
    await renewal.refresh(row, conn, node, node.seen_at)
    assert row.calls_left == 0 and "renewal" not in conn.config_json
    node.enabled = True
    await renewal.refresh(row, conn, node, node.seen_at)
    assert row.paid_consent_at is None


@pytest.mark.asyncio
async def test_stats_reoffer_until_cap_and_revoke(monkeypatch):
    stamp = datetime(2026, 12, 22, tzinfo=UTC)
    monkeypatch.setattr(orders, "now", lambda: stamp)
    monkeypatch.setattr(orders, "current", lambda n: True)
    monkeypatch.setattr(orders, "get_settings", lambda: NS(ff_compute_orders=True))
    node = NS(benchmark={"cores": 3}, metrics={"catalog_v2": True})
    s = NS(scalar=AsyncMock(return_value=node))
    await orders.offer(s, "u", "pc", Decimal(".02"), "stats", True, None, 2)
    for remaining in [1, 0]:
        orders.consume(node)
        orders.renew(node, stamp)
        assert bool(node.price_eur) == bool(remaining)
        assert node.benchmark["renewal"]["remaining"] == remaining
    orders.renew(node, stamp + timedelta(days=1))
    assert (
        node.price_eur == Decimal(".02") and node.benchmark["renewal"]["remaining"] == 2
    )
    await orders.offer(s, "u", "pc", None)
    orders.renew(node, stamp + timedelta(days=2))
    assert node.price_eur is None and "renewal" not in node.benchmark
