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
from app.services import compute_catalog as catalog
from app.services import compute_trials, ledger
from app.services.ai_orders import require, spendable
from app.services.compute_pilot import word_counts
from app.services.compute_queue import now
from app.services.eur_pricing import eur_to_acp
from app.services.marketplace_quote import QuoteLine, allocate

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


async def offer(s, user, key, price, operation="count"):
    node = await s.scalar(
        select(Node)
        .where(Node.id == str(key), Node.owner_id == str(user), Node.enabled)
        .with_for_update()
    )
    if not node:
        raise HTTPException(404, "Node unavailable")
    if price is not None:
        require(
            get_settings().ff_compute_orders and current(node),
            "Fresh isolated benchmark required",
        )
        require(
            operation == "count" or node.metrics.get("catalog_v2"),
            "Upgrade the node agent",
        )
        node.benchmark = {**node.benchmark, "operation": operation}
    node.price_eur = price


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


async def match(s, user, max_eur, operation="count", policy="balanced"):
    if not get_settings().ff_compute_orders:
        return None
    rows = await s.scalars(
        select(Node).where(
            Node.enabled,
            Node.owner_id != str(user),
            Node.price_eur <= max_eur,
            Node.seen_at > now() - timedelta(seconds=90),
            idle(),
        )
    )
    candidates = [
        n
        for n in rows
        if ready(n)
        and n.benchmark.get("operation", "count") == operation
        and (operation == "count" or n.metrics.get("catalog_v2"))
    ]
    if not candidates:
        return None
    scores = await catalog.ratings(s, [x.id for x in candidates])

    def priority(x):
        score = catalog.reliability(scores.get(str(x.id), (0, 0)))
        if policy == "price":
            return (x.price_eur, -score)
        if policy == "reliability":
            return (-score, x.price_eur)
        return (x.price_eur / score, x.price_eur)

    n = min(
        candidates,
        key=lambda x: (
            priority(x),
            x.benchmark["latency_ms"],
            x.metrics["cpu_percent"],
            str(x.id),
        ),
    )
    return {
        **catalog.summary(scores, n),
        "node_id": n.id,
        "price_eur": n.price_eur,
        "charge_acp": eur_to_acp(n.price_eur),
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
        metadata={"compute_order_id": str(order.id), "stage": stage},
    )


async def history(s, user):
    rows = await s.scalars(
        select(Order)
        .where(Order.buyer_id == str(user))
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
    counts = catalog.evaluate(body.operation, body.public_text)
    if not counts or len(counts) > 32 or "\x00" in body.public_text:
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
        require(old.operation == body.operation, "Operation mismatch")
        return old
    require(
        node
        and ready(node)
        and node.price_eur
        and node.benchmark.get("operation", "count") == body.operation
        and (body.operation == "count" or node.metrics.get("catalog_v2"))
        and str(node.owner_id) != str(user)
        and eur_to_acp(node.price_eur) == body.confirmed_acp,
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
                "gross": share.charge,
                "net": share.payout,
                "fee": share.platform_fee,
                "price_eur": str(node.price_eur),
                "fingerprint": fingerprint,
            },
        )
        .on_conflict_do_nothing()
        .returning(Order)
    )
    require(order, "Request ID conflict")
    node.price_eur = None
    await transfer(
        s, order, account, "compute_order", order.id, share.charge, "reserve"
    )
    return order


async def finish(s, order, counts=None):
    account, balance = await spendable(s, "compute_order", order.id)
    terms = order.terms
    require(
        terms["gross"] == terms["fee"] + terms["net"] == balance * 100,
        "Escrow mismatch",
    )
    if counts is not None and counts == catalog.evaluate(
        order.operation, order.payload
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
            .where(Order.status.in_(ACTIVE), Order.deadline <= now())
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
                or (order.operation != "count" and not node.metrics.get("catalog_v2"))
            ):
                await finish(s, order)
                return None
            order.status = "running"
            order.lease_id = str(uuid4())
            order.deadline = min(order.deadline, stamp + timedelta(seconds=60))
            return {
                "kind": order.operation,
                "id": order.id,
                "lease_id": order.lease_id,
                "lease_until": order.deadline,
                "text": order.payload,
            }
        return None
    if current(node):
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
        passed = proof["counts"] == body.counts
        elapsed = max(
            1,
            int(
                (stamp - datetime.fromisoformat(proof["start"])).total_seconds() * 1000
            ),
        )
        node.benchmark = (
            {
                "cores": proof["cores"],
                "ram": proof["ram"],
                "gpus": proof["gpus"],
                "latency_ms": elapsed,
                "until": (stamp + timedelta(hours=1)).isoformat(),
            }
            if passed
            else None
        )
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
        trial = await compute_trials.submit(s, node, key, body)
        require(trial, "Unknown assignment")
        return trial
    if order.status == "running":
        await finish(s, order, body.counts if order.deadline > stamp else None)
    return {"status": order.status}
