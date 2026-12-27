"""Node readiness, pricing, and idle checks without order-settlement imports."""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select

from app.db.models import ComputeJob
from app.db.models import ComputeNode as Node
from app.db.models import ComputeOrder as Order
from app.services import compute_clock
from app.services.compute_trial_state import active

ACTIVE = ("queued", "running")
LOCAL = ("qwen", "coder", "local")


def current(node):
    proof = node.benchmark or {}
    return bool(
        proof.get("latency_ms")
        and datetime.fromisoformat(proof["until"]) > compute_clock.now()
        and node.enabled
        and node.seen_at
        and node.seen_at > compute_clock.now() - timedelta(seconds=90)
        and proof["cores"] == node.metrics["cpu_count"]
        and proof["ram"] == node.metrics["ram_total_mb"]
        and proof["gpus"] == node.metrics.get("gpu_count")
    )


def ready(node):
    from app.services.compute_owner import accepts_new_jobs

    return current(node) and accepts_new_jobs(node)


def device(node, operation="qwen", model=None):
    from app.services.compute_owner import capacity_metrics

    metrics = capacity_metrics(node) if node.metrics else node.metrics
    if operation == "local":
        wanted = model or (getattr(node, "benchmark", None) or {}).get("model")
        from app.services.compute_models import known

        if not known(metrics, wanted):
            return None
    elif not metrics.get(operation):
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
    ] >= (6144 if operation in ("coder", "local") else 3072):
        return "cpu"
    return None


def price_for(node):
    ceiling = node.price_eur
    floor = (node.benchmark or {}).get("floor")
    if not ceiling or not floor:
        return ceiling
    op = node.benchmark["operation"]
    gpu = op in LOCAL and device(node, op) == "gpu"
    from app.services.compute_owner import capacity_metrics

    usage = capacity_metrics(node)["gpu_percent" if gpu else "cpu_percent"]
    fraction = min(Decimal(1), Decimal(str(usage)) / 80)
    return (Decimal(floor) + (ceiling - Decimal(floor)) * fraction).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def splice_active(node_id):
    from app.db.models import ComputeSpliceAttempt

    return (
        select(ComputeSpliceAttempt.id)
        .where(
            ComputeSpliceAttempt.node_id == node_id,
            ComputeSpliceAttempt.status.in_(("queued", "running")),
            ComputeSpliceAttempt.deadline > compute_clock.now(),
        )
        .exists()
    )


def idle():
    # Splicing is background work that yields to customer requests, so these
    # nodes remain available to customers and continue to count as reserve.
    return (
        ~active(Node.id)
        & ~select(Order.id)
        .where(Order.node_id == Node.id, Order.status.in_(ACTIVE))
        .exists()
        & ~select(ComputeJob.id)
        .where(
            ComputeJob.node_id == Node.id,
            ComputeJob.status == "running",
            ComputeJob.lease_until > compute_clock.now(),
        )
        .exists()
    )
