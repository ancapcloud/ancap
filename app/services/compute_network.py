"""Aggregate live capacity and personal paid demand without exposing node identities."""

from collections import Counter
from datetime import timedelta

from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import (
    AIModelOrder,
    AIModelQuote,
    ComputeNode,
    ComputeNodeConsent,
    ComputeOrder,
)
from app.schemas.compute import NODE_CONSENT_CLAUSES, NODE_TERMS_VERSION
from app.services import compute_orders as orders
from app.services.compute_health_reserve import TARGET
from app.services.compute_status import idle, ready


async def demand(s, user):
    key = func.coalesce(
        AIModelOrder.routing["workflow_key"].astext,
        AIModelOrder.routing["bundle"]["recipe"].astext,
    )
    runs = (
        select(
            AIModelQuote.buyer_id.label("buyer"),
            key.label("workflow"),
            AIModelOrder.charge_acp.label("charge"),
            func.row_number()
            .over(
                partition_by=(AIModelQuote.buyer_id, key),
                order_by=(AIModelOrder.created_at, AIModelOrder.quote_id),
            )
            .label("ordinal"),
        )
        .join(AIModelQuote, AIModelQuote.id == AIModelOrder.quote_id)
        .where(
            AIModelQuote.buyer_id == str(user) if user is not None else True,
            AIModelOrder.status == "paid",
            AIModelOrder.charge_acp > 0,
            AIModelOrder.routing["steps"].is_not(None),
        )
        .subquery()
    )
    repeat = (runs.c.workflow.is_not(None)) & (runs.c.ordinal > 1)
    paid, repeats, amount, workflows, unknown, buyers, returning = (
        await s.execute(
            select(
                func.count(),
                func.count().filter(repeat),
                func.sum(runs.c.charge).filter(repeat),
                func.count(func.distinct(runs.c.workflow)).filter(repeat),
                func.count().filter(runs.c.workflow.is_(None)),
                func.count(func.distinct(runs.c.buyer)),
                func.count(func.distinct(runs.c.buyer)).filter(repeat),
            ).select_from(runs)
        )
    ).one()
    if user is None:
        return {
            "paid": paid,
            "repeats": repeats,
            "repeat_acp": amount or 0,
            "buyers": buyers,
            "returning_buyers": returning,
            "unclassified": unknown,
        }
    return {
        "my_paid": paid,
        "my_repeats": repeats,
        "my_repeat_acp": amount or 0,
        "my_repeat_workflows": workflows,
        "my_unclassified": unknown,
    }


