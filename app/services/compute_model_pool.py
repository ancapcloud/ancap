"""Run one model as an ANCAP system across consented nodes.

When one node can host the model, the coordinator picks the lower-ping host.
When no single node has enough measured resources, consented nodes hold
contiguous layer shards of that same model. Combined capacity is the sum of
measured spare RAM only. Missing measurements count as zero. The coordinator
relays activations. Nodes talk only to ANCAP. Public chat stays free.
"""

from __future__ import annotations

import asyncio
import os
from datetime import timedelta
from time import monotonic
from uuid import uuid4

from sqlalchemy import select

from app.db.models import ComputeNode as Node
from app.services.compute_clock import now
from app.services.compute_consent import accepted_owner_ids
from app.services.compute_dijkstra import delay_of, load_of, mark_assigned
from app.services.compute_health_reserve import is_reserved, optional_allowed
from app.services.compute_model_shard import activation_shape, assign_layers, layer_count, shard_job, valid_model_digest
from app.services.compute_owner import accepts_new_jobs, consume_job_slot

WINDOW = timedelta(seconds=90)
MAX_POOL = 8
QWEN_RAM_MB = 3072
LOCAL_RAM_MB = 6144
MAX_NEW_TOKENS = 12


def token_budget():
    try:
        value = int(os.getenv("ANCAP_SHARD_TOKENS", str(MAX_NEW_TOKENS)))
    except ValueError:
        return MAX_NEW_TOKENS
    return min(48, max(1, value))


def ram_need(model: str | None, operation: str = "qwen") -> int:
    if operation in ("coder", "local"):
        return LOCAL_RAM_MB
    if model and model not in ("qwen2.5:3b", "qwen2.5:1.5b"):
        return LOCAL_RAM_MB
    return QWEN_RAM_MB


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def spare_ram_mb(node) -> int:
    from app.services.compute_owner import capacity_metrics

    metrics = capacity_metrics(node)
    total = _int(metrics.get("ram_total_mb"))
    used = _int(metrics.get("ram_used_mb"))
    if total is None or used is None or total <= 0 or used < 0 or used > total:
        return 0
    spare_keep = _int(getattr(node, "ceiling_ram_spare_mb", None)) or 128
    return max(0, total - used - spare_keep)


def reports_model(node, model: str | None) -> bool:
    """Only count capability that this pool can actually dispatch."""
    from app.services import pc_provider

    return pc_provider.polls_model(node, model)


def reported_digest(node, model: str | None) -> str | None:
    metrics = getattr(node, "metrics", None) or {}
    digests = metrics.get("shard_digests")
    value = digests.get(model) if isinstance(digests, dict) else None
    return value if valid_model_digest(value) else None


def shard_ready(node, model: str | None) -> bool:
    metrics = getattr(node, "metrics", None) or {}
    if metrics.get("shard") is not True or not reported_digest(node, model):
        return False
    return reports_model(node, model)


def can_host(node, model: str | None) -> bool:
    if not reports_model(node, model):
        return False
    from app.services.compute_owner import capacity_metrics

    metrics = capacity_metrics(node)
    total = _int(metrics.get("ram_total_mb"))
    used = _int(metrics.get("ram_used_mb"))
    cpu = metrics.get("cpu_percent")
    if total is None or used is None or cpu is None:
        return False
    gpu_count = _int(metrics.get("gpu_count")) or 0
    gpu_percent = metrics.get("gpu_percent")
    gpu_ok = bool(
        gpu_count
        and isinstance(gpu_percent, (int, float))
        and not isinstance(gpu_percent, bool)
        and gpu_percent < 85
    )
    # Full CPU placement must leave the owner's configured RAM reserve
    # untouched, just as every layer shard does. GPU admission is unchanged.
    cpu_ok = cpu < 70 and spare_ram_mb(node) >= ram_need(model)
    return gpu_ok or cpu_ok


def select_key(node) -> tuple:
    assigned = max(0, int(getattr(node, "routing_load", 0) or 0))
    # Real ping stays primary. Prefer lower load and more headroom on ties.
    metrics = getattr(node, "metrics", None) or {}
    sample = _int(metrics.get("sample_cpu_us")) or 60_000_001
    vram = _int(metrics.get("vram_free_mb")) or 0
    return (delay_of(node), assigned, load_of(node), -vram, sample, -spare_ram_mb(node), str(node.id))


def pick_node(nodes):
    if not nodes:
        return None
    return min(nodes, key=select_key)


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
    if not shard_ready(node, model):
        return False
    return spare_ram_mb(node) > 0


