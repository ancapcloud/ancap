"""Run a model as one ANCAP system across consented nodes.

When one node can host the model, the coordinator picks the lower-ping host.
When no single node has enough measured resources, consented nodes contribute
spare capacity together. Combined capacity is the sum of measured spare RAM
only. Missing measurements count as zero. Pooled work is split evenly. Nodes
talk only to the coordinator. Public chat stays free.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.db.models import ComputeNode as Node
from app.services.compute_clock import now
from app.services.compute_consent import accepted_owner_ids
from app.services.compute_dijkstra import delay_of, load_of, mark_assigned
from app.services.compute_health_reserve import is_reserved, optional_allowed
from app.services.compute_models import known
from app.services.compute_owner import accepts_new_jobs, consume_job_slot

WINDOW = timedelta(seconds=90)
MAX_POOL = 8
SHARE_PROMPT_LIMIT = 2000
QWEN_RAM_MB = 3072
LOCAL_RAM_MB = 6144


def ram_need(model: str | None, operation: str = "qwen") -> int:
    if operation in ("coder", "local"):
        return LOCAL_RAM_MB
    if model and model not in ("qwen2.5:3b", "qwen2.5:1.5b"):
        return LOCAL_RAM_MB
    return QWEN_RAM_MB


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def spare_ram_mb(node) -> int:
    metrics = getattr(node, "metrics", None) or {}
    total = _int(metrics.get("ram_total_mb"))
    used = _int(metrics.get("ram_used_mb"))
    if total is None or used is None or total <= 0 or used < 0 or used > total:
        return 0
    spare_keep = _int(getattr(node, "ceiling_ram_spare_mb", None)) or 128
    return max(0, total - used - spare_keep)


def reports_model(node, model: str | None) -> bool:
    metrics = getattr(node, "metrics", None) or {}
    if not model:
        return False
    from app.services import pc_provider

    flag = pc_provider.MODELS.get(model)
    if flag:
        return bool(metrics.get(flag))
    return known(metrics, model)


def can_host(node, model: str | None) -> bool:
    if not reports_model(node, model):
        return False
    metrics = getattr(node, "metrics", None) or {}
    total = _int(metrics.get("ram_total_mb"))
    used = _int(metrics.get("ram_used_mb"))
    cpu = metrics.get("cpu_percent")
    if total is None or used is None or cpu is None:
        return False
    free = total - used
    gpu_count = _int(metrics.get("gpu_count")) or 0
    gpu_percent = metrics.get("gpu_percent")
    gpu_ok = bool(
        gpu_count
        and isinstance(gpu_percent, (int, float))
        and not isinstance(gpu_percent, bool)
        and gpu_percent < 85
    )
    cpu_ok = cpu < 70 and free >= ram_need(model)
    return gpu_ok or cpu_ok


def even_shares(text: str, count: int) -> list[str]:
    raw = text or ""
    if count <= 1:
        return [raw]
    size = len(raw)
    shares = []
    for index in range(count):
        start = (index * size) // count
        end = ((index + 1) * size) // count
        shares.append(raw[start:end])
    return shares


def select_key(node) -> tuple:
    assigned = max(0, int(getattr(node, "routing_load", 0) or 0))
    return (delay_of(node), assigned, load_of(node), str(node.id))


def pick_node(nodes):
    if not nodes:
        return None
    return min(nodes, key=select_key)


def share_prompt(prompt: str, share: str, index: int, total: int) -> str:
    body = (
        f"{prompt}\n"
        f"system: This is part {index + 1} of {total} of one ANCAP model run. "
        f"Work only on this part and keep the answer short:\n{share}"
    )
    return body[:SHARE_PROMPT_LIMIT]


def join_prompt(prompt: str, parts: list[str]) -> str:
    notes = "\n".join(
        f"part {index + 1}: {text}" for index, text in enumerate(parts) if text
    )
    body = (
        f"{prompt}\n"
        "system: Combine these partial results into one final answer. "
        "Reply with the answer only.\n"
        f"{notes}"
    )
    return body[:SHARE_PROMPT_LIMIT]


def _fresh(node, stamp) -> bool:
    seen = getattr(node, "seen_at", None)
    return bool(seen and seen > stamp - WINDOW)


def contributes(node, model: str | None) -> bool:
    if not node or not getattr(node, "enabled", False):
        return False
    if getattr(node, "paused", False):
        return False
    if not accepts_new_jobs(node):
        return False
    if not reports_model(node, model):
        return False
    return spare_ram_mb(node) > 0


async def eligible_contributors(
    session,
    model: str,
    *,
    optional: bool = True,
) -> list:
    stamp = now()
    consented = await accepted_owner_ids(session)
    if optional and not await optional_allowed(session):
        return []
    rows = list(
        await session.scalars(select(Node).where(Node.enabled).order_by(Node.id))
    )
    chosen = []
    for node in rows:
        if str(node.owner_id) not in consented:
            continue
        if not _fresh(node, stamp):
            continue
        if optional and is_reserved(node):
            continue
        if not contributes(node, model):
            continue
        chosen.append(node)
    chosen.sort(key=select_key)
    return chosen


def plan_from_nodes(nodes, model: str, operation: str = "qwen") -> dict | None:
    need = ram_need(model, operation)
    hosts = [node for node in nodes if can_host(node, model)]
    if hosts:
        winner = pick_node(hosts)
        return {
            "mode": "single",
            "model": model,
            "need_ram_mb": need,
            "combined_ram_mb": spare_ram_mb(winner),
            "nodes": [winner],
            "prefer_ping": True,
            "invented_capacity": False,
        }
    pool = []
    combined = 0
    for node in sorted(nodes, key=select_key):
        if not contributes(node, model):
            continue
        pool.append(node)
        combined += spare_ram_mb(node)
        if combined >= need and len(pool) >= 2:
            break
        if len(pool) >= MAX_POOL:
            break
    if combined < need or len(pool) < 2:
        return None
    return {
        "mode": "pooled",
        "model": model,
        "need_ram_mb": need,
        "combined_ram_mb": combined,
        "nodes": pool,
        "prefer_ping": True,
        "invented_capacity": False,
    }


async def plan(session, model: str, *, optional: bool = True, operation: str = "qwen"):
    nodes = await eligible_contributors(session, model, optional=optional)
    return plan_from_nodes(nodes, model, operation)


def workers_for(nodes, model: str):
    from uuid import UUID

    from app.services.pc_provider import MODELS, Worker

    workers = []
    for node in nodes:
        worker_model = model if model in MODELS else None
        if worker_model is None:
            continue
        workers.append(Worker(UUID(str(node.id)), UUID(str(node.owner_id)), worker_model))
    return workers


async def run_prompt(session, model: str, prompt: str, *, optional: bool = True) -> str | None:
    from app.services import pc_provider

    planned = await plan(session, model, optional=optional)
    if not planned or not prompt:
        return None
    nodes = planned["nodes"]
    workers = workers_for(nodes, model)
    if not workers:
        return None
    if planned["mode"] == "single":
        text = await pc_provider.generate(workers[0], model, prompt)
        if text:
            consume_job_slot(nodes[0])
            mark_assigned(nodes[0])
        return text
    shares = even_shares(prompt, len(workers))
    prompts = [
        share_prompt(prompt, share, index, len(workers))
        for index, share in enumerate(shares)
    ]
    parts = await pc_provider.generate_many(list(zip(workers, prompts)), model)
    if not parts or any(not part for part in parts):
        return None
    for node in nodes:
        consume_job_slot(node)
        mark_assigned(node)
    host = pick_node([node for node in nodes if can_host(node, model)]) or pick_node(nodes)
    host_workers = workers_for([host], model)
    if not host_workers:
        joined = " ".join(part.strip() for part in parts if part and part.strip())
        return joined or None
    combined = await pc_provider.generate(
        host_workers[0], model, join_prompt(prompt, parts)
    )
    if combined:
        return combined
    joined = " ".join(part.strip() for part in parts if part and part.strip())
    return joined or None


async def can_run(session, model: str, *, optional: bool = True) -> bool:
    return await plan(session, model, optional=optional) is not None
