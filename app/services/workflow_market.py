"""Explicit catalog publishing, recommendations, capped schedules and settled income."""

import logging
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import Numeric, cast, func, or_, select

from app.config import get_settings
from app.db.models import (
    Account,
    ComputeOrder,
    LedgerEvent,
)
from app.db.models import (
    AIModelOrder as Order,
)
from app.db.models import (
    AIModelQuote as Quote,
)
from app.db.models import (
    AIProviderListing as Listing,
)
from app.db.models import (
    WorkflowConnection as Connection,
)
from app.db.models import (
    WorkflowRecipe as Recipe,
)
from app.db.models import (
    WorkflowSubscription as Sub,
)
from app.db.session import SessionLocal
from app.schemas.ai_providers import ComputeTail, PaidWorkflow, QuoteRequest
from app.services import ai_providers as providers
from app.services import ai_quotes, paid_workflows, pc_provider, workflow_bundle
from app.services.ai_orders import require
from app.services.eur_pricing import eur_to_acp


def spec(recipe):
    return (
        {"mode": recipe.steps["mode"], "steps": recipe.steps["steps"]}
        if isinstance(recipe.steps, dict)
        else {"steps": recipe.steps, "mode": "sequential"}
    )


def policy(recipe):
    return recipe.steps.get("qwen_pair") if isinstance(recipe.steps, dict) else None


def resolve(recipe, offers, buyer=None):
    data = spec(recipe)
    pair = policy(recipe)
    if not pair:
        return data
    usable = []
    for oid, model in [
        (pair["primary"], pc_provider.MODEL),
        (pair["reserve"], pc_provider.CPU_MODEL),
    ]:
        if oid not in offers:
            continue
        provider, seller = offers[oid]
        if (
            seller != buyer
            and provider.model == model
            and provider.price_eur == Decimal(pair["price"])
            and provider.calls_left >= len(data["steps"])
        ):
            usable.append(oid)
    if not usable:
        return None
    return {
        "mode": data["mode"],
        "steps": [
            {
                **step,
                "offer_id": usable[0],
                "fallback_id": usable[1] if len(usable) > 1 else None,
            }
            for step in data["steps"]
        ],
    }


async def publish(s, user, key, body):
    row = await s.scalar(
        select(Recipe)
        .where(Recipe.id == str(key), Recipe.author_id == str(user))
        .with_for_update()
    )
    require(row, "Recipe unavailable")
    if body.public:
        require(body.title and not row.publication, "Title required or already public")
        row.title = body.title
        row.publication = str(uuid4())
    else:
        row.publication = None
    return {"id": row.id, "publication": row.publication}


async def ratings(s):
    authors = defaultdict(Counter)
    suppliers = defaultdict(Counter)
    query = (
        select(
            Order.status,
            Order.routing["bundle"]["author"].astext,
            Order.routing["attempts"],
            Order.routing["executed"],
            Order.routing["offers"],
            Quote.terms["offers"],
        )
        .join(Quote, Quote.id == Order.quote_id)
        .where(Order.status.in_(("paid", "refunded")))
    )
    async for status, author, attempts, executed, offers, quoted in await s.stream(
        query
    ):
        if author:
            authors[author][status] += 1
        if attempts is None:
            sellers = {o["seller"] for o in quoted}
        else:
            sellers = {
                offers[a["offer"]]["seller"]
                for a in attempts
                if a["offer"] in (offers or {})
            }
        for seller in sellers:
            delivered = attempts is None or any(
                offers[oid]["seller"] == seller
                for oid in (executed or [])
                if oid in offers
            )
            suppliers[seller][status if delivered else "refunded"] += 1
    return authors, suppliers


def score(counts):
    total = sum(counts.values())
    return {
        "paid": counts["paid"],
        "refunded": counts["refunded"],
        "rating": round(100 * counts["paid"] / total, 1) if total else None,
    }


async def inventory(s):
    rows = await s.execute(
        select(Listing, Connection)
        .join(Connection)
        .where(
            Listing.status == "published",
            Listing.checked_at > providers.now() - providers.TTL,
            Listing.calls_left > 0,
        )
    )
    return {
        str(row.id): (row, str(conn.owner_user_id))
        for row, conn in rows
        if paid_workflows.eligible(row, conn)
    }


def cost(recipe, offers, buyer=None):
    total = recipe.price_eur
    used = Counter()
    data = resolve(recipe, offers, buyer)
    if not data:
        return None
    for step in data["steps"]:
        oid = step["offer_id"]
        if oid not in offers:
            return None
        row, seller = offers[oid]
        used[oid] += 1
        if seller == buyer or row.calls_left < used[oid]:
            return None
        alt = step.get("fallback_id")
        if alt:
            if alt not in offers:
                return None
            other, owner = offers[alt]
            if (
                owner in (buyer, seller)
                or (other.model != row.model and not policy(recipe))
                or other.price_eur != row.price_eur
            ):
                return None
        total += row.price_eur
    return eur_to_acp(total)


