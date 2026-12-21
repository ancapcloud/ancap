"""Sequential, parallel and synthesis workflows. Only a verified step earns its fixed quoted share."""

import asyncio
import hashlib
import json
import logging
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from datetime import timedelta
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from fastapi import HTTPException
from sqlalchemy import select

from app.config import get_settings
from app.db.models import AIModelOrder
from app.db.models import AIProviderListing as Listing
from app.db.models import WorkflowConnection as Connection
from app.db.session import SessionLocal
from app.services import (
    ai_execution,
    ai_orders,
    ai_providers,
    pc_provider,
    workflow_bundle,
)
from app.services.ai_orders import require
from app.services.compute_catalog import attach
from app.services.marketplace_quote import QuoteLine, allocate
from app.services.workflow_ops_support import seal, unseal


def eligible(row, conn):
    return (
        row.status == "published"
        and row.checked_at
        and row.checked_at + ai_providers.TTL > ai_providers.now()
        and row.calls_left > 0
        and row.paid_consent_at
        and conn.kind in ("anthropic", "pc_qwen")
        and conn.config_json.get("model", "claude-sonnet-4-6") == row.model
    )


async def start(buyer, key, body):
    if not get_settings().ff_ai_paid_calls or not body.confirm_external_review_48h:
        raise HTTPException(403, "External workflow disabled or unconfirmed")
    async with SessionLocal.begin() as s:
        return await enqueue(s, buyer, key, body)


async def enqueue(s, buyer, key, body, subscription=None):
    require(
        get_settings().ff_ai_paid_calls and body.confirm_external_review_48h,
        "Paid execution disabled",
    )
    quote, previous = await ai_orders.locked(s, key, buyer)
    require(previous is None, "Already submitted")
    require(
        body.mode != "synthesis" or len(body.steps) >= 3,
        "Synthesis needs two inputs and one final step",
    )
    ids = [str(step.offer_id) for step in body.steps]
    request = quote.terms["request"]
    require(
        ids == request["offer_ids"] and request["rows"] == 1,
        "Steps differ from quote",
    )
    allowed = set(ids) | {str(x.fallback_id) for x in body.steps if x.fallback_id}
    rows = await s.execute(
        select(Listing, Connection)
        .join(Connection)
        .where(Listing.id.in_(allowed))
        .order_by(Listing.id)
        .with_for_update()
    )
    offers = {}
    for listing, conn in rows:
        require(
            eligible(listing, conn) and str(conn.owner_user_id) != str(buyer),
            "Offer unavailable",
        )
        offers[str(listing.id)] = {
            "seller": str(conn.owner_user_id),
            "local_qwen": conn.kind == "pc_qwen",
            "model": listing.model,
            "price": str(listing.price_eur),
            "units": int(ai_providers.eur_to_acp(listing.price_eur) * 100),
            "grant": listing.paid_consent_at.isoformat(),
            "limit": listing.calls_left,
        }
    require(set(offers) == allowed, "Unknown offer")
    for oid, n in Counter(ids).items():
        require(offers[oid]["limit"] >= n, "Insufficient primary call limit")
    steps = []
    pair = None
    if body.recipe_id and any(step.fallback_id for step in body.steps):
        from app.db.models import WorkflowRecipe
        from app.services.workflow_market import policy

        recipe = await s.get(WorkflowRecipe, str(body.recipe_id))
        pair = policy(recipe) if recipe else None
    for step in body.steps:
        oid = str(step.offer_id)
        choices = [oid]
        if step.fallback_id:
            alt = str(step.fallback_id)
            require(
                offers[oid]["seller"] != offers[alt]["seller"]
                and offers[alt]["price"] == offers[oid]["price"]
                and (
                    offers[alt]["model"] == offers[oid]["model"]
                    or (
                        pair
                        and pair["primary"] == oid
                        and pair["reserve"] == alt
                        and offers[alt]["local_qwen"]
                        and offers[oid]["local_qwen"]
                        and offers[oid]["model"] == pc_provider.MODEL
                        and offers[alt]["model"] == pc_provider.CPU_MODEL
                    )
                ),
                "Backup must match model and price with a different seller",
            )
            choices.append(alt)
        steps.append(
            {
                "choices": choices,
                "model": offers[oid]["model"],
                "models": {choice: offers[choice]["model"] for choice in choices},
            }
        )
    instructions = [step.instruction for step in body.steps]
    if body.input_text is not None:
        require(
            body.input_text.strip()
            and chr(0) not in body.input_text
            and body.recipe_id
            and not body.compute_order_id
            and not subscription,
            "Invalid custom input",
        )
        require("{{input}}" in instructions[0], "This recipe does not accept input")
        instructions[0] = instructions[0].replace(
            "{{input}}", body.input_text.strip(), 1
        )
        require(len(instructions[0]) <= 2000, "Input too long")
    else:
        require("{{input}}" not in instructions[0], "Workflow input required")
    instructions[0] = await attach(s, buyer, body.compute_order_id, instructions[0])
    bundle, parties = await workflow_bundle.prepare(s, buyer, body)
    order = await ai_orders.reserve(
        s,
        key,
        buyer,
        confirmed_acp=body.confirmed_acp,
        extra_units=bundle["units"] + bundle["author_units"],
        criteria="Complete text at each step. Final answer subject to 48-hour buyer review.",
        subjective=True,
        authorized_offers={step.offer_id for step in body.steps},
    )
    identity = [
        str(buyer),
        body.mode,
        [step.model_dump(mode="json") for step in body.steps],
        body.compute.operation if body.compute else None,
    ]
    order.routing = {
        "mode": body.mode,
        "workflow_key": str(body.recipe_id)
        if body.recipe_id
        else hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest(),
        "compute_order_id": str(body.compute_order_id)
        if body.compute_order_id
        else None,
        "steps": steps,
        "offers": offers,
        "bundle": bundle,
        "buyer": str(buyer),
        "subscription": str(subscription) if subscription else None,
        "sellers": sorted(parties | {v["seller"] for v in offers.values()}),
        "attempts": [],
        "executed": [],
        "payload": seal(
            json.dumps([instructions, None]),
            f"queue:{order.quote_id}",
        ),
    }
    order.ready_at = ai_providers.now()
    return ai_execution.buyer_view(order, quote)


