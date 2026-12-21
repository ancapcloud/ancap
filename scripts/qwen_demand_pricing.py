"""Guarded pilot pricing for an explicitly selected pair of local Qwen offers.

Run as an operator with --primary and --reserve listing UUIDs. Default is
read-only: --apply authorizes one adjustment for both selected sellers.
This is demand-linked pricing, not a bidding queue. No orders are created.
Applying requires matching stored opt-ins for both provider accounts.
"""

import argparse
import asyncio
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import String, cast, or_, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import (
    AIModelOrder,
    AIModelQuote,
    AIProviderListing,
    LedgerEvent,
    WorkflowConnection,
    WorkflowRecipe,
    WorkflowSubscription,
)
from app.db.session import SessionLocal
from app.services import ai_providers, pc_provider, workflow_market
from app.services.qwen_price_policy import CAP, FLOOR, opt_in_matches

WINDOW_HOURS = 24
log = logging.getLogger(__name__)


def next_price(current_cents: int, distinct_buyers: int) -> int:
    """Move by at most one cent, toward the tier for current demand."""
    if not FLOOR <= current_cents <= CAP or distinct_buyers < 0:
        raise ValueError("Current price or demand is outside the pilot")
    target = 3 if distinct_buyers >= 15 else 2 if distinct_buyers >= 5 else 1
    return current_cents + (target > current_cents) - (target < current_cents)


def require(ok, message):
    if not ok:
        raise ValueError(message)


async def count_recent_buyers(s, now, recipe_ids, owners, internal_order_ids):
    # Orders may settle automatically after a 48-hour review; date the actual payout.
    recent_payout = select(LedgerEvent.id).where(
        LedgerEvent.metadata_["ai_order_id"].astext == cast(AIModelOrder.quote_id, String),
        LedgerEvent.metadata_["stage"].astext == "payout",
        LedgerEvent.amount_currency == "ACP",
        LedgerEvent.ts >= now - timedelta(hours=WINDOW_HOURS),
    ).exists()
    buyer_q = (
        select(AIModelQuote.buyer_id)
        .join(AIModelOrder, AIModelOrder.quote_id == AIModelQuote.id)
        .where(
            AIModelOrder.status == "paid",
            recent_payout,
            AIModelOrder.routing["bundle"]["recipe"].astext.in_(recipe_ids),
            AIModelQuote.buyer_id.not_in(owners),
        )
        .distinct()
        .limit(15)
    )
    if internal_order_ids:
        buyer_q = buyer_q.where(AIModelOrder.quote_id.not_in(internal_order_ids))
    return len(list(await s.scalars(buyer_q)))


async def has_live_subscription(s, ids, recipe_ids):
    # Ordinary workflow recipes may use either offer as a main model or fallback.
    # Older recipes store the steps array directly rather than in a steps field.
    references = [
        container.contains([{key: oid}])
        for container in (WorkflowRecipe.steps, WorkflowRecipe.steps["steps"])
        for key in ("offer_id", "fallback_id")
        for oid in ids
    ]
    return await s.scalar(
        select(WorkflowSubscription.id)
        .join(WorkflowRecipe, WorkflowRecipe.id == WorkflowSubscription.recipe_id)
        .where(
            or_(WorkflowRecipe.id.in_(recipe_ids), *references),
            WorkflowSubscription.status.in_(("active", "paused")),
        )
        .limit(1)
    )