async def catalog(s, offset, limit):
    recipes = list(
        await s.scalars(
            select(Recipe)
            .where(Recipe.publication.is_not(None))
            .order_by(Recipe.title, Recipe.id)
            .offset(offset)
            .limit(limit)
        )
    )
    if not recipes:
        return []
    authors, suppliers = await ratings(s)
    offers = await inventory(s)
    results = []
    for row in recipes:
        data = resolve(row, offers) or spec(row)
        total = cost(row, offers)
        results.append(
            {
                "id": row.id,
                "publication": row.publication,
                "title": row.title,
                "mode": data["mode"],
                "author": score(authors[str(row.author_id)]),
                "author_eur": str(row.price_eur),
                "total_acp": str(total) if total else None,
                "reserve_active": bool(
                    policy(row)
                    and total
                    and data["steps"][0]["offer_id"] == policy(row)["reserve"]
                ),
                "backup_model": pc_provider.CPU_MODEL
                if policy(row) and total and data["steps"][0].get("fallback_id")
                else None,
                "input_label": (policy(row) or {}).get("input_label"),
                "available": bool(total and get_settings().ff_ai_paid_calls),
                "steps": len(data["steps"]),
                "providers": [
                    {"model": offers[oid][0].model, **score(suppliers[offers[oid][1]])}
                    for step in data["steps"]
                    if (oid := step["offer_id"]) in offers
                ],
            }
        )
    return results


async def optimize(s, user, body):
    inventory_rows = await inventory(s)
    _, suppliers = await ratings(s)
    used = Counter()
    result = []
    initial = Decimal(0)
    total = Decimal(0)

    def rank(pair):
        row, seller = pair
        stats = suppliers[seller]
        reliability = Decimal(stats["paid"] + 2) / (sum(stats.values()) + 3)
        latency = row.latency_ms if row.latency_ms is not None else 60000
        return (
            {
                "price": row.price_eur,
                "latency": latency,
                "reliability": -reliability,
                "balanced": row.price_eur
                * (1 + Decimal(min(latency, 60000)) / 60000)
                / reliability,
            }[body.priority],
            row.price_eur,
            str(row.id),
        )

    require(
        all(str(key) in inventory_rows for key in body.offer_ids), "Offer unavailable"
    )
    positions = sorted(
        range(len(body.offer_ids)),
        key=lambda i: inventory_rows[str(body.offer_ids[i])][0].price_eur,
    )
    for position in positions:
        key = body.offer_ids[position]
        original = inventory_rows[str(key)][0]
        initial += original.price_eur
        options = [
            (r, owner)
            for r, owner in inventory_rows.values()
            if owner != str(user)
            and r.model == original.model
            and r.calls_left > used[str(r.id)]
            and r.price_eur <= original.price_eur
        ]
        require(options, "No compatible provider")
        row, seller = min(options, key=rank)
        total += row.price_eur
        used[str(row.id)] += 1
        result.append(
            {
                "id": row.id,
                "price_eur": str(row.price_eur),
                "model": row.model,
                "latency_ms": row.latency_ms,
                **score(suppliers[seller]),
            }
        )
    return {
        "offers": [item for _, item in sorted(zip(positions, result, strict=True))],
        "price_eur": str(total),
        "saving_acp": str(eur_to_acp(initial - total)) if initial > total else "0",
    }


