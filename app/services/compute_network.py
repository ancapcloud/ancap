"""Aggregate live capacity and personal paid demand without exposing node identities."""

from collections import Counter
from datetime import timedelta

from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import AIModelOrder, AIModelQuote, ComputeNode, ComputeOrder
from app.services import compute_orders as orders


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
