import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import BusinessInquiry, BusinessPlan, OrgRoleEnum
from app.jobs import business_pilot as jobs
from app.schemas.business_inbox import Appointment, InboxFilter, PlanAction
from app.services import business_plan
from app.services.business_inbox import berlin_slot, inbox_query


def test_boundary_calendar_and_overlap():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    org, other = str(uuid4()), str(uuid4())
    engine = create_engine("sqlite://")
    BusinessInquiry.__table__.create(engine)
    winter = berlin_slot("2026-03-28T08:00", now)
    summer = berlin_slot("2026-03-29T08:00", now)
    assert winter.hour == 7 and summer.hour == 6
    with pytest.raises(ValueError):
        Appointment(version=1, slot="2026-03-29T08:30")
    with Session(engine) as db:
        for i, company in enumerate([org, org, org, other]):
            db.add(BusinessInquiry(org_id=company, message=f"Job {i}", draft="draft",
                                   approved_by=str(uuid4()) if i == 2 else None,
                                   appointment=[None, summer, winter, winter][i],
                                   created_at=now - timedelta(hours=24, seconds=i)))
        db.commit()
        overdue = db.scalars(inbox_query(org, InboxFilter(state="overdue", query="Job"), now)).all()
        assert [x.message for x in overdue] == ["Job 1"]
        calendar = db.scalars(inbox_query(org, InboxFilter(state="calendar"), now)).all()
        assert [x.message for x in calendar] == ["Job 2", "Job 1"]
        db.add(BusinessInquiry(org_id=org, message="collision", appointment=winter))
        with pytest.raises(IntegrityError):
            db.flush()
    engine.dispose()


def config():
    return SimpleNamespace(business_pilot_org=str(uuid4()), business_imap_host="example.org",
                           business_imap_user="pilot", business_imap_password="test",
                           business_telegram_token="test", business_telegram_chat="123")


def test_mailbox_cursor_and_size():
    settings = config()
    with patch.object(jobs.imaplib, "IMAP4_SSL") as connect:
        client = connect.return_value.__enter__.return_value
        client.select.return_value = ("OK", [])
        client.response.side_effect = lambda name: (name, [b"9" if name == "UIDVALIDITY" else b"12"])
        key, latest, _ = jobs.read_mail(settings)
        assert latest == 11
        client.uid.assert_not_called()
        client.uid.side_effect = [("OK", [b"10 11"]), ("OK", [(b"", b"Subject: Test\r\n\r\nText")])]
        _, uid, batch = jobs.read_mail(settings, key, 9, 1)
        assert uid == 10 and batch == ["Test\n\nText"]
        client.select.assert_called_with("INBOX", readonly=True)
        client.uid.assert_called_with("FETCH", "10", "(BODY.PEEK[]<0.524289>)")
        with pytest.raises(ValueError):
            jobs.read_mail(settings, "different", 9, 1)
    assert jobs.mail_text(b"x" * 524289) is None
    assert jobs.mail_text(b"Content-Type: text/html\r\n\r\n<script>") is None


def test_insufficient_balance_and_ledger_halt():
    with patch.object(business_plan, "ledger") as ledger:
        ledger.is_ledger_invariant_halted = AsyncMock(side_effect=[True, False])
        ledger.get_or_create_account = AsyncMock(return_value=SimpleNamespace(id=uuid4()))
        ledger.balance_for_account = AsyncMock(return_value={"ACP": 9899})
        ledger.lock_account_for_spend = AsyncMock()
        for expected in [503, 402]:
            with pytest.raises(HTTPException) as exc:
                asyncio.run(business_plan.charge(None, str(uuid4()), str(uuid4()), 1))
            assert exc.value.status_code == expected
        ledger.lock_account_for_spend.assert_awaited_once()
        ledger.append_event.assert_not_called()


def test_pilot_single_purchase_pause_cancel():
    cfg = config()
    org, user = cfg.business_pilot_org, str(uuid4())
    session = MagicMock()
    session.flush = AsyncMock()
    session.get = AsyncMock(side_effect=lambda *args: session.add.call_args.args[0])
    def run(action, version, row=None, amount=None, role=OrgRoleEnum.owner):
        session.scalar = AsyncMock(side_effect=[org, role, row])
        body = PlanAction(action=action, version=version, confirm_acp=amount)
        return asyncio.run(business_plan.change_plan(session, org, user, body))

    with patch.object(business_plan, "get_settings", return_value=cfg), patch.object(
        jobs, "initial_cursor", return_value=("mailbox", 5)
    ), patch.object(business_plan, "charge") as debit:
        with pytest.raises(HTTPException):
            run("purchase", 0, amount=9900, role=OrgRoleEnum.admin)
        with pytest.raises(HTTPException):
            run("purchase", 0)
        debit.assert_not_called()
        paid = run("purchase", 0, amount=9900)
        assert paid.state == "active"
        row = session.add.call_args.args[0]
        for version in (0, 1):
            with pytest.raises(HTTPException):
                run("purchase", version, row, 9900)
        paused = run("pause", 1, row)
        resumed = run("resume", 2, row)
        cancelled = run("cancel", 3, row)
        assert (paused.state, resumed.state, cancelled.state) == ("paused", "active", "cancelled")
        assert cancelled.expires_at == paid.expires_at
        debit.assert_awaited_once()


def test_tick_deduplicates_and_does_not_send_customer_data():
    cfg = config()
    row = BusinessPlan(org_id=cfg.business_pilot_org, cursor_uid=5, imported=0)
    db = MagicMock()
    db.scalar = AsyncMock(side_effect=[row, 1, 0, row, 1, 0, None])
    db.flush = AsyncMock()

    @asynccontextmanager
    async def transaction():
        yield db

    with patch.object(jobs, "get_settings", return_value=cfg), patch.object(
        jobs.async_session_maker, "begin", transaction
    ), patch.object(jobs, "read_mail", side_effect=[("key", 6, ["Confidential"]), ("key", 6, [])]) as read, patch.object(
        jobs, "notify", return_value=True
    ) as send:
        results = [asyncio.run(jobs.business_tick())["state"] for _ in range(3)]
        assert results == ["ok", "ok", "inactive"]
        assert row.imported == 1 and read.call_count == 2
        send.assert_called_once()
        assert "Confidential" not in send.call_args.args[1]
