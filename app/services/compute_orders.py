"""Fixed-operation marketplace. Never send private Workflow data to compute nodes."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    AIModelOrder,
    AIModelQuote,
)
from app.db.models import (
    ComputeNode as Node,
)
from app.db.models import (
    ComputeOrder as Order,
)
from app.db.models import (
    LedgerEventTypeEnum as Event,
)
from app.schemas.compute import Inference
from app.services import compute_catalog as catalog
from app.services import compute_trials, ledger
from app.services.ai_require import require
from app.services.ai_spendable import spendable
from app.services.compute_clock import now
from app.services.compute_models import canonical, known, same_model, valid_model_id
from app.services.compute_pilot import word_counts
from app.services.compute_status import (
    ACTIVE,
    LOCAL,
    current,
    device,
    idle,
    price_for,
    ready,
)
from app.services.eur_pricing import eur_to_acp
from app.services.marketplace_quote import QuoteLine, allocate
from app.services.workflow_ops_support import unseal

def consume(node):
    # Both standalone and bundled purchases hold the node row lock.
    node.price_eur = None
    policy = (node.benchmark or {}).get("renewal")
    if policy:
        day = now().date().isoformat()
        if day > policy["day"]:
            policy = {**policy, "day": day, "remaining": policy["limit"]}
        require(policy["remaining"] > 0, "Daily compute limit reached")
        node.benchmark = {
            **node.benchmark,
            "renewal": {**policy, "remaining": policy["remaining"] - 1},
        }


def renew(node, stamp):
    proof = node.benchmark or {}
    policy = proof.get("renewal")
    if not policy or not current(node) or not get_settings().ff_compute_orders:
        return
    day = stamp.date().isoformat()
    if day > policy["day"]:
        policy = {**policy, "day": day, "remaining": policy["limit"]}
    if not policy["remaining"] or not node.metrics.get("catalog_v2"):
        node.price_eur = None
        return
    if node.price_eur is not None and policy == proof["renewal"]:
        return
    node.benchmark = {
        **proof,
        "renewal": policy,
        "grant": policy["grant"],
        "operation": "stats",
        "floor": None,
        "allow_bundle": policy["bundle"],
    }
    node.price_eur = Decimal(policy["price"])


async def offer(
    s,
    user,
    key,
    price,
    operation="count",
    allow_bundle=False,
    floor=None,
    daily_limit=None,
    model=None,
):
    node = await s.scalar(
        select(Node)
        .where(Node.id == str(key), Node.owner_id == str(user), Node.enabled)
        .with_for_update()
    )
    if not node:
        raise HTTPException(404, "Node unavailable")
    require(
        floor is None or (price is not None and floor <= price),
        "Price floor exceeds ceiling",
    )
    if daily_limit is not None:
        require(
            type(daily_limit) is int
            and 1 <= daily_limit <= 50
            and price is not None
            and operation == "stats"
            and floor is None,
            "Daily limits require fixed-price statistics",
        )
    if node.benchmark:
        node.benchmark = {k: v for k, v in node.benchmark.items() if k != "renewal"}
    if price is not None:
        require(
            get_settings().ff_compute_orders and current(node),
            "Fresh isolated benchmark required",
        )
        require(
            operation == "count" or node.metrics.get("catalog_v2"),
            "Upgrade the node agent",
        )
        if operation == "local":
            require(valid_model_id(model or ""), "Choose a loaded local model")
            require(known(node.metrics, model), "Local model unavailable")
            model = canonical(node.metrics, model)
            from app.services.compute_internet_models import require_runnable

            await require_runnable(s, node, model)
            node.benchmark = {**(node.benchmark or {}), "model": model}
        require(
            operation not in LOCAL or device(node, operation), "Local model unavailable"
        )
        node.benchmark = {
            **node.benchmark,
            "operation": operation,
            "model": model if operation == "local" else None,
            "allow_bundle": allow_bundle,
            "floor": str(floor) if floor else None,
            "grant": str(uuid4()),
        }
    if daily_limit is not None:
        stamp = now()
        node.benchmark = {
            **node.benchmark,
            "renewal": {
                "limit": daily_limit,
                "remaining": daily_limit,
                "day": stamp.date().isoformat(),
                "at": stamp.isoformat(),
                "grant": node.benchmark["grant"],
                "price": str(price),
                "bundle": allow_bundle,
            },
        }
    node.price_eur = price


async def match(
    s,
    user,
    max_eur,
    operation="count",
    policy="balanced",
    bundle=False,
    min_threads=1,
    min_ram_mb=0,
    gpu_only=False,
    model=None,
):
    if not get_settings().ff_compute_orders:
        return None
    if operation == "local" and not model:
        return None
    from app.services.compute_health_reserve import is_reserved, optional_allowed

    if not await optional_allowed(s):
        return None
    rows = await s.scalars(
        select(Node).where(
            Node.enabled,
            Node.owner_id != str(user),
            Node.price_eur.is_not(None),
            Node.seen_at > now() - timedelta(seconds=90),
            idle(),
        )
    )
    candidates = [
        n
        for n in rows
        if ready(n)
        and not is_reserved(n)
        and n.metrics["cpu_count"] >= min_threads
        and n.metrics["ram_total_mb"] - n.metrics["ram_used_mb"] >= min_ram_mb
        and (not gpu_only or (operation in LOCAL and device(n, operation) == "gpu"))
        and price_for(n) <= max_eur
        and (not bundle or n.benchmark.get("allow_bundle"))
        and (operation not in LOCAL or device(n, operation))
        and n.benchmark.get("operation", "count") == operation
        and (operation != "local" or same_model(n.benchmark.get("model"), model))
        and (operation == "count" or n.metrics.get("catalog_v2"))
    ]
    if not candidates:
        return None
    scores = await catalog.ratings(s, [x.id for x in candidates])

    def priority(x):
        score = catalog.reliability(scores.get(str(x.id), (0, 0)))
        if policy == "price":
            return (price_for(x), -score)
        if policy == "reliability":
            return (-score, price_for(x))
        return (price_for(x) / score, price_for(x))

    n = min(
        candidates,
        key=lambda x: (
            priority(x),
            operation in LOCAL and device(x, operation) != "gpu",
            x.benchmark["latency_ms"],
            x.metrics["cpu_percent"],
            str(x.id),
        ),
    )
    return {
        **catalog.summary(scores, n),
        "device": device(n, operation, model) if operation in LOCAL else "cpu",
        "cpu_threads": n.metrics["cpu_count"],
        "free_ram_mb": n.metrics["ram_total_mb"] - n.metrics["ram_used_mb"],
        "backup_id": next(
            (
                x.id
                for x in sorted(candidates, key=priority)
                if (operation in LOCAL or (bundle and operation == "stats"))
                and x.owner_id != n.owner_id
                and price_for(x) == price_for(n)
            ),
            None,
        ),
        "node_id": n.id,
        "model": n.benchmark.get("model") if operation == "local" else None,
        "price_eur": price_for(n),
        "charge_acp": eur_to_acp(price_for(n)),
        "latency_ms": n.benchmark["latency_ms"],
    }


async def transfer(s, order, source, kind, owner, units, stage, event=Event.transfer):
    target = await ledger.get_or_create_account(s, kind, UUID(str(owner)))
    await ledger.append_event(
        s,
        event,
        "ACP",
        Decimal(units).scaleb(-2),
        src_account_id=source.id,
        dst_account_id=target.id,
        metadata={
            "compute_order_id": str(order.id),
            "stage": stage,
            "service": "compute",
        },
    )


async def history(s, user):
    rows = await s.scalars(
        select(Order)
        .where(Order.buyer_id == str(user), Order.terms["parent"].astext.is_(None))
        .order_by(Order.deadline.desc(), Order.id)
        .limit(20)
    )
    return {"enabled": get_settings().ff_compute_orders, "items": list(rows)}


async def read(s, user, key):
    order = await s.scalar(
        select(Order).where(Order.id == str(key), Order.buyer_id == str(user))
    )
    if not order:
        raise HTTPException(404, "Order not found")
    return order


async def buy(s, user, body):
    if not get_settings().ff_compute_orders or not body.consent_public:
        raise HTTPException(403, "Public data consent and compute trading required")
    local = body.operation in LOCAL
    source = str(body.workflow_id) if body.workflow_id else None
    if source:
        workflow = await s.scalar(
            select(AIModelOrder)
            .join(AIModelQuote, AIModelQuote.id == AIModelOrder.quote_id)
            .where(
                AIModelOrder.quote_id == source,
                AIModelQuote.buyer_id == str(user),
                AIModelOrder.status == "paid",
            )
        )
        require(
            local
            and workflow
            and workflow.routing
            and workflow.routing.get("steps")
            and workflow.result_box
            and unseal(workflow.result_box, f"answer:{user}:{source}").strip()
            == body.public_text,
            "Workflow answer unavailable or changed",
        )
    if "\x00" in body.public_text:
        raise HTTPException(422, "Invalid text")
    if body.operation == "local":
        require(body.model, "Choose a loaded local model")
    if not local:
        counts = catalog.evaluate(body.operation, body.public_text)
        if not counts or len(counts) > 32:
            raise HTTPException(422, "Use 1–32 distinct words")
    fingerprint = hashlib.sha256(body.public_text.encode()).hexdigest()
    node = await s.scalar(
        select(Node).where(Node.id == str(body.node_id)).with_for_update()
    )
    old = await s.get(Order, str(body.request_id))
    if old:
        require(
            str(old.buyer_id) == str(user)
            and str(old.node_id) == str(body.node_id)
            and old.terms["gross"] == body.confirmed_acp * 100
            and old.terms["fingerprint"] == fingerprint,
            "Request ID conflict",
        )
        require(
            old.workflow_id == source
            and old.operation == body.operation
            and (
                body.operation != "local" or same_model(old.model, body.model)
            ),
            "Operation mismatch",
        )
        return old
    from app.services.compute_health_reserve import may_take_optional

    require(
        node
        and ready(node)
        and await may_take_optional(s, node)
        and (not local or device(node, body.operation, body.model))
        and node.price_eur
        and node.benchmark.get("operation", "count") == body.operation
        and (
            body.operation != "local"
            or same_model(node.benchmark.get("model"), body.model)
        )
        and (body.operation == "count" or node.metrics.get("catalog_v2"))
        and str(node.owner_id) != str(user)
        and eur_to_acp(price_for(node)) == body.confirmed_acp,
        "Offer changed",
    )
    require(
        await s.scalar(select(Node.id).where(Node.id == node.id, idle())), "Node busy"
    )
    account, balance = await spendable(s, "user", user)
    if balance < body.confirmed_acp:
        raise HTTPException(402, "Insufficient ACP")
    (share,) = allocate(
        [QuoteLine(str(node.owner_id), "compute", int(body.confirmed_acp * 100))]
    )
    window = now() + timedelta(minutes=3)
    order = await s.scalar(
        insert(Order)
        .values(
            id=str(body.request_id),
            buyer_id=str(user),
            node_id=node.id,
            owner_id=node.owner_id,
            status="queued",
            deadline=window,
            payload=body.public_text,
            terms={
                "operation": body.operation,
                "model": node.benchmark.get("model")
                if body.operation == "local"
                else None,
                "source": next(
                    (
                        row.get("source")
                        for row in (node.metrics.get("models") or [])
                        if same_model(row.get("id"), body.model)
                    ),
                    None,
                )
                if body.operation == "local"
                else None,
                "workflow_id": source,
                "device": device(node, body.operation, body.model) if local else None,
                "gross": share.charge,
                "net": share.payout,
                "fee": share.platform_fee,
                "price_eur": str(price_for(node)),
                "fingerprint": fingerprint,
                "attempts": 1,
                "tried_nodes": [],
                "window": window.isoformat(),
            },
        )
        .on_conflict_do_nothing()
        .returning(Order)
    )
    require(order, "Request ID conflict")
    from app.services.compute_splice import yield_node

    await yield_node(s, node.id)
    from app.services.compute_owner import consume_job_slot

    require(consume_job_slot(node), "Node paused or over owner ceiling")
    consume(node)
    await transfer(
        s, order, account, "compute_order", order.id, share.charge, "reserve"
    )
    return order


async def accept(s, user, key):
    order = await s.scalar(
        select(Order)
        .where(
            Order.id == str(key),
            Order.buyer_id == str(user),
            Order.status.in_(("review", "paid")),
        )
        .with_for_update()
    )
    require(order and order.operation in LOCAL and order.answer, "No answer to accept")
    if order.status == "review":
        await finish(s, order, approved=order.deadline > now())
    return order


async def finish(s, order, counts=None, *, approved=False):
    if order.terms.get("parent"):
        if (
            order.operation == "stats"
            and counts is not None
            and counts == catalog.evaluate("stats", order.payload)
        ):
            order.counts = counts
            order.status = "submitted"
        else:
            order.status = "failed"
        order.payload = None
        await s.flush()
        return
    account, balance = await spendable(s, "compute_order", order.id)
    terms = order.terms
    require(
        terms["gross"] == terms["fee"] + terms["net"] == balance * 100,
        "Escrow mismatch",
    )
    if approved or (
        order.operation not in LOCAL
        and counts is not None
        and counts == catalog.evaluate(order.operation, order.payload)
    ):
        await transfer(
            s, order, account, "user", order.owner_id, terms["net"], "payout"
        )
        if terms["fee"]:
            await transfer(
                s,
                order,
                account,
                "system",
                PLATFORM_ACCOUNT_OWNER_ID,
                terms["fee"],
                "fee",
                Event.fee,
            )
        order.status = "paid"
        order.counts = counts
    else:
        await transfer(
            s,
            order,
            account,
            "user",
            order.buyer_id,
            terms["gross"],
            "refund",
            Event.refund,
        )
        order.status = "refunded"
    order.payload = None
    await s.flush()


async def _replacement(s, order, tried):
    from app.services.compute_dijkstra import choose
    from app.services.compute_result import MAX_ATTEMPTS

    if int(order.terms.get("attempts") or 1) >= MAX_ATTEMPTS:
        return None
    window = order.terms.get("window")
    limit = datetime.fromisoformat(window) if window else order.deadline
    if not order.payload or limit <= now():
        return None
    charge = Decimal(order.terms["gross"]).scaleb(-2)
    operation = order.operation
    model = order.model
    local = operation in LOCAL

    def fits(node):
        return (
            ready(node)
            and str(node.owner_id) != str(order.buyer_id)
            and node.price_eur
            and node.benchmark.get("operation", "count") == operation
            and (operation == "count" or node.metrics.get("catalog_v2"))
            and (not local or device(node, operation, model))
            and (operation != "local" or same_model(node.benchmark.get("model"), model))
            and eur_to_acp(price_for(node)) == charge
        )

    return await choose(
        s, optional=False, exclude=set(tried), require_ready=True, predicate=fits
    )


async def reroute(s, order, *, live: bool = True) -> bool:
    from app.services.compute_dijkstra import mark_assigned
    from app.services.compute_owner import consume_job_slot
    from app.services.compute_result import remember_failure, tried_of

    if not live:
        return False
    if order.terms.get("parent") or order.status not in ACTIVE:
        return False
    tried = remember_failure(order, order.node_id)
    winner = await _replacement(s, order, tried)
    if not winner:
        return False
    if not consume_job_slot(winner):
        return False
    from app.services.compute_splice import yield_node

    await yield_node(s, winner.id)
    (share,) = allocate(
        [QuoteLine(str(winner.owner_id), "compute", int(order.terms["gross"]))]
    )
    window = order.terms.get("window")
    order.node_id = winner.id
    order.owner_id = winner.owner_id
    order.status = "queued"
    order.lease_id = None
    order.counts = None
    if window:
        order.deadline = datetime.fromisoformat(window)
    order.terms = {
        **order.terms,
        "tried_nodes": tried_of(order),
        "attempts": int(order.terms.get("attempts") or 1) + 1,
        "net": share.payout,
        "fee": share.platform_fee,
        "model": winner.benchmark.get("model") if order.operation == "local" else None,
        "device": device(winner, order.operation, order.model)
        if order.operation in LOCAL
        else None,
    }
    consume(winner)
    mark_assigned(winner)
    await s.flush()
    return True


async def settle_or_reroute(s, order, counts=None, *, approved=False, live: bool = True):
    success = approved or (
        order.operation not in LOCAL
        and counts is not None
        and counts == catalog.evaluate(order.operation, order.payload)
    )
    if success or order.terms.get("parent") or order.status == "review":
        await finish(s, order, counts, approved=approved)
        return
    if await reroute(s, order, live=live):
        return
    await finish(s, order, counts, approved=approved)


async def sweep(s, *, live: bool = True):
    await compute_trials.expire(s)
    if await ledger.is_ledger_invariant_halted(s):
        return
    rows = list(
        await s.scalars(
            select(Order)
            .where(Order.status.in_((*ACTIVE, "review")), Order.deadline <= now())
            .order_by(Order.deadline)
            .limit(50)
            .with_for_update(skip_locked=True)
        )
    )
    for order in rows:
        try:
            async with s.begin_nested():
                if order.status == "review":
                    await finish(s, order)
                else:
                    await settle_or_reroute(s, order, live=live)
        except Exception:
            logging.getLogger(__name__).exception("Compute refund failed")


async def work(s, node, *, live: bool = True):
    stamp = now()
    require(
        node.seen_at and node.seen_at > stamp - timedelta(seconds=90),
        "Heartbeat required",
    )
    order = await s.scalar(
        select(Order)
        .where(Order.node_id == node.id, Order.status.in_(ACTIVE))
        .with_for_update()
    )
    if order:
        if order.deadline <= stamp:
            if live:
                await settle_or_reroute(s, order)
        elif order.status == "queued":
            from app.services.compute_owner import owner_allows_work

            if not live:
                return None
            if not owner_allows_work(node):
                return None
            if (
                not get_settings().ff_compute_orders
                or not current(node)
                or (
                    order.operation in LOCAL
                    and not device(node, order.operation, order.model)
                )
                or (order.operation != "count" and not node.metrics.get("catalog_v2"))
            ):
                await settle_or_reroute(s, order)
                return None
            if order.operation in LOCAL:
                order.terms = {
                    **order.terms,
                    "device": device(node, order.operation, order.model),
                }
            order.status = "running"
            order.lease_id = str(uuid4())
            order.deadline = min(
                order.deadline,
                stamp + timedelta(seconds=120 if order.operation in LOCAL else 60),
            )
            return {
                "kind": order.operation,
                "device": order.device,
                "model": order.model,
                "source": order.terms.get("source"),
                "id": order.id,
                "lease_id": order.lease_id,
                "lease_until": order.deadline,
                "text": order.payload,
            }
        return None
    if current(node):
        from app.services.compute_owner import accepts_new_jobs

        renew(node, stamp)
        if live and node.metrics.get("ai_trial") and accepts_new_jobs(node):
            from app.services.compute_health_reserve import may_take_optional
            from app.services.compute_trial_state import active

            assigned = await s.scalar(select(active(node.id)))
            if assigned or await may_take_optional(s, node):
                return await compute_trials.claim(s, node)
        return None
    previous = node.benchmark or {}
    if previous.get("challenge") and datetime.fromisoformat(previous["until"]) > stamp:
        return None
    words = [secrets.token_hex(4) for _ in range(24)]
    text = " ".join(secrets.choice(words) for _ in range(4096))
    key = str(uuid4())
    stamp = now()
    until = stamp + timedelta(seconds=30)
    node.price_eur = None
    node.benchmark = {
        **({"renewal": previous["renewal"]} if previous.get("renewal") else {}),
        **({"loads": previous["loads"]} if previous.get("loads") else {}),
        "challenge": key,
        "start": stamp.isoformat(),
        "until": until.isoformat(),
        "counts": word_counts(text),
        "cores": node.metrics["cpu_count"],
        "ram": node.metrics["ram_total_mb"],
        "gpus": node.metrics.get("gpu_count"),
    }
    return {
        "kind": "benchmark",
        "id": node.id,
        "lease_id": key,
        "lease_until": until,
        "text": text,
    }


async def prove(s, node, key, body):
    stamp = now()
    proof = node.benchmark or {}
    if str(key) == str(node.id) and proof.get("challenge") == str(body.lease_id):
        require(datetime.fromisoformat(proof["until"]) > stamp, "Benchmark expired")
        require(not isinstance(body, Inference), "Expected benchmark proof")
        passed = proof["counts"] == body.counts
        elapsed = max(
            1,
            int(
                (stamp - datetime.fromisoformat(proof["start"])).total_seconds() * 1000
            ),
        )
        node.benchmark = (
            {
                **({"renewal": proof["renewal"]} if proof.get("renewal") else {}),
                **({"loads": proof["loads"]} if proof.get("loads") else {}),
                "cores": proof["cores"],
                "ram": proof["ram"],
                "gpus": proof["gpus"],
                "latency_ms": elapsed,
                "until": (stamp + timedelta(hours=1)).isoformat(),
            }
            if passed
            else (
                {
                    **({"renewal": proof["renewal"]} if proof.get("renewal") else {}),
                    **({"loads": proof["loads"]} if proof.get("loads") else {}),
                }
                or None
            )
        )
        if passed:
            renew(node, stamp)
        return {"status": "verified" if passed else "failed"}
    order = await s.scalar(
        select(Order)
        .where(
            Order.id == str(key),
            Order.node_id == node.id,
            Order.lease_id == str(body.lease_id),
        )
        .with_for_update()
    )
    if not order:
        require(not isinstance(body, Inference), "Unknown assignment")
        trial = await compute_trials.submit(s, node, key, body)
        require(trial, "Unknown assignment")
        return trial
    if order.status == "running":
        if (
            order.operation in LOCAL
            and isinstance(body, Inference)
            and order.deadline > stamp
        ):
            require(
                body.device == order.device
                and body.answer.strip()
                and "\x00" not in body.answer,
                "Invalid inference",
            )
            order.terms = {**order.terms, "answer": body.answer.strip()}
            order.payload = None
            order.deadline = stamp + timedelta(hours=48)
            order.status = "submitted" if order.terms.get("parent") else "review"
        else:
            await settle_or_reroute(
                s, order, body.counts if order.deadline > stamp else None
            )
    return {"status": order.status}
