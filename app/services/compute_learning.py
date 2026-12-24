"""Coordinator-governed continuous learning. Nodes do not rewrite themselves."""

from __future__ import annotations

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.db.models import (
    AIModelOrder,
    ComputeJob,
    ComputeLearningOutcome,
    ComputeLearningState,
    ComputeModelCheck,
    ComputeNode,
    ComputeOrder,
)
from app.services.compute_clock import now
from app.services.compute_internet_models import latest_check, latest_check_for_model
from app.services.compute_models import normalize

STATE_ID = "00000000-0000-0000-0000-000000000133"
DROP = 0.05
MIN_SAMPLES = 1

GOVERNANCE = {
    "reads_personal_files": False,
    "rewrites_node_agent": False,
    "self_propagating_install": False,
    "scans_local_network": False,
    "scans_owner_files": False,
    "talks_only_to_ancap": True,
    "silent_download": False,
    "coordinator_governed": True,
}


def _quality(rows: list[ComputeLearningOutcome]) -> dict:
    total = len(rows)
    if total == 0:
        return {
            "samples": 0,
            "success_rate": None,
            "refuse_rate": None,
            "repeat_rate": None,
            "avg_latency_ms": None,
            "score": None,
        }
    success = sum(1 for row in rows if row.success)
    refused = sum(1 for row in rows if row.refused)
    repeated = sum(1 for row in rows if row.repeated)
    latencies = [row.latency_ms for row in rows if row.latency_ms is not None]
    success_rate = success / total
    refuse_rate = refused / total
    repeat_rate = repeated / total
    score = success_rate - refuse_rate - (0.25 * repeat_rate)
    return {
        "samples": total,
        "success_rate": round(success_rate, 4),
        "refuse_rate": round(refuse_rate, 4),
        "repeat_rate": round(repeat_rate, 4),
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "score": round(score, 4),
    }


async def state(session) -> ComputeLearningState:
    row = await session.get(ComputeLearningState, STATE_ID)
    if row is None:
        row = ComputeLearningState(id=STATE_ID, updated_at=now())
        session.add(row)
        await session.flush()
    return row


async def _seen(session, kind: str, ref_id: str) -> bool:
    found = await session.scalar(
        select(ComputeLearningOutcome.id).where(
            ComputeLearningOutcome.kind == kind,
            ComputeLearningOutcome.ref_id == str(ref_id),
        )
    )
    return found is not None


async def collect(session) -> int:
    added = 0
    jobs = list(
        await session.scalars(
            select(ComputeJob).where(ComputeJob.status.in_(("verified", "failed")))
        )
    )
    for job in jobs:
        if await _seen(session, "job", job.id):
            continue
        session.add(
            ComputeLearningOutcome(
                id=str(uuid4()),
                kind="job",
                ref_id=str(job.id),
                success=job.status == "verified",
                refused=job.status == "failed",
                repeated=int(job.attempts or 0) > 1,
                latency_ms=None,
                model=None,
                collected_at=now(),
            )
        )
        added += 1
    orders = list(
        await session.scalars(
            select(ComputeOrder).where(ComputeOrder.status.in_(("paid", "refunded")))
        )
    )
    for order in orders:
        if await _seen(session, "order", order.id):
            continue
        node = await session.get(ComputeNode, order.node_id)
        latency = None
        model = None
        if node is not None:
            latency = (node.benchmark or {}).get("latency_ms")
            model = (order.terms or {}).get("model") or (node.benchmark or {}).get(
                "model"
            )
        session.add(
            ComputeLearningOutcome(
                id=str(uuid4()),
                kind="order",
                ref_id=str(order.id),
                success=order.status == "paid",
                refused=order.status == "refunded",
                repeated=False,
                latency_ms=int(latency) if isinstance(latency, int) else None,
                model=model,
                collected_at=now(),
            )
        )
        added += 1
    marketplace = list(
        await session.scalars(
            select(AIModelOrder).where(AIModelOrder.status.in_(("paid", "refunded")))
        )
    )
    for order in marketplace:
        if await _seen(session, "market", order.quote_id):
            continue
        session.add(
            ComputeLearningOutcome(
                id=str(uuid4()),
                kind="market",
                ref_id=str(order.quote_id),
                success=order.status == "paid",
                refused=order.status == "refunded",
                repeated=False,
                latency_ms=None,
                model=None,
                collected_at=now(),
            )
        )
        added += 1
    await session.flush()
    return added


