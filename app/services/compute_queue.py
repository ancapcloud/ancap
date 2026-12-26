"""Public benchmark queue. Rewards are estimates, never ledger credits."""

import hashlib
import secrets
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import Integer, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.db.models import ComputeJob as Job
from app.db.models import ComputeNode as Node
from app.db.models import ComputeOrder
from app.services.compute_clock import now
from app.services.compute_owner import public_fields
from app.services.compute_pilot import SAMPLE, word_counts
from app.services.compute_result import (
    collect_job_result,
    job_attempts_left,
    remember_failure,
    tried_of,
)
from app.services.compute_trial_state import active
from app.services.marketplace_quote import QuoteLine, allocate


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


PHONE_PLATFORMS = ("android", "ios")
NODE_PLATFORMS = ("computer",) + PHONE_PLATFORMS


async def register(s, user, name, platform="computer"):
    from app.services.compute_consent import require_active

    await require_active(s, user)
    kind = (platform or "computer").strip().lower()
    if kind not in NODE_PLATFORMS:
        raise HTTPException(422, "Unknown node platform")
    token = secrets.token_urlsafe(32)
    row = Node(
        owner_id=str(user),
        name=name,
        platform=kind,
        token_digest=digest(token),
    )
    s.add(row)
    await s.flush()
    return {"id": row.id, "token": token}


async def nodes(s, user):
    from app.services import compute_catalog
    from app.services.compute_status import price_for

    earnings = dict(
        (
            await s.execute(
                select(
                    ComputeOrder.node_id,
                    func.sum(cast(ComputeOrder.terms["net"].astext, Integer)),
                )
                .where(
                    ComputeOrder.owner_id == str(user), ComputeOrder.status == "paid"
                )
                .group_by(ComputeOrder.node_id)
            )
        ).all()
    )
    rows = await s.execute(
        select(
            Node,
            func.count(Job.id),
            func.sum(cast(Job.reward["net_units"].astext, Integer)),
        )
        .outerjoin(Job, (Job.node_id == Node.id) & (Job.status == "verified"))
        .where(Node.owner_id == str(user))
        .group_by(Node.id)
        .order_by(Node.name, Node.id)
    )
    rows = rows.all()
    scores = await compute_catalog.ratings(s, [n.id for n, _, _ in rows])
    listed = []
    for n, count, total in rows:
        listed.append(
            {
                **compute_catalog.summary(scores, n),
                "id": n.id,
                "name": n.name,
                "platform": getattr(n, "platform", None) or "computer",
                "enabled": n.enabled,
                **public_fields(n),
                "latency_ms": (n.benchmark or {}).get("latency_ms"),
                "valid_until": (n.benchmark or {}).get("until")
                if (n.benchmark or {}).get("latency_ms")
                else None,
                "daily_limit": ((n.benchmark or {}).get("renewal") or {}).get("limit"),
                "remaining_today": ((n.benchmark or {}).get("renewal") or {}).get(
                    "remaining"
                ),
                "earned_acp": Decimal(earnings.get(n.id, 0)).scaleb(-2),
                "price_eur": n.price_eur,
                "current_eur": price_for(n),
                "floor_eur": (n.benchmark or {}).get("floor") if n.price_eur else None,
                "trading_enabled": get_settings().ff_compute_orders,
                "metrics": n.metrics,
                "model": (n.benchmark or {}).get("model"),
                "loads": (n.benchmark or {}).get("loads") or [],
                "seen_at": n.seen_at,
                "online": bool(
                    n.enabled
                    and not n.paused
                    and n.seen_at
                    and n.seen_at > now() - timedelta(seconds=90)
                ),
                **await _reassembly_fields(s, n),
                "verified_jobs": count,
                "estimated_acp": Decimal(total or 0).scaleb(-2),
            }
        )
    return listed


async def _reassembly_fields(s, node):
    from app.services.compute_consent import view as consent_view
    from app.services.compute_consent import current
    from app.services.compute_reassembly import node_view

    consent = await current(s, node.owner_id)
    return node_view(node, bool(consent_view(consent)["accepted"]))