async def evaluate(primary: UUID, reserve: UUID, apply: bool):
    p, r = str(primary), str(reserve)
    pair = {"primary": p, "reserve": r}
    ids = sorted(pair.values())
    require(p != r, "The offers must be distinct")
    require(workflow_market.eur_to_acp(Decimal("0.01")) == Decimal(1)
            and workflow_market.eur_to_acp(Decimal("0.03")) == Decimal(3),
            "ACP conversion does not match the authorized range")
    now = ai_providers.now()
    async with SessionLocal.begin() as s:
        if not apply:
            await s.execute(text("SET TRANSACTION READ ONLY"))
        await s.execute(text("SET LOCAL lock_timeout = '4s'"))
        await s.execute(text("SET LOCAL statement_timeout = '15s'"))
        pair_q = select(WorkflowRecipe).where(
            or_(
                WorkflowRecipe.steps["qwen_pair"]["primary"].astext.in_(ids),
                WorkflowRecipe.steps["qwen_pair"]["reserve"].astext.in_(ids),
            )
        ).order_by(WorkflowRecipe.id)
        recipes = list(await s.scalars(pair_q.with_for_update() if apply else pair_q))
        require(recipes, "No paired workflows")
        for recipe in recipes:
            policy = workflow_market.policy(recipe)
            require(all(policy.get(k) == v for k, v in pair.items()), "An offer is shared with another pair")
        offer_q = select(AIProviderListing, WorkflowConnection).join(WorkflowConnection).where(
            AIProviderListing.id.in_(ids)
        ).order_by(AIProviderListing.id)
        rows = {str(o.id): (o, c) for o, c in await s.execute(
            offer_q.with_for_update() if apply else offer_q
        )}
        require(len(rows) == 2, "Both offers must exist")
        price = rows[p][0].price_eur
        owners = {str(conn.owner_user_id) for _, conn in rows.values()}
        require(len(owners) == 2, "Pair must have distinct provider identities")
        for key, model in ((p, pc_provider.MODEL), (r, pc_provider.CPU_MODEL)):
            offer, conn = rows[key]
            cfg = conn.config_json or {}
            renewal = cfg.get("renewal") or {}
            require(
                conn.kind == "pc_qwen" and offer.model == model
                and offer.status == "published" and offer.price_eur == price
                and renewal.get("listing") == key and renewal.get("price") == str(price),
                "Offer or renewal is not an eligible paired Qwen listing",
            )
        require(all(workflow_market.policy(x).get("price") == str(price) for x in recipes),
                "Workflow terms disagree with offer price")
        recipe_ids = [str(x.id) for x in recipes]
        internal_order_ids = [
            str(operator)
            for x in recipes
            if (operator := workflow_market.policy(x).get("operator_order"))
        ]
        buyers = await count_recent_buyers(s, now, recipe_ids, owners, internal_order_ids)
        current_cents = int(price * 100)
        proposed_cents = next_price(current_cents, buyers)
        proposed = Decimal(proposed_cents).scaleb(-2)
        result = {
            "current_eur": str(price),
            "proposed_eur": str(proposed),
            "distinct_paid_buyers_24h_capped_at_15": buyers,
            "applied": False,
        }
        if not apply:
            return result
        require(
            all(opt_in_matches((rows[key][1].config_json or {}).get("qwen_demand_pricing"), p, r, role)
                for role, key in pair.items()),
            "Matching demand pricing opt-ins are required for both sellers",
        )
        if proposed == price:
            return result
        changed_after = now - timedelta(hours=1)
        for _, connection in rows.values():
            stamp = (connection.config_json or {}).get("demand_pricing_last_change")
            if stamp and datetime.fromisoformat(stamp) > changed_after:
                return {**result, "blocked": "price changed within the last hour"}
        if await has_live_subscription(s, ids, recipe_ids):
            return {**result, "blocked": "workflow has an active or paused subscription"}
        reserved = await s.scalar(select(AIModelOrder.quote_id).join(
            AIModelQuote, AIModelQuote.id == AIModelOrder.quote_id
        ).where(
            AIModelOrder.status == "reserved",
            or_(
                *(AIModelOrder.routing["offers"].has_key(k) for k in ids),
                *(AIModelQuote.terms["request"]["offer_ids"].contains([k]) for k in ids),
            ),
        ).limit(1))
        if reserved:
            return {**result, "blocked": "matching order still executing"}
        current = await workflow_market.inventory(s)
        require(all(k in current for k in ids), "Both providers must be available")
        expected = {}
        for recipe in recipes:
            value = workflow_market.cost(recipe, current)
            require(value is not None, "Current workflow is unavailable")
            data = workflow_market.resolve(recipe, current)
            require(all(step["offer_id"] == p and step["fallback_id"] == r for step in data["steps"]),
                    "Primary and reserve must be selected for each step")
            expected[str(recipe.id)] = workflow_market.eur_to_acp(
                recipe.price_eur + proposed * len(data["steps"])
            )
        for offer, conn in rows.values():
            cfg = conn.config_json
            offer.price_eur = proposed
            conn.config_json = {
                **cfg, "renewal": {**cfg["renewal"], "price": str(proposed)},
                "demand_pricing_last_change": now.isoformat(),
            }
        for recipe in recipes:
            recipe.steps = {
                **recipe.steps, "qwen_pair": {**workflow_market.policy(recipe), "price": str(proposed)}
            }
        await s.flush()
        live = await workflow_market.inventory(s)
        for recipe in recipes:
            data = workflow_market.resolve(recipe, live)
            require(
                data and workflow_market.cost(recipe, live) == expected[str(recipe.id)]
                and all(step["offer_id"] == p and step["fallback_id"] == r for step in data["steps"]),
                "Price or fallback verification failed; no changes committed",
            )
        return {**result, "applied": True}


async def tick_opted_in():
    setting = WorkflowConnection.config_json["qwen_demand_pricing"]
    async with SessionLocal() as s:
        rows = (await s.execute(
            select(AIProviderListing.id, setting["reserve"].astext)
            .join(WorkflowConnection)
            .where(WorkflowConnection.kind == "pc_qwen", setting["role"].astext == "primary")
            .order_by(AIProviderListing.id)
            .limit(50)
        )).all()
    for primary, reserve in rows:
        try:
            result = await evaluate(UUID(str(primary)), UUID(str(reserve)), apply=True)
            if result["applied"]:
                log.info("Applied one Qwen demand-pricing step")
        except (ValueError, KeyError, TypeError, SQLAlchemyError) as exc:
            log.warning("Skipped invalid or busy Qwen demand-pricing pair (%s)", type(exc).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", required=True, type=UUID)
    parser.add_argument("--reserve", required=True, type=UUID)
    parser.add_argument("--apply", action="store_true", help="Apply one step instead of previewing")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(evaluate(args.primary, args.reserve, args.apply))))


if __name__ == "__main__":
    main()