async def subscribe(s, user, key, body):
    require(
        get_settings().ff_ai_paid_calls and body.confirm_external_review_48h,
        "Paid schedule disabled or unconfirmed",
    )
    recipe = await s.get(Recipe, str(key), with_for_update=True)
    require(
        recipe
        and recipe.publication == str(body.publication)
        and str(recipe.author_id) != str(user),
        "Publication unavailable",
    )
    require(
        not (policy(recipe) or {}).get("input_label"),
        "Custom input requires a one-off run",
    )
    tail = body.compute.model_dump(mode="json") if body.compute else None
    previous = await s.get(Sub, str(body.request_id))
    if previous:
        require(
            str(previous.buyer_id) == str(user)
            and str(previous.recipe_id) == str(key)
            and previous.interval_hours == body.interval_hours
            and previous.requested_runs == body.runs
            and previous.per_run == body.per_run
            and previous.cap_acp == body.cap_acp
            and previous.publication == str(body.publication)
            and previous.compute == tail,
            "Request ID conflict",
        )
        return previous
    require(
        not await s.scalar(
            select(Sub.id).where(
                Sub.buyer_id == str(user),
                Sub.recipe_id == str(key),
                Sub.status == "active",
            )
        ),
        "Schedule already active",
    )
    # Match the repricer's recipe-then-listing lock order. Price reads for ordinary
    # recipes and explicit failovers must occur after acquiring these locks too.
    pair = policy(recipe)
    offer_ids = (
        {pair["primary"], pair["reserve"]}
        if pair
        else {
            step[field]
            for step in spec(recipe)["steps"]
            for field in ("offer_id", "fallback_id")
            if step.get(field)
        }
    )
    if offer_ids:
        await s.execute(
            select(Listing.id)
            .where(Listing.id.in_(offer_ids))
            .order_by(Listing.id)
            .with_for_update(of=Listing)
        )
    offers = await inventory(s)
    base = cost(recipe, offers, str(user))
    require(base is not None, "Offer unavailable")
    if body.compute:
        await workflow_bundle.prepare(
            s,
            user,
            PaidWorkflow(
                **resolve(recipe, offers, str(user)),
                recipe_id=recipe.id,
                compute=body.compute,
                confirmed_acp=body.per_run,
                confirm_external_review_48h=True,
            ),
        )
        base += body.compute.charge_acp
    require(
        body.per_run == base and body.per_run * body.runs <= body.cap_acp,
        "Price or budget mismatch",
    )
    row = Sub(
        id=str(body.request_id),
        buyer_id=str(user),
        recipe_id=str(key),
        publication=recipe.publication,
        compute=tail,
        interval_hours=body.interval_hours,
        requested_runs=body.runs,
        remaining=body.runs,
        cap_acp=body.cap_acp,
        used_acp=0,
        per_run=body.per_run,
        next_at=providers.now() + timedelta(hours=body.interval_hours),
        status="active",
    )
    s.add(row)
    await s.flush()
    return row


async def subscriptions(s, user):
    return list(
        await s.scalars(
            select(Sub).where(Sub.buyer_id == str(user)).order_by(Sub.next_at)
        )
    )


async def cancel(s, user, key):
    row = await s.scalar(
        select(Sub)
        .where(Sub.id == str(key), Sub.buyer_id == str(user))
        .with_for_update()
    )
    require(row, "Subscription unavailable")
    row.status = "cancelled"
    return row


async def trigger(s, row):
    now = providers.now()
    recipe = await s.get(Recipe, row.recipe_id, with_for_update=True)
    require(
        recipe and recipe.publication == row.publication and row.remaining > 0,
        "Subscription expired",
    )
    if row.last_quote_id:
        previous = await s.get(Order, row.last_quote_id)
        require(
            previous and previous.status not in ("refunded", "disputed"),
            "Previous order interrupted",
        )
        if previous.status != "paid":
            row.next_at = now + timedelta(minutes=30)
            return
    data = resolve(recipe, await inventory(s), str(row.buyer_id))
    require(data, "Offer unavailable")
    quote = await ai_quotes.save(
        s,
        row.buyer_id,
        QuoteRequest(
            request_id=uuid4(), offer_ids=[x["offer_id"] for x in data["steps"]]
        ),
    )
    tail = ComputeTail.model_validate(row.compute) if row.compute else None
    amount = quote.estimate.charge_acp + eur_to_acp(recipe.price_eur)
    if tail:
        amount += tail.charge_acp
    require(
        amount == row.per_run and row.used_acp + amount <= row.cap_acp, "Budget changed"
    )
    body = PaidWorkflow(
        **data,
        recipe_id=recipe.id,
        compute=tail,
        confirmed_acp=amount,
        confirm_external_review_48h=True,
    )
    await paid_workflows.enqueue(s, row.buyer_id, quote.id, body, row.id)
    row.last_quote_id = str(quote.id)
    row.used_acp += amount
    row.remaining -= 1
    row.next_at = now + timedelta(hours=row.interval_hours)
    if not row.remaining:
        row.status = "completed"


