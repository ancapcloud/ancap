"""Fixed-operation marketplace. Never send private Workflow data to compute nodes."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    AIModelOrder,
    AIModelQuote,
    ComputeJob,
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
from app.services.ai_orders import require, spendable
from app.services.compute_pilot import word_counts
from app.services.compute_queue import now
from app.services.eur_pricing import eur_to_acp
from app.services.marketplace_quote import QuoteLine, allocate
from app.services.workflow_ops_support import unseal

ACTIVE = ("queued", "running")


def current(node):
    proof = node.benchmark or {}
    return bool(
        proof.get("latency_ms")
        and datetime.fromisoformat(proof["until"]) > now()
        and node.enabled
        and node.seen_at
        and node.seen_at > now() - timedelta(seconds=90)
        and proof["cores"] == node.metrics["cpu_count"]
        and proof["ram"] == node.metrics["ram_total_mb"]
        and proof["gpus"] == node.metrics.get("gpu_count")
    )


def ready(node):
    return (
        current(node)
        and node.metrics["cpu_percent"] < 90
        and node.metrics["ram_total_mb"] - node.metrics["ram_used_mb"] >= 128
    )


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
        require(
            operation not in LOCAL or device(node, operation), "Local model unavailable"
        )
        node.benchmark = {
            **node.benchmark,
            "operation": operation,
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


LOCAL = ("qwen", "coder")


def device(node, operation="qwen"):
    metrics = node.metrics
    if not metrics.get(operation):
        return None
    if (
        metrics.get("gpu_count")
        and (
            metrics.get("gpu_percent")
            if metrics.get("gpu_percent") is not None
            else 100
        )
        < 85
    ):
        return "gpu"
    if metrics["cpu_percent"] < 70 and metrics["ram_total_mb"] - metrics[
        "ram_used_mb"
    ] >= (6144 if operation == "coder" else 3072):
        return "cpu"
    return None


def price_for(node):
    ceiling = node.price_eur
    floor = (node.benchmark or {}).get("floor")
    if not ceiling or not floor:
        return ceiling
    op = node.benchmark["operation"]
    gpu = op in LOCAL and device(node, op) == "gpu"
    usage = node.metrics["gpu_percent" if gpu else "cpu_percent"]
    fraction = min(Decimal(1), Decimal(str(usage)) / 80)
    return (Decimal(floor) + (ceiling - Decimal(floor)) * fraction).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def idle():
    return (
        ~compute_trials.active(Node.id)
        & ~select(Order.id)
        .where(Order.node_id == Node.id, Order.status.in_(ACTIVE))
        .exists()
        & ~select(ComputeJob.id)
        .where(
            ComputeJob.node_id == Node.id,
            ComputeJob.status == "running",
            ComputeJob.lease_until > now(),
        )
        .exists()
    )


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
):
    if not get_settings().ff_compute_orders:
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
        and n.metrics["cpu_count"] >= min_threads
        and n.metrics["ram_total_mb"] - n.metrics["ram_used_mb"] >= min_ram_mb
        and (not gpu_only or (operation in LOCAL and device(n, operation) == "gpu"))
        and price_for(n) <= max_eur
        and (not bundle or n.benchmark.get("allow_bundle"))
        and (operation not in LOCAL or device(n, operation))
        and n.benchmark.get("operation", "count") == operation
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
        "device": device(n, operation) if operation in LOCAL else "cpu",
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
            old.workflow_id == source and old.operation == body.operation,
            "Operation mismatch",
        )
        return old
    require(
        node
        and ready(node)
        and (not local or device(node, body.operation))
        and node.price_eur
        and node.benchmark.get("operation", "count") == body.operation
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
    order = await s.scalar(
        insert(Order)
        .values(
            id=str(body.request_id),
            buyer_id=str(user),
            node_id=node.id,
            owner_id=node.owner_id,
            status="queued",
            deadline=now() + timedelta(minutes=3),
            payload=body.public_text,
            terms={
                "operation": body.operation,
                "workflow_id": source,
                "device": device(node, body.operation) if local else None,
                "gross": share.charge,
                "net": share.payout,
                "fee": share.platform_fee,
                "price_eur": str(price_for(node)),
                "fingerprint": fingerprint,
            },
        )
        .on_conflict_do_nothing()
        .returning(Order)
    )
    require(order, "Request ID conflict")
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


async def sweep(s):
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
                await finish(s, order)
        except Exception:
            logging.getLogger(__name__).exception("Compute refund failed")


async def work(s, node):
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
            await finish(s, order)
        elif order.status == "queued":
            if (
                not get_settings().ff_compute_orders
                or not current(node)
                or (order.operation in LOCAL and not device(node, order.operation))
                or (order.operation != "count" and not node.metrics.get("catalog_v2"))
            ):
                await finish(s, order)
                return None
            if order.operation in LOCAL:
                order.terms = {**order.terms, "device": device(node, order.operation)}
            order.status = "running"
            order.lease_id = str(uuid4())
            order.deadline = min(
                order.deadline,
                stamp + timedelta(seconds=120 if order.operation in LOCAL else 60),
            )
            return {
                "kind": order.operation,
                "device": order.device,
                "id": order.id,
                "lease_id": order.lease_id,
                "lease_until": order.deadline,
                "text": order.payload,
            }
        return None
    if current(node):
        renew(node, stamp)
        if node.metrics.get("ai_trial"):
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
                "cores": proof["cores"],
                "ram": proof["ram"],
                "gpus": proof["gpus"],
                "latency_ms": elapsed,
                "until": (stamp + timedelta(hours=1)).isoformat(),
            }
            if passed
            else ({"renewal": proof["renewal"]} if proof.get("renewal") else None)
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
            await finish(s, order, body.counts if order.deadline > stamp else None)
    return {"status": order.status}
