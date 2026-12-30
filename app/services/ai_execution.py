"""Single-call text pilot. Commit the claim before external I/O, never retry a claim."""

import asyncio
import hashlib
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from app.config import get_settings
from app.db.models import (
    AIModelOrder,
    AIModelQuote,
    AIProviderListing,
)
from app.db.session import SessionLocal
from app.schemas.ai_providers import BuyerOrder, OrderView
from app.services import ai_orders, ai_providers, pc_provider
from app.services.compute_catalog import attach
from app.services.hosted_models import call_hosted, default_model, hosted_complete
from app.services.workflow_ops_support import seal, unseal
from app.services.workflow_step_receipt import step_receipts


async def consent(session, owner, key, allow, renew_daily=False):
    pair = (
        await session.execute(
            ai_providers.owned(owner)
            .where(AIProviderListing.id == str(key))
            .with_for_update()
        )
    ).one_or_none()
    if not pair:
        raise HTTPException(404, "Offer not found")
    row, conn = pair
    if allow:
        ai_orders.require(
            get_settings().ff_ai_paid_calls
            and ai_providers.view(row, conn).status == "published"
            and ai_providers.matching_connection(row, conn),
            "Paid calls unavailable",
        )
    stamp = ai_providers.now()
    if conn.kind == "pc_qwen":
        conn.config_json = {k: v for k, v in conn.config_json.items() if k != "renewal"}
    if renew_daily:
        ai_orders.require(
            conn.kind == "pc_qwen"
            and row.model in pc_provider.MODELS
            and type(allow) is int
            and 1 <= allow <= 100,
            "Daily renewal requires a local Qwen listing",
        )
        conn.config_json = {
            **conn.config_json,
            "renewal": {
                "listing": str(row.id),
                "limit": allow,
                "day": stamp.date().isoformat(),
                "at": stamp.isoformat(),
                "price": str(row.price_eur),
            },
        }
    row.paid_consent_at = stamp if allow else None
    row.calls_left = int(allow)
    await session.flush()
    return ai_providers.view(row, conn)


def buyer_view(order, quote):
    answer = (
        unseal(order.result_box, f"answer:{quote.buyer_id}:{quote.id}")
        if order.result_box
        else None
    )
    route = order.routing or {}
    bundle = route.get("bundle") or {}
    receipt = None
    if bundle.get("recipe") or bundle.get("nodes"):
        node = next(
            (x["id"] for x in bundle["nodes"] if x["owner"] == bundle.get("winner")),
            None,
        )
        shares = route.get("allocations")
        receipt = {
            "recipe_id": bundle.get("recipe"),
            "operation": bundle.get("operation"),
            "node_id": node,
            "attempts": len(bundle["attempts"]),
            "ai_acp": quote.terms["estimate"]["charge_acp"],
            "author_acp": Decimal(bundle["author_units"]).scaleb(-2),
            "compute_acp": Decimal(bundle["units"]).scaleb(-2),
            "fee_acp": Decimal(sum(x["platform_fee"] for x in shares)).scaleb(-2)
            if shares and order.status == "paid"
            else None,
        }
    return BuyerOrder(
        bundle=receipt,
        mode=route.get("mode", "sequential"),
        **OrderView.model_validate(order).model_dump(),
        answer=answer,
        answer_sha256=hashlib.sha256(answer.encode("utf-8")).hexdigest() if answer is not None else None,
        model=" → ".join(
            route["offers"][route["executed"][i]]["model"]
            if i < len(route.get("executed", []))
            else step["model"]
            for i, step in enumerate(route["steps"])
        )
        if order.routing
        else quote.terms["offers"][0]["model"],
        executed_offers=route.get("executed", []),
        step_receipts=step_receipts(route),
        receipt=next(
            (h["receipt"] for h in order.history if h["action"] == "delivered"), None
        ),
    )


async def inbox(session, buyer, offset, limit):
    rows = await session.execute(
        select(AIModelOrder, AIModelQuote)
        .join(AIModelQuote)
        .where(AIModelQuote.buyer_id == str(buyer))
        .order_by(AIModelOrder.created_at.desc(), AIModelOrder.quote_id)
        .offset(offset)
        .limit(limit)
    )
    return [buyer_view(order, quote) for order, quote in rows]


