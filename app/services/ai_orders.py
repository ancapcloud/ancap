"""AI escrow. Trusted executor supplies consent and verified delivery receipts.
Caller owns the transaction. Every transition locks the same quote first.
"""

import logging
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    Account,
    User,
)
from app.db.models import (
    AIModelOrder as Order,
)
from app.db.models import (
    AIModelQuote as Quote,
)
from app.db.models import (
    LedgerEventTypeEnum as Event,
)
from app.schemas.ai_providers import OpenDispute, OrderView
from app.services import ai_providers, ai_quotes, ledger
from app.services.notifications import create_notification


def require(condition, detail):
    if not condition:
        raise HTTPException(409, detail)


async def locked(session, key, buyer=None):
    query = select(Quote).where(Quote.id == str(key))
    if buyer is not None:
        query = query.where(Quote.buyer_id == str(buyer))
    quote = await session.scalar(
        query.with_for_update().execution_options(populate_existing=True)
    )
    if not quote:
        raise HTTPException(404, "Order not found")
    order = await session.get(Order, quote.id, populate_existing=True)
    return quote, order


async def existing(session, key, buyer=None):
    quote, order = await locked(session, key, buyer)
    if not order:
        raise HTTPException(404, "Order not found")
    return quote, order


async def spendable(session, kind, owner):
    if await ledger.is_ledger_invariant_halted(session):
        raise HTTPException(503, "Ledger paused")
    account = await ledger.get_or_create_account(session, kind, UUID(str(owner)))
    await ledger.lock_account_for_spend(session, account.id)
    await session.scalar(
        select(Account.id).where(Account.id == account.id).with_for_update()
    )
    balance = await ledger.balance_for_account(session, account.id, "ACP")
    return account, balance.get("ACP", Decimal(0))


async def move(session, order, source, kind, owner, amount, event, stage, service=None):
    target = await ledger.get_or_create_account(session, kind, UUID(str(owner)))
    entry = await ledger.append_event(
        session,
        event,
        "ACP",
        amount,
        src_account_id=source.id,
        dst_account_id=target.id,
        metadata={
            "ai_order_id": str(order.quote_id),
            "stage": stage,
            **({"service": service} if service else {}),
        },
    )
    return str(entry.id)


async def notify_buyer(session, quote, status):
    return await create_notification(
        session,
        recipient_user_id=UUID(str(quote.buyer_id)),
        recipient_agent_id=None,
        type=f"ai_order_{status}",
        payload={
            "quote_id": str(quote.id),
            "status": status,
            "url": "/ai/models#orders",
        },
        dedupe_key=f"ai-order:{quote.id}:{status}",
    )


async def record(session, order, status, action, actor, **details):
    if status in ("paid", "refunded", "disputed"):
        await notify_buyer(session, await session.get(Quote, order.quote_id), status)
    order.status = status
    order.history = [
        *order.history,
        dict(
            status=status,
            action=action,
            actor=str(actor),
            at=ai_providers.now().isoformat(),
            **details,
        ),
    ]
    await session.flush()
    return order


async def reserve(
    session,
    key,
    buyer,
    *,
    confirmed_acp: Decimal,
    criteria: str,
    subjective: bool,
    authorized_offers: set[UUID],
    extra_units: int = 0,
):
    """Internal only. authorized_offers is the intersection of buyer and seller consents."""
    quote, order = await locked(session, key, buyer)
    estimate = quote.terms["estimate"]
    manual = subjective or Decimal(estimate["price_eur"]) >= 10
    require(
        0 < len(criteria.strip()) <= 500 and type(subjective) is bool,
        "Invalid acceptance terms",
    )
    require(
        extra_units >= 0
        and confirmed_acp
        == Decimal(estimate["charge_acp"]) + Decimal(extra_units).scaleb(-2),
        "Budget mismatch",
    )
    require(
        {UUID(o["id"]) for o in quote.terms["offers"]} == authorized_offers,
        "Offer consent mismatch",
    )
    if order:
        require(
            order.criteria == criteria and order.manual == manual,
            "Different acceptance terms",
        )
        return order
    source, balance = await spendable(session, "user", buyer)
    require(
        (await ai_quotes.refresh(session, quote)).status == "current",
        "Quote no longer current",
    )
    if balance < confirmed_acp:
        raise HTTPException(402, "Insufficient ACP")
    now = ai_providers.now()
    order = Order(
        quote_id=quote.id,
        charge_acp=confirmed_acp,
        criteria=criteria,
        manual=manual,
        created_at=now,
        due_at=now + timedelta(hours=1),
        history=[],
    )
    event = await move(
        session,
        order,
        source,
        "ai_order",
        quote.id,
        confirmed_acp,
        Event.transfer,
        "reserve",
    )
    session.add(order)
    return await record(session, order, "reserved", "reserve", buyer, events=[event])


