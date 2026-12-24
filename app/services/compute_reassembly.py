"""Rebuild the working graph from remaining opted-in nodes after a drop."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db.models import ComputeJob as Job
from app.db.models import ComputeNode as Node
from app.db.models import ComputeOrder as Order
from app.services.compute_clock import now
from app.services.compute_consent import accepted_owner_ids
from app.services.compute_dijkstra import build_graph, choose_from_graph
from app.services.compute_health_reserve import refresh
from app.services.compute_result import job_attempts_left, remember_failure

WINDOW = timedelta(seconds=90)
_OVERRIDE: bool | None = None
_REASSEMBLING: ContextVar[bool] = ContextVar("compute_reassembling", default=False)

SAFETY = {
    "copies_agent": False,
    "hides": False,
    "infects": False,
    "scans_other_computers": False,
    "searches_other_machines": False,
    "waiting_pays_acp": False,
    "presence_pays_acp": False,
    "eur_acp_rate": 100,
    "compute_payout_owner_percent": 95,
    "compute_payout_fee_percent": 5,
    "public_chat_free": True,
    "computer_help_free": True,
}


def set_coordinator_available(value: bool | None) -> None:
    """Test and operator hook. None restores the process setting."""
    global _OVERRIDE
    _OVERRIDE = value


def coordinator_available() -> bool:
    if _OVERRIDE is not None:
        return bool(_OVERRIDE)
    return bool(getattr(get_settings(), "ff_compute_coordinator", True))


def drop_reason(node, consented: bool, stamp=None) -> str | None:
    if not node or not getattr(node, "enabled", False):
        return "revoked"
    if not consented:
        return "consent_withdrawn"
    if getattr(node, "paused", False):
        return "paused"
    seen = getattr(node, "seen_at", None)
    mark = stamp or now()
    if seen is None:
        return "offline"
    if seen <= mark - WINDOW:
        return "silent"
    return None


def in_working_graph(node, consented: bool, stamp=None) -> bool:
    return drop_reason(node, consented, stamp) is None


def node_view(node, consented: bool, stamp=None) -> dict:
    reason = drop_reason(node, consented, stamp)
    dropped = reason in ("silent", "paused", "consent_withdrawn")
    return {
        "dropped": bool(dropped),
        "drop_reason": reason,
        "in_working_graph": reason is None,
        "continues_on_remaining_nodes": True,
        "coordinator_available": coordinator_available(),
    }


async def _release_jobs(session, dropped_ids: set[str]) -> int:
    if not dropped_ids:
        return 0
    rows = list(
        await session.scalars(
            select(Job)
            .where(Job.status == "running", Job.node_id.in_(list(dropped_ids)))
            .with_for_update()
        )
    )
    released = 0
    for job in rows:
        remember_failure(job, job.node_id)
        job.result = None
        job.lease_id = None
        job.lease_until = None
        job.status = "queued" if job_attempts_left(job) else "failed"
        released += 1
    return released


async def _release_orders(session, dropped_ids: set[str]) -> int:
    if not dropped_ids:
        return 0
    rows = list(
        await session.scalars(
            select(Order)
            .where(
                Order.node_id.in_(list(dropped_ids)),
                Order.status.in_(("queued", "running")),
            )
            .with_for_update()
        )
    )
    released = 0
    live = coordinator_available()
    for order in rows:
        if live:
            from app.services.compute_orders import reroute

            moved = await reroute(session, order, live=True)
            if moved:
                released += 1
                continue
        if order.status == "running":
            remember_failure(order, order.node_id)
            order.lease_id = None
            order.counts = None
            order.status = "queued"
            released += 1
    return released


async def reassemble(session) -> dict:
    """Drop failed, silent, offline, or paused nodes and rebuild from the rest."""
    if _REASSEMBLING.get():
        return await snapshot(session)
    token = _REASSEMBLING.set(True)
    try:
        stamp = now()
        consented = await accepted_owner_ids(session)
        rows = list(
            await session.scalars(
                select(Node).where(Node.enabled).order_by(Node.id).with_for_update()
            )
        )
        dropped_ids: set[str] = set()
        remaining = []
        dropped = []
        for node in rows:
            owner_ok = str(node.owner_id) in consented
            reason = drop_reason(node, owner_ok, stamp)
            if reason:
                dropped_ids.add(str(node.id))
                if getattr(node, "reserve_purpose", None):
                    node.reserve_purpose = None
                dropped.append(
                    {
                        "id": str(node.id),
                        "reason": reason,
                    }
                )
            else:
                remaining.append(node)
        released_jobs = await _release_jobs(session, dropped_ids)
        released_orders = await _release_orders(session, dropped_ids)
        reserve = await refresh(session)
        graph = build_graph(remaining)
        path_node, path = (None, [])
        if coordinator_available() and remaining:
            path_node, path = choose_from_graph(graph)
        await session.flush()
        return {
            "coordinator_available": coordinator_available(),
            "assigns_new_work": coordinator_available(),
            "continues_on_remaining_nodes": bool(remaining),
            "remaining_nodes": len(remaining),
            "dropped_nodes": len(dropped),
            "dropped": dropped,
            "released_jobs": released_jobs,
            "released_orders": released_orders,
            "reserve_status": reserve["status"],
            "reserve_filled_first": True,
            "path_node": path_node,
            "path": path,
            "working_ids": [str(node.id) for node in remaining],
            **SAFETY,
        }
    finally:
        _REASSEMBLING.reset(token)


async def snapshot(session) -> dict:
    stamp = now()
    consented = await accepted_owner_ids(session)
    rows = list(
        await session.scalars(select(Node).where(Node.enabled).order_by(Node.id))
    )
    remaining = []
    dropped = []
    for node in rows:
        reason = drop_reason(node, str(node.owner_id) in consented, stamp)
        if reason:
            dropped.append({"id": str(node.id), "reason": reason})
        else:
            remaining.append(node)
    graph = build_graph(remaining)
    path_node, path = (None, [])
    if coordinator_available() and remaining:
        path_node, path = choose_from_graph(graph)
    return {
        "coordinator_available": coordinator_available(),
        "assigns_new_work": coordinator_available(),
        "continues_on_remaining_nodes": bool(remaining),
        "remaining_nodes": len(remaining),
        "dropped_nodes": len(dropped),
        "dropped": dropped,
        "released_jobs": 0,
        "released_orders": 0,
        "reserve_status": None,
        "reserve_filled_first": True,
        "path_node": path_node,
        "path": path,
        "working_ids": [str(node.id) for node in remaining],
        **SAFETY,
    }


async def owner_view(session, owner_id: str) -> dict:
    state = await reassemble(session)
    stamp = now()
    consented_ids = await accepted_owner_ids(session)
    owner_ok = str(owner_id) in consented_ids
    rows = list(
        await session.scalars(
            select(Node).where(Node.owner_id == str(owner_id)).order_by(Node.name, Node.id)
        )
    )
    nodes = []
    own_dropped = False
    own_paused = False
    for node in rows:
        info = node_view(node, owner_ok, stamp)
        if info["dropped"]:
            own_dropped = True
        if info["drop_reason"] == "paused":
            own_paused = True
        nodes.append(
            {
                "id": str(node.id),
                "name": node.name,
                "enabled": bool(node.enabled),
                "paused": bool(getattr(node, "paused", False)),
                **info,
            }
        )
    own_ids = {str(node.id) for node in rows}
    own_working = [item for item in state.get("working_ids", []) if item in own_ids]
    path_node = state.get("path_node")
    if path_node not in own_ids:
        path_node = None
    return {
        **{
            key: value
            for key, value in state.items()
            if key not in ("dropped", "working_ids", "path", "path_node")
        },
        "dropped": [
            item
            for item in state.get("dropped", [])
            if item["id"] in own_ids
        ],
        "working_ids": own_working,
        "path_node": path_node,
        "path": [],
        "nodes": nodes,
        "owner_node_dropped": own_dropped,
        "owner_node_paused": own_paused,
        "continues_on_remaining_nodes": bool(state.get("remaining_nodes")),
    }


async def before_assign(session) -> bool:
    """Rebuild the graph, then say whether the coordinator may assign work."""
    await reassemble(session)
    return coordinator_available()