async def claim(key, index, oid, lease):
    async with SessionLocal.begin() as s:
        _, order = await ai_orders.existing(s, key)
        route = order.routing
        if (
            route.get("lease") != lease
            or any(a["step"] == index and a["offer"] == oid for a in route["attempts"])
            or not get_settings().ff_ai_paid_calls
            or order.status != "reserved"
            or order.due_at <= ai_providers.now()
        ):
            return None
        require(oid in route["steps"][index]["choices"], "Unapproved provider")
        spec = route["offers"][oid]
        pair = (
            await s.execute(
                ai_providers.owned(spec["seller"])
                .where(Listing.id == oid)
                .with_for_update()
            )
        ).one_or_none()
        if not pair:
            return None
        row, conn = pair
        if not (
            eligible(row, conn)
            and spec["grant"] == row.paid_consent_at.isoformat()
            and spec["price"] == str(row.price_eur)
            and spec["model"] == row.model
        ):
            return None
        try:
            secret = pc_provider.credential(conn)
        except (InvalidTag, ValueError, TypeError):
            return None
        if not (isinstance(secret, pc_provider.Worker) or secret.strip()):
            return None
        from app.services.offer_renewal import reset_day

        reset_day(row, conn, ai_providers.now())
        row.calls_left -= 1
        order.ready_at = ai_providers.now() + timedelta(seconds=90)
        if not row.calls_left:
            row.paid_consent_at = None
        order.routing = {
            **route,
            "attempts": [
                *route["attempts"],
                {"step": index, "offer": oid, "at": ai_providers.now().isoformat()},
            ],
        }
        return secret


async def drain(limit=5):
    from app.services.workflow_market import schedule_due

    await schedule_due(limit)
    async with SessionLocal() as s:
        keys = list(
            await s.scalars(
                select(AIModelOrder.quote_id)
                .where(
                    AIModelOrder.ready_at <= ai_providers.now(),
                    AIModelOrder.status == "reserved",
                    AIModelOrder.due_at > ai_providers.now(),
                )
                .order_by(AIModelOrder.ready_at)
                .limit(limit)
            )
        )
    for key in keys:
        try:
            await run(key)
        except Exception:
            logging.getLogger(__name__).exception(
                "Workflow recovery failed for %s", key
            )


