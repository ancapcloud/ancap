"""Two workers evaluate disjoint hidden units on a fixed public vector. No escrow."""

from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select, update

from app.db.models import ComputeNode as Node
from app.db.models import ComputeTrial as Trial
from app.services.compute_clock import now


def reference():
    # Fixed x=(3,2,1), four ReLU hidden units and a linear readout.
    x = (3, 2, 1)
    weights = ((1, 2, -1), (-1, 1, 2), (2, -1, 1), (0, 1, -3))
    h = [max(0, sum(a * b for a, b in zip(w, x, strict=True))) for w in weights]
    return (h[0] * 2 + h[1], h[2] + 3 * h[3])


async def start(s, user):
    from app.services.compute_health_reserve import is_reserved, optional_allowed
    from app.services.compute_status import idle, ready

    if not await optional_allowed(s):
        raise HTTPException(409, "Health reserve is thin")
    pair = []
    for _ in range(2):
        query = select(Node).where(
            Node.enabled,
            Node.metrics["ai_trial"].as_boolean().is_(True),
            Node.price_eur.is_(None),
            Node.seen_at > now() - timedelta(seconds=90),
            idle(),
        )
        if pair:
            query = query.where(Node.owner_id != pair[0].owner_id)
        candidates = await s.scalars(query.order_by(Node.seen_at.desc(), Node.id))
        chosen = None
        for candidate in candidates:
            if not ready(candidate) or is_reserved(candidate):
                continue
            row = await s.scalar(
                query.where(Node.id == candidate.id)
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
            if row and ready(row) and not is_reserved(row):
                chosen = row
                break
        if not chosen:
            break
        pair.append(chosen)
    if len(pair) != 2:
        raise HTTPException(409, "Two opted-in workers with different owners required")
    from app.services.compute_owner import consume_job_slot

    if not all(consume_job_slot(node) for node in pair):
        raise HTTPException(409, "Two opted-in workers with different owners required")
    trial = Trial(
        requester_id=str(user),
        first_id=pair[0].id,
        second_id=pair[1].id,
        deadline=now() + timedelta(seconds=90),
        status="running",
        parts={},
    )
    s.add(trial)
    await s.flush()
    return trial


async def read(s, user, key):
    row = await s.scalar(
        select(Trial)
        .where(Trial.id == str(key), Trial.requester_id == str(user))
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Trial not found")
    if row.status == "running" and row.deadline <= now():
        row.status = "expired"
    return row


async def claim(s, node):
    row = await s.scalar(
        select(Trial)
        .where(
            Trial.status == "running",
            Trial.deadline > now(),
            or_(Trial.first_id == node.id, Trial.second_id == node.id),
        )
        .with_for_update()
    )
    if not row:
        return None
    part = "0" if row.first_id == node.id else "1"
    if part in row.parts:
        return None
    lease = str(uuid4())
    row.parts = {**row.parts, part: {"lease": lease}}
    return {
        "kind": "relu_" + part,
        "id": row.id,
        "lease_id": lease,
        "lease_until": row.deadline,
        "text": "3 2 1",
    }


async def submit(s, node, key, body):
    row = await s.scalar(
        select(Trial)
        .where(
            Trial.id == str(key),
            or_(Trial.first_id == node.id, Trial.second_id == node.id),
        )
        .with_for_update()
    )
    if not row:
        return None
    part = "0" if row.first_id == node.id else "1"
    state = row.parts.get(part, {})
    if state.get("lease") != str(body.lease_id) or row.deadline <= now():
        raise HTTPException(409, "Invalid trial lease")
    if row.status == "running" and "value" not in state:
        expected = reference()
        if body.counts != {"value": expected[int(part)]}:
            row.status = "failed"
        else:
            row.parts = {**row.parts, part: {**state, "value": body.counts["value"]}}
            if all("value" in row.parts.get(i, {}) for i in ("0", "1")):
                row.result = sum(p["value"] for p in row.parts.values())
                row.status = "verified" if row.result == sum(expected) else "failed"
    return {"status": row.status}


async def expire(s):
    await s.execute(
        update(Trial)
        .where(Trial.status == "running", Trial.deadline <= now())
        .values(status="expired")
    )