async def invoke(secret, model, prompt, *, kind="anthropic"):
    if isinstance(secret, pc_provider.Worker):
        from app.db.session import SessionLocal
        from app.services.compute_model_pool import direct_host_available, run_prompt

        async with SessionLocal.begin() as session:
            host_ok = await direct_host_available(session, secret, model)
        if host_ok:
            text = await pc_provider.generate(secret, model, prompt)
            if text:
                return text
        async with SessionLocal.begin() as session:
            return await run_prompt(session, model, prompt, optional=True)
    try:
        text, payload = await asyncio.wait_for(
            call_hosted(
                kind, secret, model, prompt, max_tokens=512, timeout=25
            ),
            timeout=28,
        )
        if (
            not hosted_complete(kind, payload)
            or not text.strip()
            or len(text) > 12000
            or "\x00" in text
        ):
            return None
        return text.strip()
    except (
        httpx.HTTPError,
        TimeoutError,
        ValueError,
        RuntimeError,
        TypeError,
        AttributeError,
        KeyError,
    ):
        # Never log provider errors containing credentials or user input.
        return None


async def execute(buyer, key, body):
    if not body.confirm_external_review_48h or not get_settings().ff_ai_paid_calls:
        raise HTTPException(403, "External execution disabled or unconfirmed")
    async with SessionLocal.begin() as session:
        quote, previous = await ai_orders.locked(session, key, buyer)
        terms = quote.terms
        ai_orders.require(
            terms["request"]["offer_ids"] == [str(body.offer_id)]
            and terms["request"]["rows"] == 1,
            "Select one offer and one request",
        )
        ai_orders.require(previous is None, "Already submitted. Check orders.")
        prompt = await attach(session, buyer, body.compute_order_id, body.prompt)
        offer = terms["offers"][0]
        pair = (
            await session.execute(
                ai_providers.owned(offer["seller"])
                .where(AIProviderListing.id == str(body.offer_id))
                .with_for_update()
            )
        ).one_or_none()
        ai_orders.require(pair is not None, "Offer unavailable")
        listing, connection = pair
        stamp = listing.paid_consent_at
        ai_orders.require(
            stamp
            and listing.calls_left > 0
            and stamp > ai_providers.now() - timedelta(hours=24)
            and default_model(connection.kind, connection.config_json)
            == listing.model,
            "Consent required",
        )
        secret = pc_provider.credential(connection)
        ai_orders.require(
            (isinstance(secret, pc_provider.Worker) or secret.strip()),
            "Credential unavailable",
        )
        order = await ai_orders.reserve(
            session,
            key,
            buyer,
            confirmed_acp=body.confirmed_acp,
            criteria="One complete text response, buyer review within 48 hours",
            subjective=True,
            authorized_offers={body.offer_id},
        )
        from app.services.offer_renewal import reset_day

        reset_day(listing, connection, ai_providers.now())
        listing.calls_left -= 1
        if not listing.calls_left:
            listing.paid_consent_at = None
        order.history = [
            {
                **order.history[0],
                "compute_order_id": str(body.compute_order_id)
                if body.compute_order_id
                else None,
                "seller_consent_at": stamp.isoformat(),
                "external_review_48h": True,
            }
        ]
        model = listing.model
        kind = connection.kind
    text = await invoke(secret, model, prompt, kind=kind)
    async with SessionLocal.begin() as session:
        quote, order = await ai_orders.existing(session, key, buyer)
        if order.status == "reserved":
            notification = None
            if text and order.due_at > ai_providers.now():
                order.result_box = seal(text, f"answer:{quote.buyer_id}:{quote.id}")
                notification = await ai_orders.notify_buyer(session, quote, "review")
                await session.flush()
            order = await ai_orders.deliver(
                session,
                key,
                receipt=uuid4(),
                verified_calls=int(bool(text)),
                notified=notification is not None,
            )
        return buyer_view(order, quote)