async def direct_host_available(session, worker, model: str) -> bool:
    """Check a listing's exact owner-bound node before publishing a prompt."""
    if worker.model != model:
        return False
    node = await session.get(Node, str(worker.node))
    if (
        node is None
        or str(node.owner_id) != str(worker.owner)
        or not _fresh(node, now())
        or not accepts_new_jobs(node)
        or not can_host(node, model)
    ):
        return False
    if str(node.owner_id) not in await accepted_owner_ids(session):
        return False
    # Match the provider claim's optional reserve policy. A later claim
    # still rechecks availability, since this is only a preflight.
    return await optional_allowed(session) and not is_reserved(node)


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
        if not getattr(node, "enabled", False) or getattr(node, "paused", False):
            continue
        if not accepts_new_jobs(node):
            continue
        if not reports_model(node, model):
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
            "shards": [],
            "prefer_ping": True,
            "invented_capacity": False,
        }
    # Do not combine spare RAM from different reported GGUF identities.
    groups = {}
    for node in sorted(nodes, key=select_key):
        if contributes(node, model):
            groups.setdefault(reported_digest(node, model), []).append(node)
    # Keep every previously feasible ping-first plan ahead of the capacity
    # fallback, including plans in another compatible digest group. If the
    # first eight nodes cannot fit, use the eight largest measured spares in
    # that same group, then restore their ping order for layer placement.
    # Uniform per-layer and endpoint costs make feasibility monotone in RAM:
    # those eight dominate any other eight-node subset in capacity.
    for capacity_fallback in (False, True):
        for digest, holders in groups.items():
            if capacity_fallback:
                if len(holders) <= MAX_POOL:
                    continue
                candidates = sorted(holders, key=spare_ram_mb, reverse=True)[:MAX_POOL]
                candidates.sort(key=select_key)
            else:
                candidates = holders[:MAX_POOL]
            usable = []
            combined = 0
            for node in candidates:
                usable.append(node)
                combined += spare_ram_mb(node)
                if combined >= need and len(usable) >= 2:
                    shards = assign_layers(usable, model, need, spare_ram_mb)
                    if shards:
                        return {
                            "mode": "sharded",
                            "model": model,
                            "model_digest": digest,
                            "need_ram_mb": need,
                            "combined_ram_mb": sum(item["spare_ram_mb"] for item in shards),
                            "nodes": [item["node"] for item in shards],
                            "shards": shards,
                            "prefer_ping": True,
                            "invented_capacity": False,
                            "layers": layer_count(model),
                        }
    return None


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


async def _exchange_shard(node, job):
    from app.services import pc_provider

    # A finish acknowledgement is best-effort; do not hold a provider slot
    # for the full inference-hop window just to release abandoned KV state.
    if job.get("phase") == "finish":
        return await pc_provider.exchange(node, job, timeout=5)
    return await pc_provider.exchange(node, job)


