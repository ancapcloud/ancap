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
        "gpu_reported": _gpu_reported(metrics),
        "models": models,
    }


def _gpu_reported(metrics):
    """True only when spare GPU capacity can be known from the reading.

    A reported zero GPU count is a known zero. A positive count still needs a
    utilization reading, otherwise spare GPUs stay unknown rather than zero.
    """
    if not isinstance(metrics, dict):
        return False
    gpu_count = _int(metrics.get("gpu_count"))
    if gpu_count == 0:
        return True
    if gpu_count is None or gpu_count < 0:
        return False
    gpu_percent = metrics.get("gpu_percent")
    return isinstance(gpu_percent, (int, float)) and not isinstance(gpu_percent, bool)


def _opted_in_filters():
    return (
        ComputeNode.enabled,
        ComputeNode.paused.is_(False),
        ComputeNode.seen_at > orders.now() - timedelta(seconds=90),
        ComputeNodeConsent.withdrawn_at.is_(None),
        ComputeNodeConsent.terms_version == NODE_TERMS_VERSION,
        *[getattr(ComputeNodeConsent, clause).is_(True) for clause in NODE_CONSENT_CLAUSES],
    )


async def public_snapshot(s, *, extended=False):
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
    gpu_reported = bool(idle_ready)
    for node in idle_ready:
        measured = _measured_capacity(node)
        cpu_threads += measured["cpu_threads"]
        gpus += measured["gpus"]
        free_ram_mb += measured["free_ram_mb"]
        gpu_reported = gpu_reported and measured["gpu_reported"]
        for label in measured["models"]:
            if label not in seen:
                seen.add(label)
                models.append(label)
    models.sort()
    online = len(online_nodes)
    eligible = len(idle_ready)
    # Spare CPU and RAM are known whenever the public snapshot is measured:
    # idle nodes must report those figures, and zero idle nodes means zero spare.
    cpu_reported = online > 0
    ram_reported = online > 0
    if online > 0 and eligible == 0:
        gpu_reported = True
    if online == 0:
        reserve = "unknown"
    elif eligible < TARGET:
        reserve = "thin"
    else:
        reserve = "sufficient"
    summary = {}
    if extended:
        readings = [node.metrics.get("vram_free_mb") for node in idle_ready
                    if _measured_capacity(node)["gpus"]]
        values = [value for value in readings if _int(value) is not None and value >= 0]
        summary = {
            "vram_mb": sum(values) if values else None,
            "vram_reporting_nodes": len(values),
            "phones": sum(node.platform in ("android", "ios") for node in online_nodes),
        }
    return {
        **summary,
        "measured": online > 0,
        "online": online,
        "idle": eligible,
        "cpu_threads": cpu_threads,
        "gpus": gpus,
        "free_ram_mb": free_ram_mb,
        "cpu_reported": cpu_reported,
        "gpu_reported": gpu_reported,
        "ram_reported": ram_reported,
        "models": models,
        "reserve": reserve,
        "eur_acp_rate": 100,
        "public_chat_free": True,
        "computer_help_free": True,
    }


async def report(session):
    from sqlalchemy import Numeric, cast, distinct
    from app.db.models import ComputeGrant, ComputeJob
    from app.services.compute_reporting import grant_totals, totals, recent_runs
    from app.services.compute_model_shard import MODEL_LAYERS
    from app.services.compute_model_pool import ram_need

    paid = ComputeOrder.status == "paid"
    row = (await session.execute(select(
        func.count().filter(paid),
        func.count(distinct(ComputeOrder.buyer_id)).filter(paid),
        func.sum(cast(ComputeOrder.terms["net"].astext, Numeric)).filter(paid),
        func.sum(cast(ComputeOrder.terms["fee"].astext, Numeric)).filter(paid),
        func.count().filter(ComputeOrder.status == "refunded"),
        func.count().filter(ComputeOrder.status == "failed"),
    ).where(ComputeOrder.terms["parent"].astext.is_(None)))).one()
    grants = (await session.execute(select(
        func.sum(ComputeGrant.budget_acp), func.sum(ComputeGrant.funded_acp),
        func.sum(ComputeGrant.paid_acp),
    ))).one()
    verified = await session.scalar(select(func.count()).select_from(ComputeJob)
                                    .where(ComputeJob.status == "verified"))
    return {
        "as_of": orders.now(),
        "shards": recent_runs(),
        "capacity": await public_snapshot(session, extended=True),
        "orders": totals(*row),
        "verified_samples": verified,
        "grants": grant_totals(*grants),
        "catalog": [{"model": model, "layers": layers, "ram_mb": ram_need(model)}
                    for model, layers in MODEL_LAYERS.items() if model != "ancap-tiny"],
    }


async def owner_reliability(session, user):
    """Only direct orders. Keep raw counts visible even for very small samples."""
    rows = (await session.execute(
        select(ComputeNode.name, func.count().filter(ComputeOrder.status == "paid"),
               func.count().filter(ComputeOrder.status == "refunded"),
               func.count().filter(ComputeOrder.status == "failed"))
        .join(ComputeOrder, ComputeOrder.node_id == ComputeNode.id)
        .where(ComputeNode.owner_id == str(user), ComputeOrder.owner_id == str(user),
               ComputeOrder.terms["parent"].astext.is_(None),
               ComputeOrder.status.in_(("paid", "refunded", "failed")))
        .group_by(ComputeNode.id, ComputeNode.name)
        .order_by(ComputeNode.name, ComputeNode.id)
    )).all()
    return [{"name": name, "paid": paid, "refunded": refunded, "failed": failed,
             "paid_pct": round(100 * paid / (paid + refunded + failed), 2)}
            for name, paid, refunded, failed in rows]
