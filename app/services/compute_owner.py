"""Owner pause and spare-capacity ceiling. A busy owner machine is not taken."""

from fastapi import HTTPException
from sqlalchemy import select, update

from app.db.models import ComputeNode as Node
from app.services.compute_clock import now

HARD_CPU_BUSY = 90
DEFAULT_CPU_CEILING = 90
DEFAULT_RAM_SPARE_MB = 128


def jobs_used_today(node) -> int:
    day = now().date().isoformat()
    if getattr(node, "ceiling_jobs_day", None) != day:
        return 0
    return int(getattr(node, "ceiling_jobs_used", 0) or 0)


def jobs_remaining(node):
    limit = getattr(node, "ceiling_jobs_per_day", None)
    if limit is None:
        return None
    return max(0, int(limit) - jobs_used_today(node))


def within_hours(node, stamp=None) -> bool:
    start = getattr(node, "ceiling_hour_start", None)
    end = getattr(node, "ceiling_hour_end", None)
    if start is None or end is None:
        return True
    hour = (stamp or now()).hour
    if start == end:
        return hour == start
    if start < end:
        return start <= hour <= end
    return hour >= start or hour <= end


def capacity_metrics(node) -> dict:
    """Load available to customers after preemptible background work yields."""
    metrics = node.metrics or {}
    baseline = metrics.get("background_baseline")
    if not isinstance(baseline, dict):
        return metrics
    from datetime import datetime

    try:
        until = datetime.fromisoformat(baseline["until"])
        if until <= now():
            return metrics
    except (KeyError, TypeError, ValueError):
        return metrics
    result = dict(metrics)
    for key in ("cpu_percent", "ram_used_mb", "gpu_percent"):
        actual, before = metrics.get(key), baseline.get(key)
        if actual is not None and before is not None:
            result[key] = min(actual, before)
    return result


def load_within_ceiling(node) -> bool:
    metrics = capacity_metrics(node)
    cpu = metrics.get("cpu_percent")
    ram_total = metrics.get("ram_total_mb")
    ram_used = metrics.get("ram_used_mb")
    if cpu is None or ram_total is None or ram_used is None:
        return False
    ceiling = getattr(node, "ceiling_cpu_percent", None) or DEFAULT_CPU_CEILING
    spare = getattr(node, "ceiling_ram_spare_mb", None) or DEFAULT_RAM_SPARE_MB
    return (
        cpu < HARD_CPU_BUSY
        and cpu < ceiling
        and ram_total - ram_used >= spare
    )


def owner_allows_work(node) -> bool:
    if not node or not node.enabled or getattr(node, "paused", False):
        return False
    return within_hours(node) and load_within_ceiling(node)


def accepts_new_jobs(node) -> bool:
    if not owner_allows_work(node):
        return False
    remaining = jobs_remaining(node)
    return remaining is None or remaining > 0


def consume_job_slot(node) -> bool:
    if not accepts_new_jobs(node):
        return False
    limit = getattr(node, "ceiling_jobs_per_day", None)
    if limit is None:
        return True
    day = now().date().isoformat()
    used = jobs_used_today(node)
    node.ceiling_jobs_day = day
    node.ceiling_jobs_used = used + 1
    return True


def public_fields(node) -> dict:
    return {
        "paused": bool(getattr(node, "paused", False)),
        "ceiling_cpu_percent": getattr(node, "ceiling_cpu_percent", DEFAULT_CPU_CEILING),
        "ceiling_ram_spare_mb": getattr(
            node, "ceiling_ram_spare_mb", DEFAULT_RAM_SPARE_MB
        ),
        "ceiling_jobs_per_day": getattr(node, "ceiling_jobs_per_day", None),
        "ceiling_jobs_remaining": jobs_remaining(node),
        "ceiling_hour_start": getattr(node, "ceiling_hour_start", None),
        "ceiling_hour_end": getattr(node, "ceiling_hour_end", None),
        "talks_only_to_ancap": True,
        "does_not_copy_itself": True,
        "does_not_scan_local_network": True,
        "does_not_change_owner_system": True,
    }


async def owned(session, user, key):
    row = await session.scalar(
        select(Node)
        .where(Node.id == str(key), Node.owner_id == str(user), Node.enabled)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Node not found")
    return row


async def apply_controls(session, user, key, body) -> Node:
    from app.services.compute_consent import require_active

    node = await owned(session, user, key)
    fields = body.model_fields_set
    if "paused" in fields and body.paused is not None:
        if body.paused is False:
            await require_active(session, user)
        node.paused = body.paused
    if "ceiling_cpu_percent" in fields and body.ceiling_cpu_percent is not None:
        node.ceiling_cpu_percent = body.ceiling_cpu_percent
    if "ceiling_ram_spare_mb" in fields and body.ceiling_ram_spare_mb is not None:
        node.ceiling_ram_spare_mb = body.ceiling_ram_spare_mb
    if body.clear_jobs_ceiling:
        node.ceiling_jobs_per_day = None
    elif "ceiling_jobs_per_day" in fields:
        node.ceiling_jobs_per_day = body.ceiling_jobs_per_day
    if body.clear_hours:
        node.ceiling_hour_start = None
        node.ceiling_hour_end = None
    elif "ceiling_hour_start" in fields or "ceiling_hour_end" in fields:
        start = (
            body.ceiling_hour_start
            if "ceiling_hour_start" in fields
            else node.ceiling_hour_start
        )
        end = (
            body.ceiling_hour_end
            if "ceiling_hour_end" in fields
            else node.ceiling_hour_end
        )
        if start is None or end is None:
            raise HTTPException(422, "Hour ceiling needs both start and end")
        node.ceiling_hour_start = start
        node.ceiling_hour_end = end
    await session.flush()
    return node


async def pause_owner_nodes(session, owner_id: str) -> None:
    await session.execute(
        update(Node)
        .where(Node.owner_id == str(owner_id), Node.enabled.is_(True))
        .values(paused=True)
    )