async def run_sharded(planned, prompt: str, exchange=None, failed=None) -> str | None:
    shards = planned.get("shards") or []
    if len(shards) < 2 or not prompt:
        return None
    send = exchange or _exchange_shard
    run_id = str(uuid4())
    model = planned["model"]
    digest = planned.get("model_digest")
    if model != "ancap-tiny" and not valid_model_digest(digest):
        return None
    max_tokens = int(planned.get("max_tokens") or token_budget())
    activation = None
    token = None
    text = None
    exact_prefix = None
    done = False
    width = None
    started = monotonic()
    completed_steps = 0
    first_step = None
    attempted = []
    try:
        for phase in ("prefill", "decode"):
            steps = 1 if phase == "prefill" else max(0, max_tokens - 1)
            for index_in_phase in range(steps):
                if phase == "decode" and done:
                    break
                row_count = 1 if phase == "decode" else None
                for index, shard in enumerate(shards):
                    first = index == 0
                    job = shard_job(
                        run_id=run_id,
                        model=model,
                        layer_start=shard["layer_start"],
                        layer_end=shard["layer_end"],
                        phase=phase,
                        prompt=prompt if first and phase == "prefill" else None,
                        activation=None if first else activation,
                        token=token if first and phase == "decode" else None,
                        max_tokens=max_tokens,
                        model_digest=digest,
                        step=0 if phase == "prefill" else index_in_phase + 1,
                    )
                    if phase == "prefill":
                        # Track even a hop whose reply is lost: the worker may
                        # already have created its KV state. Uncontacted nodes
                        # cannot have state for this fresh run ID.
                        attempted.append(shard)
                    try:
                        result = await send(shard["node"], job)
                    except (TimeoutError, ConnectionError):
                        result = None
                    if not isinstance(result, dict) or not result or result.get("failed"):
                        if failed is not None:
                            failed.append(shard["node"])
                        return None
                    if index + 1 == len(shards):
                        token = result.get("token")
                        answer = result.get("text")
                        done = result.get("done")
                        if (
                            type(token) is not int or not 0 <= token <= 2**31 - 1
                            or type(done) is not bool or not isinstance(answer, str)
                            or result.get("activation") is not None
                            # The worker must finalize its UTF-8 suffix and
                            # acknowledge stopping on the last allowed token.
                            or (completed_steps + 1 >= max_tokens and done is not True)
                        ):
                            if failed is not None:
                                failed.append(shard["node"])
                            return None
                        completed_steps += 1
                        if first_step is None:
                            first_step = monotonic() - started
                        if "terminal_text" in result:
                            exact = result["terminal_text"]
                            if (
                                not isinstance(exact, str) or len(exact) > 12000
                                or (exact_prefix is not None and not exact.startswith(exact_prefix))
                            ):
                                if failed is not None:
                                    failed.append(shard["node"])
                                return None
                            # This field is real cumulative model text, never a
                            # nonterminal control sentinel or a trimmed prefix.
                            # A byte token can leave it unchanged, but the worker
                            # must not remove or rewrite previously emitted text.
                            exact_prefix = text = exact
                        elif exact_prefix is not None:
                            # Do not silently downgrade an established exact
                            # stream to the ambiguous legacy sentinel protocol.
                            if failed is not None:
                                failed.append(shard["node"])
                            return None
                        else:
                            # Older agents substitute "shard" for an empty
                            # answer, so preserve the legacy interpretation.
                            piece = answer.strip()
                            if piece and piece not in ("shard", "done"):
                                text = piece if phase == "prefill" else answer
                    else:
                        activation = result.get("activation")
                        try:
                            rows, cols = activation_shape(activation)
                            if (
                                (row_count is not None and rows != row_count)
                                or (width is not None and cols != width)
                                or result.get("token") is not None
                                # Intermediate replies carry activations only;
                                # legacy explicit False and missing/None are valid.
                                or (result.get("done") is not None and result.get("done") is not False)
                                or result.get("terminal_text") is not None
                            ):
                                raise ValueError("inconsistent activation shape")
                        except (ValueError, TypeError, RecursionError, OverflowError):
                            if failed is not None:
                                failed.append(shard["node"])
                            return None
                        row_count, width = rows, cols
                if phase == "prefill":
                    break
        if not text or not text.strip():
            return None
        if exchange is None:
            from app.services.compute_reporting import record_run
            record_run(completed_steps, monotonic() - started, first_step)
        return text
    finally:
        async def finish(shard):
            try:
                await send(
                    shard["node"],
                    shard_job(
                        run_id=run_id,
                        model=model,
                        layer_start=shard["layer_start"],
                        layer_end=shard["layer_end"],
                        phase="finish",
                        model_digest=digest,
                    ),
                )
            except Exception:
                # Finish is best-effort cache cleanup after the answer is already decided.
                pass

        # Distinct nodes have independent provider slots. A silent node must
        # not delay every other node's cleanup or multiply the wait by shard count.
        await asyncio.gather(*(finish(shard) for shard in attempted))


async def run_prompt(session, model: str, prompt: str, *, optional: bool = True) -> str | None:
    from app.services import pc_provider

    planned = await plan(session, model, optional=optional)
    if not planned or not prompt:
        return None
    for attempt in range(2):
        nodes = planned["nodes"]
        failed = []
        if planned["mode"] == "single":
            workers = workers_for(nodes, model)
            if not workers:
                return None
            try:
                text = await pc_provider.generate(workers[0], model, prompt)
            except (TimeoutError, ConnectionError):
                text = None
            if not text:
                failed.append(nodes[0])
        else:
            text = await run_sharded(planned, prompt, failed=failed)
        if text:
            for node in nodes:
                consume_job_slot(node)
                mark_assigned(node)
            return text
        if attempt or not failed:
            return None
        # A retry starts a new run. Never carry partial text or KV across plans.
        dropped = {str(node.id) for node in failed}
        remaining = [
            node for node in await eligible_contributors(session, model, optional=optional)
            if str(node.id) not in dropped
        ]
        digest = planned.get("model_digest")
        if digest:
            remaining = [node for node in remaining if reported_digest(node, model) == digest]
        planned = plan_from_nodes(remaining, model)
        if not planned:
            return None
    return None


async def can_run(session, model: str, *, optional: bool = True) -> bool:
    return await plan(session, model, optional=optional) is not None
