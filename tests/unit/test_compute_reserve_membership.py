"""Optional work must target a node in the live, consented network."""

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services import compute_health_reserve as reserve

STAMP = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)


def _node(key, **overrides):
    fields = dict(
        id=key, owner_id="accepted", enabled=True, paused=False,
        seen_at=STAMP, reserve_purpose=None, price_eur=None, ready=True,
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


class _Session:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    async def scalars(self, statement):
        self.calls += 1
        if self.calls % 2:
            return [node for node in self.rows if node.enabled]
        return [node.id for node in self.rows if node.enabled]

    async def flush(self):
        pass


def test_optional_work_checks_target_membership_after_reserve_refresh(monkeypatch):
    async def accepted(session):
        return {"accepted"}

    monkeypatch.setattr(reserve, "accepted_owner_ids", accepted)
    monkeypatch.setattr(reserve, "now", lambda: STAMP)
    monkeypatch.setattr(reserve, "ready", lambda node: node.ready)
    fleet = [_node(f"reserve-{i}") for i in range(6)]
    # A model provider need not itself have a reserve benchmark. Preserve
    # the previous eligibility policy for this healthy, consented node.
    provider = _node("provider", ready=False)
    inactive = _node("inactive", owner_id="obsolete", ready=False)
    stale = _node("stale", seen_at=STAMP - timedelta(seconds=90), ready=False)
    offline = _node("offline", seen_at=None, ready=False)
    paused = _node("paused", paused=True, ready=False)
    disabled = _node("disabled", enabled=False, ready=False)
    rows = fleet + [provider, inactive, stale, offline, paused, disabled]
    session = _Session(rows)

    async def check():
        state = await reserve.refresh(session)
        assert state["status"] == "sufficient"
        assert state["online"] == 7
        assert state["remainder"] == 1
        assert await reserve.optional_allowed(session)
        assert await reserve.may_take_optional(session, provider)
        assert not await reserve.may_take_optional(session, inactive)
        assert not await reserve.may_take_optional(session, stale)
        assert not await reserve.may_take_optional(session, offline)
        assert not await reserve.may_take_optional(session, paused)
        assert not await reserve.may_take_optional(session, disabled)
        assert not await reserve.may_take_optional(session, fleet[0])
        assert not await reserve.may_take_optional(session, _node("absent"))
        assert not await reserve.may_take_optional(session, None)
        assert all(not key.endswith("_ids") for key in reserve.public_view(state))

    asyncio.run(check())