async def schedule_due(limit):
    if not get_settings().ff_ai_paid_calls:
        return
    for _ in range(limit):
        try:
            async with SessionLocal.begin() as s:
                row = await s.scalar(
                    select(Sub)
                    .where(Sub.status == "active", Sub.next_at <= providers.now())
                    .order_by(Sub.next_at)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
                if not row:
                    break
                try:
                    async with s.begin_nested():
                        await trigger(s, row)
                except HTTPException as exc:
                    row.status = "paused"
                    row.pause_reason = {
                        "Subscription expired": "unpublished",
                        "Previous order interrupted": "previous_order",
                        "Budget changed": "price",
                        "Insufficient ACP": "balance",
                        "Node unavailable or same owner": "compute",
                    }.get(str(exc.detail), "provider")
        except Exception:
            logging.getLogger(__name__).exception("Failed to enqueue subscription")
            break


async def sales(s, user):
    """Count one settled order per recipe and buyer, regardless of payout roles."""
    payout = LedgerEvent
    oid = payout.metadata_["ai_order_id"].astext
    receipts = (
        select(
            oid.label("oid"),
            func.sum(payout.amount_value).label("amount"),
            func.max(payout.ts).label("paid_at"),
        )
        .join(Account, Account.id == payout.dst_account_id)
        .where(
            Account.owner_type == "user",
            Account.owner_id == str(user),
            payout.amount_currency == "ACP",
            payout.metadata_["stage"].astext == "payout",
            oid.is_not(None),
        )
        .group_by(oid)
        .subquery()
    )
    from sqlalchemy import String

    rid = Order.routing["bundle"]["recipe"].astext
    orders = (
        select(
            Recipe.title,
            Recipe.id,
            Quote.buyer_id,
            receipts.c.amount,
            receipts.c.paid_at,
            (
                Recipe.steps["qwen_pair"]["operator_order"].astext == receipts.c.oid
            ).label("internal"),
        )
        .join_from(Order, Quote, Order.quote_id == Quote.id)
        .join(Recipe, cast(Recipe.id, String) == rid)
        .join(receipts, receipts.c.oid == cast(Order.quote_id, String))
        .where(Order.status == "paid")
        .order_by(receipts.c.paid_at, Order.quote_id)
    )
    return await summarize(await s.stream(orders), providers.now() - timedelta(days=30))


async def summarize(rows, since):
    seen = set()
    stats = {}
    internal = 0
    repeat = 0
    recent = Decimal(0)
    gross = Decimal(0)
    async for title, rid, buyer, amount, paid_at, operator in rows:
        if operator:
            internal += 1
            continue
        row = stats.setdefault(
            rid,
            {
                "title": title or "Workflow",
                "paid": 0,
                "repeat": 0,
                "earned": Decimal(0),
            },
        )
        row["paid"] += 1
        row["earned"] += amount
        gross += amount
        if paid_at >= since:
            recent += amount
        if (rid, buyer) in seen:
            row["repeat"] += 1
            repeat += 1
        seen.add((rid, buyer))
    top = sorted(stats.values(), key=lambda x: x["earned"], reverse=True)
    return {
        "paid": len(seen) + repeat,
        "repeat": repeat,
        "buyers": len({buyer for _, buyer in seen}),
        "earned": str(gross),
        "last_30d": str(recent),
        "internal": internal,
        "recipes": [{**x, "earned": str(x["earned"])} for x in top[:10]],
    }


async def earnings(s, user):
    event = LedgerEvent
    role = func.coalesce(event.metadata_["service"].astext, "legacy")
    query = (
        select(role, func.sum(event.amount_value), func.count())
        .join(Account, Account.id == event.dst_account_id)
        .where(
            Account.owner_type == "user",
            Account.owner_id == str(user),
            event.amount_currency == "ACP",
            event.metadata_["stage"].astext == "payout",
            event.metadata_["ai_order_id"].astext.is_not(None)
            | event.metadata_["compute_order_id"].astext.is_not(None),
        )
        .group_by(role)
    )
    lines = [
        {"role": name, "acp": str(amount), "payments": count}
        for name, amount, count in await s.execute(query)
    ]
    return {
        "sales": await sales(s, user),
        "total_acp": str(sum((Decimal(x["acp"]) for x in lines), Decimal(0))),
        "lines": lines,
    }


async def owned(s, user):
    rows = await s.scalars(
        select(Recipe).where(Recipe.author_id == str(user)).order_by(Recipe.id)
    )
    return [
        {
            "id": row.id,
            "title": row.title,
            "published": bool(row.publication),
            "price_eur": str(row.price_eur),
            "mode": spec(row)["mode"],
        }
        for row in rows
    ]


async def network_income(s):
    """Aggregate settled Compute turnover and actual ledger payouts, in ACP."""
    event = LedgerEvent
    payout_query = select(func.coalesce(func.sum(event.amount_value), 0)).where(
        event.amount_currency == "ACP",
        event.metadata_["stage"].astext == "payout",
        or_(
            event.metadata_["compute_order_id"].astext.is_not(None),
            event.metadata_["service"].astext == "compute",
        ),
    )
    paid_condition = ComputeOrder.status == "paid"
    paid, refunded, gross, payout = (
        await s.execute(
            select(
                func.count().filter(paid_condition),
                func.count().filter(ComputeOrder.status == "refunded"),
                func.coalesce(
                    func.sum(cast(ComputeOrder.terms["gross"].astext, Numeric)).filter(
                        paid_condition
                    ),
                    0,
                ),
                payout_query.scalar_subquery(),
            ).select_from(ComputeOrder)
        )
    ).one()
    turnover = gross / 100
    return {
        "paid_orders": paid,
        "refunded_orders": refunded,
        "turnover_acp": str(turnover),
        "payout_acp": str(payout),
        "fee_acp": str(turnover - payout),
    }