async def outcomes(session) -> list[ComputeLearningOutcome]:
    return list(await session.scalars(select(ComputeLearningOutcome)))


async def propose(session, source: str, model: str) -> dict:
    source, model = normalize(source, model)
    check = await latest_check(session, source, model)
    if check is None:
        check = await latest_check_for_model(session, model)
    if check is None or not check.passed:
        raise HTTPException(409, "Candidate requires a passed source, license, and safety check")
    row = await state(session)
    row.candidate_source = source
    row.candidate_model = model
    row.updated_at = now()
    await session.flush()
    return view(row)


async def _passed_candidate(session, source: str | None, model: str | None) -> bool:
    if not source or not model:
        return False
    check = await latest_check(session, source, model)
    if check is None:
        check = await latest_check_for_model(session, model)
    return bool(check and check.passed)


def view(row: ComputeLearningState) -> dict:
    return {
        "live_source": row.live_source,
        "live_model": row.live_model,
        "previous_model": row.previous_model,
        "candidate_source": row.candidate_source,
        "candidate_model": row.candidate_model,
        "quality": row.quality,
        "baseline_quality": row.baseline_quality,
        "last_cycle": row.last_cycle,
        "rolled_out_at": row.rolled_out_at,
        "updated_at": row.updated_at,
        **GOVERNANCE,
    }


async def current_view(session) -> dict:
    row = await session.get(ComputeLearningState, STATE_ID)
    if row is None:
        return {
            "live_source": None,
            "live_model": None,
            "previous_model": None,
            "candidate_source": None,
            "candidate_model": None,
            "quality": None,
            "baseline_quality": None,
            "last_cycle": None,
            "rolled_out_at": None,
            "updated_at": None,
            **GOVERNANCE,
        }
    return view(row)


async def tick(session) -> dict:
    collected = await collect(session)
    rows = await outcomes(session)
    quality = _quality(rows)
    current = await state(session)
    action = "measured"
    if not current.candidate_model:
        latest_passed = await session.scalar(
            select(ComputeModelCheck)
            .where(ComputeModelCheck.passed.is_(True))
            .order_by(ComputeModelCheck.checked_at.desc())
        )
        if latest_passed and latest_passed.model != current.live_model:
            current.candidate_source = latest_passed.source
            current.candidate_model = latest_passed.model
    candidate_ok = await _passed_candidate(
        session, current.candidate_source, current.candidate_model
    )
    if current.candidate_model and not candidate_ok:
        current.candidate_source = None
        current.candidate_model = None
        action = "rejected_failed_check"
    elif current.candidate_model and candidate_ok:
        live_score = (current.quality or {}).get("score")
        candidate_score = quality.get("score")
        comparable = quality.get("samples", 0) >= MIN_SAMPLES
        better_or_first = current.live_model is None or (
            comparable
            and candidate_score is not None
            and (live_score is None or candidate_score >= live_score)
        )
        if better_or_first:
            current.previous_source = current.live_source
            current.previous_model = current.live_model
            current.live_source = current.candidate_source
            current.live_model = current.candidate_model
            current.candidate_source = None
            current.candidate_model = None
            current.baseline_quality = quality
            current.rolled_out_at = now()
            action = "rolled_out"
        else:
            action = "held_candidate"
    elif current.live_model and current.baseline_quality:
        baseline = current.baseline_quality.get("score")
        score = quality.get("score")
        if (
            baseline is not None
            and score is not None
            and quality.get("samples", 0) >= MIN_SAMPLES
            and score < baseline - DROP
        ):
            current.live_source = current.previous_source
            current.live_model = current.previous_model
            current.previous_source = None
            current.previous_model = None
            current.baseline_quality = quality
            action = "rolled_back"
    if current.live_model:
        live_check = await latest_check(
            session, current.live_source or "", current.live_model
        )
        if live_check is None:
            live_check = await latest_check_for_model(session, current.live_model)
        if live_check is not None and not live_check.passed:
            current.live_source = current.previous_source
            current.live_model = current.previous_model
            action = "cleared_failed_live"
    current.quality = quality
    current.last_cycle = {
        "collected": collected,
        "action": action,
        "quality": quality,
        "at": now().isoformat(),
        **GOVERNANCE,
    }
    current.updated_at = now()
    await session.flush()
    payload = view(current)
    payload["collected"] = collected
    payload["action"] = action
    return payload