async def _finish(session, quote, order, pay, action, actor, **details):
    from app.services.workflow_bundle import close

    await close(session, order, pay)
    source, balance = await spendable(session, "ai_order", quote.id)
    require(balance == order.charge_acp, "Escrow balance mismatch")
    events = []
    if pay:
        shares = (
            order.routing["allocations"]
            if order.routing
            else quote.terms["allocations_acp_hundredths"]
        )
        fee = sum(s["platform_fee"] for s in shares)
        require(
            fee >= 0
            and all(s["payout"] > 0 for s in shares)
            and sum(s["payout"] for s in shares) + fee == balance * 100,
            "Invalid allocation",
        )
        recipients = {s["recipient"] for s in shares}
        users = await session.scalars(
            select(User.id)
            .where(User.id.in_(recipients))
            .order_by(User.id)
            .with_for_update()
        )
        require({str(uid) for uid in users} == recipients, "Missing recipient")
        for share in sorted(shares, key=lambda s: s["recipient"]):
            events.append(
                await move(
                    session,
                    order,
                    source,
                    "user",
                    share["recipient"],
                    Decimal(share["payout"]).scaleb(-2),
                    Event.transfer,
                    "payout",
                    service=share.get("service", "legacy" if order.routing else "ai"),
                )
            )
        if fee:
            events.append(
                await move(
                    session,
                    order,
                    source,
                    "system",
                    PLATFORM_ACCOUNT_OWNER_ID,
                    Decimal(fee).scaleb(-2),
                    Event.fee,
                    "fee",
                )
            )
    else:
        events.append(
            await move(
                session,
                order,
                source,
                "user",
                quote.buyer_id,
                balance,
                Event.refund,
                "refund",
            )
        )
    order.due_at = None
    order.ready_at = None
    if order.routing:
        order.routing = {
            k: v
            for k, v in order.routing.items()
            if k not in ("payload", "lease", "branches")
        }
    return await record(
        session,
        order,
        "paid" if pay else "refunded",
        action,
        actor,
        events=events,
        **details,
    )


async def deliver(session, key, *, receipt: UUID, verified_calls: int, notified: bool):
    """Count only actual AI outputs passing schema, required fields and availability checks."""
    quote, order = await existing(session, key)
    if order.status != "reserved":
        require(
            any(h.get("receipt") == str(receipt) for h in order.history),
            "Delivery already closed",
        )
        return order
    now = ai_providers.now()
    if (
        now >= order.due_at
        or type(verified_calls) is not int
        or verified_calls != quote.terms["estimate"]["requests"]
    ):
        return await _finish(
            session,
            quote,
            order,
            False,
            "failed_delivery",
            "executor",
            receipt=str(receipt),
        )
    require(
        isinstance(receipt, UUID) and notified is True,
        "Delivery and notification required",
    )
    if not order.manual:
        return await _finish(
            session, quote, order, True, "automatic", "executor", receipt=str(receipt)
        )
    order.due_at = now + timedelta(hours=48)
    return await record(
        session, order, "review", "delivered", "executor", receipt=str(receipt)
    )


async def decide(session, key, buyer, decision):
    quote, order = await existing(session, key, buyer)
    if order.history[-1]["action"] == decision.action:
        return order
    require(
        order.status == "review" and ai_providers.now() < order.due_at, "Review closed"
    )
    if decision.action == "accept":
        return await _finish(session, quote, order, True, "accept", buyer)
    require(decision.reason, "Dispute reason required")
    order.due_at = None
    return await record(
        session, order, "disputed", "dispute", buyer, reason=decision.reason
    )


async def disputes(session, operator, offset, limit):
    rows = await session.scalars(
        select(Order)
        .join(Quote)
        .where(
            Order.status == "disputed",
            Quote.buyer_id != str(operator),
            ~Quote.terms.contains({"offers": [{"seller": str(operator)}]}),
            Order.routing.is_(None)
            | ~Order.routing.contains({"sellers": [str(operator)]}),
        )
        .order_by(Order.created_at, Order.quote_id)
        .offset(offset)
        .limit(limit)
    )
    return [
        OpenDispute(
            **OrderView.model_validate(row).model_dump(),
            reason=row.history[-1]["reason"],
            opened_at=row.history[-1]["at"],
            receipt=next(
                h["receipt"] for h in row.history if h["action"] == "delivered"
            ),
        )
        for row in rows
    ]


async def resolve(session, key, operator, resolution):
    quote, order = await existing(session, key)
    parties = {str(quote.buyer_id), *(s["seller"] for s in quote.terms["offers"])}
    if order.routing:
        parties.update(order.routing["sellers"])
    if str(operator) in parties:
        raise HTTPException(403, "Independent operator required")
    if order.history[-1]["action"] == resolution.action:
        return order
    require(order.status == "disputed", "No open dispute")
    return await _finish(
        session,
        quote,
        order,
        resolution.action == "pay",
        resolution.action,
        operator,
        reason=resolution.reason,
    )


async def sweep(session, limit=50):
    now = ai_providers.now()
    keys = list(
        await session.scalars(
            select(Order.quote_id)
            .where(Order.due_at <= now)
            .order_by(Order.due_at, Order.quote_id)
            .limit(limit)
        )
    )
    count = failed = 0
    for key in keys:
        try:
            async with session.begin_nested():
                quote, order = await existing(session, key)
                if (
                    not order.due_at
                    or order.due_at > now
                    or order.status not in ("reserved", "review")
                ):
                    continue
                await _finish(
                    session,
                    quote,
                    order,
                    order.status == "review",
                    "timeout",
                    "scheduler",
                )
            count += 1
        except Exception:
            failed += 1
            logging.getLogger(__name__).exception("Failed to close AI order %s", key)
    return {"closed": count, "failed": failed}