async def parallel_steps(key, lease, steps, instructions, mode, cached, context):
    async def branch(i, prompt):
        label = f"{context}:{i}"
        if str(i) in cached:
            item = cached[str(i)]
            return item["offer"], unseal(item["answer"], label)
        if len(prompt) > 2000:
            return None
        for oid in steps[i]["choices"]:
            secret = await claim(key, i, oid, lease)
            if not secret:
                continue
            answer = await ai_execution.invoke(
                secret, steps[i].get("models", {}).get(oid, steps[i]["model"]), prompt
            )
            if not answer:
                continue
            async with SessionLocal.begin() as s:
                _, order = await ai_orders.existing(s, key)
                route = order.routing
                if order.status != "reserved" or route.get("lease") != lease:
                    return None
                order.routing = {
                    **route,
                    "branches": {
                        **route.get("branches", {}),
                        str(i): {"offer": oid, "answer": seal(answer, label)},
                    },
                }
            return oid, answer
        return None

    width = len(steps) - int(mode == "synthesis")
    results = await asyncio.gather(
        *(branch(i, instructions[i]) for i in range(width)), return_exceptions=True
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    if not all(results):
        return [], None
    executed = [r[0] for r in results]
    text = "\n\n".join(f"[{i}] {r[1]}" for i, r in enumerate(results, 1))
    if mode == "synthesis":
        final = await branch(width, instructions[-1] + "\n\n" + text)
        if not final:
            return executed, None
        executed.append(final[0])
        text = final[1]
    return executed, text


async def run(key):
    lease = str(uuid4())
    async with SessionLocal.begin() as s:
        _, order = await ai_orders.existing(s, key)
        now = ai_providers.now()
        if (
            order.status != "reserved"
            or not order.ready_at
            or order.ready_at > now
            or order.due_at <= now
        ):
            return
        steps = order.routing["steps"]
        order.routing = {**order.routing, "lease": lease}
        order.ready_at = now + timedelta(seconds=90)
        executed = list(order.routing["executed"])
        context = f"queue:{order.quote_id}"
        instructions, text = json.loads(unseal(order.routing["payload"], context))
        mode = order.routing.get("mode", "sequential")
        cached = order.routing.get("branches", {})
    if mode != "sequential":
        executed, text = await parallel_steps(
            key, lease, steps, instructions, mode, cached, context
        )
    for i in range(len(executed), len(steps) if mode == "sequential" else 0):
        step = steps[i]
        prompt = instructions[i]
        if i:
            # Never silently truncate a previous answer or exceed the consented input size.
            prompt += "\n\n" + text
        text = None
        if len(prompt) > 2000:
            break
        for oid in step["choices"]:
            secret = await claim(key, i, oid, lease)
            if secret:
                text = await ai_execution.invoke(
                    secret, step.get("models", {}).get(oid, step["model"]), prompt
                )
                if text:
                    executed.append(oid)
                    break
        if not text:
            break
        async with SessionLocal.begin() as s:
            _, order = await ai_orders.existing(s, key)
            if order.status != "reserved" or order.routing.get("lease") != lease:
                return
            order.routing = {
                **order.routing,
                "executed": list(executed),
                "payload": seal(json.dumps([instructions, text]), context),
            }
            order.ready_at = ai_providers.now() + timedelta(seconds=90)
    async with SessionLocal.begin() as s:
        quote, order = await ai_orders.existing(s, key)
        if order.status != "reserved" or order.routing.get("lease") != lease:
            return
        route = order.routing
        bundle = deepcopy(route.get("bundle", {}))
        if bundle.get("nodes") and text and len(executed) == len(steps):
            pending, text = await workflow_bundle.advance(s, order, bundle, text)
            route = {**route, "bundle": bundle}
            if pending:
                order.routing = route
                order.ready_at = ai_providers.now() + timedelta(seconds=5)
                return
        allocations = []
        notification = None
        if text and len(executed) == len(steps) and order.due_at > ai_providers.now():
            amounts = Counter()
            for oid in executed:
                offer = route["offers"][oid]
                amounts[offer["seller"]] += offer["units"]
            lines = [
                QuoteLine(uid, "ai", amount) for uid, amount in amounts.items()
            ] + workflow_bundle.extra_lines(bundle)
            allocations = [
                {**asdict(a), "service": line.service}
                for a, line in zip(allocate(lines), lines, strict=True)
            ]
            require(
                sum(a["charge"] for a in allocations) == order.charge_acp * 100,
                "Allocation mismatch",
            )
            order.result_box = seal(text, f"answer:{quote.buyer_id}:{quote.id}")
            notification = await ai_orders.notify_buyer(s, quote, "review")
        order.routing = {**route, "executed": executed, "allocations": allocations}
        order.routing.pop("branches", None)
        order.routing.pop("payload")
        order.routing.pop("lease")
        order.ready_at = None
        await s.flush()
        await ai_orders.deliver(
            s,
            key,
            receipt=uuid4(),
            verified_calls=len(executed) if text else 0,
            notified=notification is not None,
        )
