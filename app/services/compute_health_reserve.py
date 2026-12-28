"""Health reserve of joined spare capacity. Waiting in reserve is not paid."""

from datetime import timedelta

from sqlalchemy import select

from app.db.models import ComputeNode as Node
from app.services.compute_clock import now
from app.services.compute_consent import accepted_owner_ids
from app.services.compute_status import idle, ready

PURPOSES = ("health", "queue", "fallback", "reroute", "burst")
TARGET = len(PURPOSES)
WINDOW = timedelta(seconds=90)


def purpose_of(node) -> str | None:
    value = getattr(node, "reserve_purpose", None)
    return value if value in PURPOSES else None


def is_reserved(node) -> bool:
    return purpose_of(node) is not None


async def refresh(session) -> dict:
    stamp = now()
    rows = list(
        await session.scalars(
            select(Node).where(Node.enabled).order_by(Node.id).with_for_update()
        )
    )
    idle_ids = set(
        await session.scalars(select(Node.id).where(Node.enabled, idle()))
    )
    consented = await accepted_owner_ids(session)
    eligible = []
    online_ids: set[str] = set()
    for node in rows:
        fresh = bool(node.seen_at and node.seen_at > stamp - WINDOW)
        owner_ok = str(node.owner_id) in consented
        paused = bool(getattr(node, "paused", False))
        if fresh and owner_ok and not paused:
            online_ids.add(str(node.id))
        if fresh and owner_ok and not paused and node.id in idle_ids and ready(node):
            eligible.append(node)
        elif getattr(node, "reserve_purpose", None):
            node.reserve_purpose = None

    held = [node for node in eligible if purpose_of(node)]
    free = [node for node in eligible if not purpose_of(node)]
    # Keep listed paid offers in the remainder when unpriced spare can fill reserve.
    free.sort(key=lambda node: (node.price_eur is not None, str(node.id)))
    used = {purpose_of(node) for node in held}
    missing = [purpose for purpose in PURPOSES if purpose not in used]
    for purpose in missing:
        if not free:
            break
        node = free.pop(0)
        node.reserve_purpose = purpose
        held.append(node)

    reserved = [node for node in eligible if purpose_of(node)]
    thin = len(reserved) < TARGET
    if thin:
        for node in free:
            node.reserve_purpose = "burst"
            reserved.append(node)
        free = []
    else:
        priced_held = [node for node in reserved if node.price_eur is not None]
        spare_free = [node for node in free if node.price_eur is None]
        while priced_held and spare_free:
            held_node = priced_held.pop()
            spare = spare_free.pop()
            spare.reserve_purpose = held_node.reserve_purpose
            held_node.reserve_purpose = None
        reserved = [node for node in eligible if purpose_of(node)]
        free = [node for node in eligible if not purpose_of(node)]

    await session.flush()
    if not online_ids:
        status = "unknown"
    elif thin:
        status = "thin"
    else:
        status = "sufficient"
    purposes = {purpose: 0 for purpose in PURPOSES}
    for node in reserved:
        purposes[purpose_of(node)] += 1
    return {
        "status": status,
        "target": TARGET,
        "purposes": purposes,
        "reserved": len(reserved),
        "remainder": len(free),
        "eligible": len(eligible),
        "online": len(online_ids),
        "online_ids": online_ids,
        "waiting_pays_acp": False,
        "takes_busy_owner_machine": False,
        "takes_paused_node": False,
        "takes_unjoined_computer": False,
        "reserved_ids": {str(node.id) for node in reserved},
        "remainder_ids": {str(node.id) for node in free},
    }


def public_view(state: dict) -> dict:
    return {key: value for key, value in state.items() if not key.endswith("_ids")}


async def optional_allowed(session) -> bool:
    state = await refresh(session)
    return state["status"] == "sufficient" and state["remainder"] > 0


async def may_take_optional(session, node) -> bool:
    if not node:
        return False
    state = await refresh(session)
    # Sufficient capacity elsewhere does not authorize an offline, paused
    # or unconsented target. Bind admission to this same locked snapshot.
    # Providers need not themselves have a reserve benchmark.
    return (
        state["status"] == "sufficient"
        and state["remainder"] > 0
        and str(node.id) in state["online_ids"]
        and str(node.id) not in state["reserved_ids"]
    )
