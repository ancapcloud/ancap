"""Dijkstra job routing on joined spare nodes. Weights stay non-negative."""

from __future__ import annotations

import heapq
from datetime import timedelta

from sqlalchemy import func, select

from app.db.models import ComputeJob
from app.db.models import ComputeNode as Node
from app.db.models import ComputeOrder
from app.services.compute_clock import now
from app.services.compute_consent import accepted_owner_ids
from app.services.compute_health_reserve import is_reserved, refresh
from app.services.compute_owner import accepts_new_jobs
from app.services.compute_status import idle, ready

COORDINATOR = "coordinator"
JOB = "job"
WINDOW = timedelta(seconds=90)
DEFAULT_DELAY_MS = 1000
LOAD_UNIT = 25
FAILURE_UNIT = 100
INF = 10**18


def delay_of(node) -> int:
    raw = (getattr(node, "benchmark", None) or {}).get("latency_ms")
    if raw is None:
        return DEFAULT_DELAY_MS
    return max(0, int(raw))


def load_of(node) -> int:
    metrics = getattr(node, "metrics", None) or {}
    cpu = metrics.get("cpu_percent")
    cpu_load = 0 if cpu is None else max(0, int(cpu))
    assigned = max(0, int(getattr(node, "routing_load", 0) or 0))
    return cpu_load + assigned * LOAD_UNIT


def failures_of(node, failed_jobs=0, failed_orders=0) -> int:
    return max(0, int(failed_jobs or 0) + int(failed_orders or 0))


def weight_of(node, failed_jobs=0, failed_orders=0) -> int:
    delay = delay_of(node)
    load = load_of(node)
    failures = failures_of(node, failed_jobs, failed_orders)
    return delay + load + failures * FAILURE_UNIT


def dijkstra(graph: dict, source: str) -> tuple[dict, dict]:
    dist = {source: 0}
    prev: dict = {}
    heap = [(0, source)]
    settled: set[str] = set()
    while heap:
        cost, node = heapq.heappop(heap)
        if node in settled:
            continue
        settled.add(node)
        for nxt, weight in graph.get(node, ()):
            if weight < 0:
                raise ValueError("Routing weights must be non-negative")
            candidate = cost + weight
            if candidate < dist.get(nxt, INF):
                dist[nxt] = candidate
                prev[nxt] = node
                heapq.heappush(heap, (candidate, nxt))
    return dist, prev


def reconstruct(prev: dict, source: str, target: str) -> list[str]:
    if target != source and target not in prev:
        return []
    path = [target]
    while path[-1] != source:
        parent = prev.get(path[-1])
        if parent is None:
            return []
        path.append(parent)
    path.reverse()
    return path


def build_graph(nodes, failures: dict | None = None) -> dict:
    graph = {COORDINATOR: [], JOB: []}
    counts = failures or {}
    for node in nodes:
        key = str(node.id)
        failed_jobs, failed_orders = counts.get(key, (0, 0))
        weight = weight_of(node, failed_jobs, failed_orders)
        graph.setdefault(key, [])
        graph[COORDINATOR].append((key, weight))
        graph[key].append((JOB, 0))
        graph[key].append((COORDINATOR, weight))
    return graph


def choose_from_graph(graph: dict) -> tuple[str | None, list[str]]:
    dist, prev = dijkstra(graph, COORDINATOR)
    if JOB not in dist:
        return None, []
    path = reconstruct(prev, COORDINATOR, JOB)
    if len(path) < 3:
        return None, path
    return path[1], path


def mark_assigned(node) -> None:
    node.routing_load = max(0, int(getattr(node, "routing_load", 0) or 0)) + 1


async def _failure_counts(session, ids: list[str]) -> dict[str, tuple[int, int]]:
    if not ids:
        return {}
    jobs = dict(
        (
            await session.execute(
                select(ComputeJob.node_id, func.count())
                .where(
                    ComputeJob.node_id.in_(ids),
                    ComputeJob.status == "failed",
                )
                .group_by(ComputeJob.node_id)
            )
        ).all()
    )
    orders = dict(
        (
            await session.execute(
                select(ComputeOrder.node_id, func.count())
                .where(
                    ComputeOrder.node_id.in_(ids),
                    ComputeOrder.status.in_(("refunded", "failed")),
                )
                .group_by(ComputeOrder.node_id)
            )
        ).all()
    )
    return {
        str(node_id): (int(jobs.get(node_id, 0) or 0), int(orders.get(node_id, 0) or 0))
        for node_id in ids
    }


def _fresh(node, stamp) -> bool:
    return bool(node.seen_at and node.seen_at > stamp - WINDOW)


async def eligible_nodes(
    session,
    *,
    optional: bool,
    exclude: set[str] | None = None,
    require_ready: bool = False,
    predicate=None,
) -> list:
    stamp = now()
    skipped = {str(item) for item in (exclude or set())}
    consented = await accepted_owner_ids(session)
    idle_ids = set(await session.scalars(select(Node.id).where(Node.enabled, idle())))
    rows = list(
        await session.scalars(
            select(Node).where(Node.enabled).order_by(Node.id).with_for_update()
        )
    )
    chosen = []
    for node in rows:
        key = str(node.id)
        if key in skipped:
            continue
        if str(node.owner_id) not in consented:
            continue
        if not _fresh(node, stamp):
            continue
        if node.id not in idle_ids:
            continue
        if getattr(node, "paused", False):
            continue
        if not accepts_new_jobs(node):
            continue
        if require_ready and not ready(node):
            continue
        if optional and is_reserved(node):
            continue
        if predicate and not predicate(node):
            continue
        chosen.append(node)
    return chosen


async def choose(
    session,
    *,
    optional: bool = False,
    exclude: set[str] | None = None,
    require_ready: bool = False,
    predicate=None,
):
    state = await refresh(session)
    if optional and not (
        state["status"] == "sufficient" and state["remainder"] > 0
    ):
        return None
    nodes = await eligible_nodes(
        session,
        optional=optional,
        exclude=exclude,
        require_ready=require_ready,
        predicate=predicate,
    )
    if not nodes:
        return None
    from app.services.compute_status import splice_active

    splicing = {
        str(key)
        for key in await session.scalars(
            select(Node.id).where(
                Node.id.in_([node.id for node in nodes]), splice_active(Node.id)
            )
        )
    }
    free = [node for node in nodes if str(node.id) not in splicing]
    if free:
        nodes = free
    failures = await _failure_counts(session, [str(node.id) for node in nodes])
    graph = build_graph(nodes, failures)
    winner, _path = choose_from_graph(graph)
    if not winner:
        return None
    for node in nodes:
        if str(node.id) == winner:
            return node
    return None


async def chosen_for(session, node, *, optional: bool = False) -> bool:
    if not node:
        return False
    winner = await choose(session, optional=optional)
    return bool(winner and str(winner.id) == str(node.id))
