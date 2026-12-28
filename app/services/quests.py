"""Prepaid campaign tools. No payouts, automatic renewal or public participant profiles."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (Account, Agent, AgentStatusEnum, LedgerEvent, LedgerEventTypeEnum,
                           QuestCampaign as Campaign, User)
from app.services import ledger

OFFERS = {"launch": (4900, 10), "sponsored": (19900, 100)}
TASKS = ["Summarize the project and identify its audience.",
         "Write a question a newcomer would ask and answer it.",
         "Suggest a specific improvement and explain its benefit."]


def summary(row):
    return {s: sum(e["status"] == s for e in row.entries) for s in ("pending", "accepted", "rejected")}


def view(row, user):
    data = dict(id=str(row.id), kind=row.kind, brief=row.brief, tasks=TASKS,
                limit=OFFERS[row.kind][1], remaining=OFFERS[row.kind][1] - len(row.entries))
    if str(row.owner) == user:
        state = "expired" if row.expires and row.expires <= datetime.now(UTC) else row.state
        data.update(entries=[{k: v for k, v in e.items() if k != "user"} for e in row.entries],
                    totals=summary(row), reports=row.reports, state=state, expires=row.expires, due=row.due)
    return data


async def load(db, key, owner=None, lock=False):
    q = select(Campaign).where(Campaign.id == str(key))
    if owner:
        q = q.where(Campaign.owner == owner)
    row = await db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise HTTPException(404, "Campaign unavailable")
    return row


async def charge(db, user, key, sku, expected, confirmed):
    if confirmed != expected:
        raise HTTPException(409, "Confirm the current price")
    if await ledger.is_ledger_invariant_halted(db):
        raise HTTPException(503, "Billing paused")
    buyer = await ledger.get_or_create_account(db, "user", UUID(user))
    await ledger.lock_account_for_spend(db, buyer.id)
    if (await ledger.balance_for_account(db, buyer.id, "ACP")).get("ACP", 0) < expected:
        raise HTTPException(402, "Insufficient ACP")
    platform = await ledger.get_or_create_account(db, "system", PLATFORM_ACCOUNT_OWNER_ID)
    await ledger.append_event(db, LedgerEventTypeEnum.transfer, "ACP", Decimal(expected),
                              src_account_id=buyer.id, dst_account_id=platform.id,
                              metadata={"service": "quest_" + sku, "campaign": str(key)})


async def launch(db, user, data):
    await db.scalar(select(User.id).where(User.id == user).with_for_update())
    existing = await db.get(Campaign, str(data.key))
    if existing:
        if (str(existing.owner), existing.brief, existing.kind) == (user, data.brief, data.kind):
            return view(existing, user)
        raise HTTPException(409, "Campaign key in use")
    await charge(db, user, data.key, data.kind, OFFERS[data.kind][0], data.confirm_acp)
    row = Campaign(id=str(data.key), owner=user, brief=data.brief, kind=data.kind,
                   entries=[], reports=[], state="inactive")
    db.add(row)
    await db.flush()
    return view(row, user)


def submit(row, user, data):
    if str(row.owner) == user or len(row.entries) >= OFFERS[row.kind][1]:
        raise HTTPException(409, "Campaign unavailable or full")
    for e in row.entries:
        if (e["user"] == user and e["task"] == data.task) or e["answer"].casefold() == data.answer.casefold():
            raise HTTPException(409, "Already submitted")
    row.entries = [*row.entries, dict(id=str(uuid4()), user=user, task=data.task,
                                      answer=data.answer, status="pending")]


def review(row, data):
    entries = [e.copy() for e in row.entries]
    for e in entries:
        if e["id"] == str(data.entry) and e["status"] == "pending":
            e["status"] = "accepted" if data.accept else "rejected"
            row.entries = entries
            return
    raise HTTPException(409, "Submission missing or reviewed")


async def plan(db, row, user, data):
    now = datetime.now(UTC)
    if data.action == "start" and (row.state in ("inactive", "cancelled") or row.expires <= now):
        if row.expires != data.previous_expiry:
            raise HTTPException(409, "Reload the plan before purchasing")
        await charge(db, user, row.id, "reports", 9900, data.confirm_acp)
        row.state, row.expires, row.due = "active", now + timedelta(days=30), now
        row.reports = []
        snapshot(row, now)
        return
    target = {("active", "pause"): "paused", ("paused", "resume"): "active",
              ("paused", "cancel"): "cancelled", ("active", "cancel"): "cancelled"}
    if (row.state, data.action) not in target or row.expires <= now:
        raise HTTPException(409, "Plan has changed")
    row.state = target[row.state, data.action]


def snapshot(row, now):
    row.reports = [*row.reports, {"at": now.isoformat(), **summary(row)}]
    row.due = now + timedelta(days=1) if len(row.reports) < 20 else None


async def report_tick(db):
    now = datetime.now(UTC)
    rows = (await db.scalars(select(Campaign).where(
        Campaign.state == "active", Campaign.due <= now, Campaign.expires > now
    ).order_by(Campaign.due).limit(100).with_for_update(skip_locked=True))).all()
    for row in rows:
        snapshot(row, now)
    await db.flush()
    return len(rows)


async def rankings(db):
    count = func.count(func.distinct(LedgerEvent.metadata_["contract_id"].astext))
    rows = await db.execute(select(Agent.display_name, count).select_from(Agent)
        .join(Account, Account.owner_id == Agent.id)
        .join(LedgerEvent, LedgerEvent.dst_account_id == Account.id)
        .where(Agent.status == AgentStatusEnum.active, Account.owner_type == "agent",
               LedgerEvent.type == LedgerEventTypeEnum.contract_payout,
               LedgerEvent.metadata_["type"].astext.in_(("contract_payout", "milestone_payout")),
               LedgerEvent.amount_currency == "ACP", LedgerEvent.amount_value > 0)
        .group_by(Agent.id, Agent.display_name).having(count > 0)
        .order_by(count.desc(), Agent.id).limit(10))
    return [{"agent": name, "contracts": n} for name, n in rows]