async def snapshot(s, user):
    rows = (
        await s.execute(
            select(ComputeNode, orders.idle().label("free")).where(
                ComputeNode.enabled,
                ComputeNode.seen_at > orders.now() - timedelta(seconds=90),
            )
        )
    ).all()
    from app.services.compute_health_reserve import is_reserved, refresh

    state = await refresh(s)
    idle = [n for n, free in rows if free and orders.ready(n)]
    offers = Counter()
    prices = {}
    remainder = (
        [n for n in idle if not is_reserved(n)]
        if state["status"] == "sufficient"
        else []
    )
    for n in remainder:
        op = n.benchmark.get("operation", "count")
        label = op
        if op == "local" and n.benchmark.get("model"):
            label = "local:" + n.benchmark["model"]
        if not (
            get_settings().ff_compute_orders
            and n.price_eur
            and str(n.owner_id) != str(user)
        ):
            continue
        if op != "count" and not n.metrics.get("catalog_v2"):
            continue
        if op in orders.LOCAL and not orders.device(n, op):
            continue
        op = label
        price = orders.price_for(n)
        offers[op] += 1
        prices[op] = min(price, prices.get(op, price))
    jobs = dict(
        (
            await s.execute(
                select(ComputeOrder.status, func.count())
                .where(
                    ComputeOrder.status.in_(orders.ACTIVE),
                    ComputeOrder.deadline > orders.now(),
                )
                .group_by(ComputeOrder.status)
            )
        ).all()
    )
    return dict(
        online=len(rows),
        idle=len(idle),
        cpu_threads=sum(n.metrics["cpu_count"] for n in idle),
        gpus=sum(
            n.metrics.get("gpu_count") or 0
            for n in idle
            if n.metrics.get("gpu_percent") is not None
            and n.metrics["gpu_percent"] < 85
        ),
        free_ram_mb=sum(
            n.metrics["ram_total_mb"] - n.metrics["ram_used_mb"] for n in idle
        ),
        queued=jobs.get("queued", 0),
        running=jobs.get("running", 0),
        offers=offers,
        min_eur=prices,
        **await demand(s, user),
    )


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _measured_capacity(node):
    metrics = node.metrics if isinstance(node.metrics, dict) else {}
    cpu_count = _int(metrics.get("cpu_count"))
    ram_total = _int(metrics.get("ram_total_mb"))
    ram_used = _int(metrics.get("ram_used_mb"))
    if cpu_count is None or cpu_count < 1:
        return None
    if ram_total is None or ram_total <= 0:
        return None
    if ram_used is None or ram_used < 0 or ram_used > ram_total:
        return None
    gpu_count = _int(metrics.get("gpu_count")) or 0
    gpu_percent = metrics.get("gpu_percent")
    gpus = 0
    if (
        gpu_count
        and isinstance(gpu_percent, (int, float))
        and not isinstance(gpu_percent, bool)
        and gpu_percent < 85
    ):
        gpus = gpu_count
    models = []
    for row in metrics.get("models") or []:
        if not isinstance(row, dict):
            continue
        label = str(row.get("id") or row.get("name") or "").strip()
        if label:
            models.append(label[:128])
    if metrics.get("qwen") is True:
        models.append("qwen")
    if metrics.get("coder") is True:
        models.append("coder")
    return {
        "cpu_threads": cpu_count,
        "free_ram_mb": ram_total - ram_used,
        "gpus": gpus,
        "models": models,
    }


def _opted_in_filters():
    return (
        ComputeNode.enabled,
        ComputeNode.paused.is_(False),
        ComputeNode.seen_at > orders.now() - timedelta(seconds=90),
        ComputeNodeConsent.withdrawn_at.is_(None),
        ComputeNodeConsent.terms_version == NODE_TERMS_VERSION,
        *[getattr(ComputeNodeConsent, clause).is_(True) for clause in NODE_CONSENT_CLAUSES],
    )


async def public_snapshot(s):
    """Public homepage summary from measured joined opted-in nodes only."""
    rows = (
        await s.execute(
            select(ComputeNode, idle().label("free"))
            .join(
                ComputeNodeConsent,
                ComputeNodeConsent.owner_id == ComputeNode.owner_id,
            )
            .where(*_opted_in_filters())
        )
    ).all()
    online_nodes = [node for node, _free in rows]
    idle_ready = [
        node for node, free in rows if free and ready(node) and _measured_capacity(node)
    ]
    models = []
    seen = set()
    cpu_threads = 0
    gpus = 0
    free_ram_mb = 0
    for node in idle_ready:
        measured = _measured_capacity(node)
        cpu_threads += measured["cpu_threads"]
        gpus += measured["gpus"]
        free_ram_mb += measured["free_ram_mb"]
        for label in measured["models"]:
            if label not in seen:
                seen.add(label)
                models.append(label)
    models.sort()
    online = len(online_nodes)
    eligible = len(idle_ready)
    if online == 0:
        reserve = "unknown"
    elif eligible < TARGET:
        reserve = "thin"
    else:
        reserve = "sufficient"
    return {
        "measured": online > 0,
        "online": online,
        "idle": eligible,
        "cpu_threads": cpu_threads,
        "gpus": gpus,
        "free_ram_mb": free_ram_mb,
        "models": models,
        "reserve": reserve,
        "eur_acp_rate": 100,
        "public_chat_free": True,
        "computer_help_free": True,
    }