async def revoke(s, user, key):
    row = await s.scalar(
        select(Node)
        .where(Node.id == str(key), Node.owner_id == str(user))
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Node not found")
    row.enabled = False
    row.price_eur = None
    await s.execute(
        update(ComputeOrder)
        .where(
            ComputeOrder.node_id == str(key),
            ComputeOrder.status.in_(("queued", "running")),
        )
        .values(deadline=now())
    )
    await s.execute(
        update(Job)
        .where(Job.node_id == str(key), Job.status == "running")
        .values(lease_until=now())
    )


async def authenticate(s, key, token):
    node = await s.scalar(select(Node).where(Node.id == str(key)).with_for_update())
    if (
        not node
        or not node.enabled
        or not secrets.compare_digest(node.token_digest, digest(token))
    ):
        raise HTTPException(403, "Invalid node credential")
    return node


async def enqueue(s, user, key):
    await s.execute(
        insert(Job)
        .values(
            id=str(key),
            requester_id=str(user),
            created_at=now(),
            status="queued",
            attempts=0,
        )
        .on_conflict_do_nothing(index_elements=[Job.id])
    )
    return await read(s, user, key)


async def read(s, user, key):
    job = await s.scalar(
        select(Job).where(Job.id == str(key), Job.requester_id == str(user))
    )
    if not job:
        raise HTTPException(404, "Job not found")
    return job


async def expire(s):
    stamp = now()
    rows = list(
        await s.scalars(
            select(Job)
            .where(Job.status == "running", Job.lease_until <= stamp)
            .with_for_update(skip_locked=True)
        )
    )
    for job in rows:
        remember_failure(job, job.node_id)
        job.result = None
        job.lease_id = None
        job.lease_until = None
        job.status = "queued" if job_attempts_left(job) else "failed"
    await s.flush()


async def claim(s, node):
    from app.services.compute_dijkstra import choose, mark_assigned
    from app.services.compute_owner import accepts_new_jobs, consume_job_slot
    from app.services.compute_reassembly import before_assign

    if not await before_assign(s):
        return None
    if not accepts_new_jobs(node):
        return None
    if await s.scalar(select(active(node.id))):
        return None
    from app.services.compute_status import splice_active

    if await s.scalar(select(splice_active(node.id))):
        return None
    if await s.scalar(
        select(ComputeOrder.id).where(
            ComputeOrder.node_id == node.id,
            ComputeOrder.status.in_(("queued", "running")),
        )
    ):
        return None
    stamp = now()
    if not node.seen_at or node.seen_at <= stamp - timedelta(seconds=90):
        raise HTTPException(409, "Send a fresh heartbeat")
    expired = (Job.status == "running") & (Job.lease_until <= stamp)
    await expire(s)
    running = await s.scalar(
        select(Job.id).where(
            Job.node_id == node.id, Job.status == "running", Job.lease_until > stamp
        )
    )
    if running:
        return None
    jobs = list(
        await s.scalars(
            select(Job)
            .where(or_(Job.status == "queued", expired), Job.attempts < 3)
            .order_by(Job.created_at, Job.id)
            .with_for_update(skip_locked=True)
        )
    )
    job = None
    for candidate in jobs:
        exclude = set(tried_of(candidate))
        winner = await choose(s, optional=False, exclude=exclude)
        if winner is None and exclude:
            winner = await choose(s, optional=False)
        if winner and str(winner.id) == str(node.id):
            job = candidate
            break
    if not job:
        return None
    job.node_id = node.id
    job.lease_id = str(uuid4())
    job.lease_until = stamp + timedelta(seconds=60)
    job.status = "running"
    job.attempts += 1
    job.result = None
    consume_job_slot(node)
    mark_assigned(node)
    await s.flush()
    return {
        "id": job.id,
        "lease_id": job.lease_id,
        "lease_until": job.lease_until,
        "text": SAMPLE,
    }


async def complete(s, node, key, result):
    job = await s.scalar(
        select(Job)
        .where(
            Job.id == str(key),
            Job.node_id == node.id,
            Job.lease_id == str(result.lease_id),
        )
        .with_for_update()
    )
    if (
        not job
        or job.status not in ("running", "verified")
        or (job.status == "running" and job.lease_until <= now())
    ):
        raise HTTPException(409, "Lease lost")
    if job.status == "verified":
        return job
    if result.counts != word_counts(SAMPLE):
        remember_failure(job, node.id)
        job.result = None
        job.lease_id = None
        job.lease_until = None
        job.status = "queued" if job_attempts_left(job) else "failed"
    else:
        job.status = "verified"
        collect_job_result(job, result.counts)
        # Pilot sample jobs stay estimate-only. Ledger ACP is not paid for the sample,
        # for presence, or for waiting in reserve.
        (share,) = allocate([QuoteLine(str(node.owner_id), "compute", 100)])
        job.reward = {
            "estimate_only": True,
            "gross_units": share.charge,
            "fee_units": share.platform_fee,
            "net_units": share.payout,
        }
    await s.flush()
    return job
