"""ANCAP-funded classroom splicing task for consented, idle compute nodes."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    ComputeGrant,
    ComputeJob,
    ComputeNode,
    ComputeOrder,
    ComputeSpliceAttempt,
    ComputeSpliceRun,
    LedgerEventTypeEnum,
)
from app.schemas.compute import Inference
from app.services import (
    compute_consent,
    compute_health_reserve as health_reserve,
    ledger,
    pc_provider,
    splice_biology,
)
from app.services.ai_spendable import spendable
from app.services.compute_clock import now
from app.services.compute_owner import accepts_new_jobs, consume_job_slot
from app.services.compute_status import ACTIVE, device, ready, splice_active
from app.services.compute_trial_state import active as trial_active

GRANT_ID = str(
    uuid5(NAMESPACE_URL, "https://ancap.cloud/compute/grants/splice-shortened-protein")
)
BUDGET = Decimal("100000")
PURPOSE = (
    "ANCAP compute to solve and check the classroom splicing task "
    "«Загадка укороченного белка»."
)
OPEN = ("queued", "running")


def grant_values() -> dict:
    return {
        "id": GRANT_ID,
        "task_id": splice_biology.TASK_ID,
        "sponsor": "ANCAP",
        "purpose": PURPOSE,
        "budget_acp": BUDGET,
        "funded_acp": Decimal(0),
        "paid_acp": Decimal(0),
        "public_chat_free": True,
        "created_at": now(),
    }


async def get_grant(session, *, lock: bool = False) -> ComputeGrant:
    query = select(ComputeGrant).where(ComputeGrant.id == GRANT_ID)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    grant = await session.scalar(query)
    if grant is None:
        await session.execute(
            insert(ComputeGrant).values(**grant_values()).on_conflict_do_nothing()
        )
        grant = await session.scalar(query)
    return grant


def _amount(value) -> str:
    return format(Decimal(value).quantize(Decimal("0.01")), "f")


def grant_view(grant: ComputeGrant) -> dict:
    return {
        "id": str(grant.id),
        "task_id": grant.task_id,
        "title": splice_biology.TITLE,
        "sponsor": grant.sponsor,
        "purpose": grant.purpose,
        "budget_acp": _amount(grant.budget_acp),
        "budget_eur": _amount(Decimal(grant.budget_acp) / Decimal(100)),
        "funded_acp": _amount(grant.funded_acp),
        "paid_acp": _amount(grant.paid_acp),
        "remaining_budget_acp": _amount(
            Decimal(grant.budget_acp) - Decimal(grant.paid_acp)
        ),
        "funding_status": (
            "funded"
            if grant.funded_acp == grant.budget_acp
            else "partially_funded"
            if grant.funded_acp > 0
            else "unfunded"
        ),
        "accounting_rate": "1 EUR = 100 ACP",
        "public_chat_free": grant.public_chat_free,
        "payment_condition": "verified node answer only",
        "created_at": grant.created_at,
    }


async def fund(session, operator: str) -> dict:
    """Move only existing ANCAP platform funds into this grant's escrow."""
    grant = await get_grant(session, lock=True)
    missing = Decimal(grant.budget_acp) - Decimal(grant.funded_acp)
    if missing == 0:
        return grant_view(grant)
    source, balance = await spendable(session, "system", PLATFORM_ACCOUNT_OWNER_ID)
    if balance < missing:
        raise HTTPException(402, "Insufficient existing ANCAP funds for this grant")
    escrow = await ledger.get_or_create_account(session, "compute_grant", UUID(GRANT_ID))
    await ledger.append_event(
        session,
        LedgerEventTypeEnum.transfer,
        "ACP",
        missing,
        src_account_id=source.id,
        dst_account_id=escrow.id,
        metadata={
            "type": "compute_grant_funding",
            "grant_id": GRANT_ID,
            "task_id": grant.task_id,
            "operator_id": str(operator),
        },
    )
    grant.funded_acp = Decimal(grant.funded_acp) + missing
    await session.flush()
    return grant_view(grant)


async def settle(session, operator: str, attempt_id, amount: Decimal) -> dict:
    from app.services.marketplace_quote import QuoteLine, allocate

    grant = await get_grant(session, lock=True)
    attempt = await session.scalar(
        select(ComputeSpliceAttempt)
        .join(ComputeSpliceRun, ComputeSpliceRun.id == ComputeSpliceAttempt.run_id)
        .where(
            ComputeSpliceAttempt.id == str(attempt_id),
            ComputeSpliceRun.grant_id == grant.id,
        )
        .with_for_update(of=ComputeSpliceAttempt)
    )
    if attempt is None:
        raise HTTPException(404, "Attempt not found")
    if (
        attempt.status != "verified"
        or not attempt.answer
        or not (attempt.comparison or {}).get("matches")
        or not splice_biology.compare(attempt.answer)["matches"]
    ):
        raise HTTPException(409, "Only a verified node answer can be paid")
    if attempt.paid_acp > 0:
        if Decimal(attempt.paid_acp) == amount:
            return attempt_view(attempt)
        raise HTTPException(409, "Attempt already paid")
    if amount <= 0 or amount != amount.quantize(Decimal("0.01")):
        raise HTTPException(422, "Invalid payment amount")
    if Decimal(grant.paid_acp) + amount > Decimal(grant.budget_acp):
        raise HTTPException(409, "Grant budget exceeded")
    escrow, balance = await spendable(session, "compute_grant", GRANT_ID)
    if balance < amount or Decimal(grant.paid_acp) + amount > Decimal(grant.funded_acp):
        raise HTTPException(402, "Grant has insufficient funded ACP")
    (share,) = allocate(
        [QuoteLine(str(attempt.owner_id), "compute", int(amount * 100))]
    )
    metadata = {
        "type": "compute_grant_payout",
        "grant_id": GRANT_ID,
        "task_id": grant.task_id,
        "attempt_id": str(attempt.id),
        "node_id": str(attempt.node_id),
        "operator_id": str(operator),
    }
    owner = await ledger.get_or_create_account(session, "user", UUID(str(attempt.owner_id)))
    await ledger.append_event(
        session,
        LedgerEventTypeEnum.transfer,
        "ACP",
        Decimal(share.payout).scaleb(-2),
        src_account_id=escrow.id,
        dst_account_id=owner.id,
        metadata={**metadata, "stage": "payout"},
    )
    if share.platform_fee:
        platform = await ledger.get_or_create_account(
            session, "system", PLATFORM_ACCOUNT_OWNER_ID
        )
        await ledger.append_event(
            session,
            LedgerEventTypeEnum.fee,
            "ACP",
            Decimal(share.platform_fee).scaleb(-2),
            src_account_id=escrow.id,
            dst_account_id=platform.id,
            metadata={**metadata, "stage": "payout_fee"},
        )
    attempt.paid_acp = amount
    grant.paid_acp = Decimal(grant.paid_acp) + amount
    await session.flush()
    return attempt_view(attempt)


async def _busy(session, node, *, exclude_splice: bool = False, claiming_chat: bool = False) -> bool:
    stamp = now()
    if await session.scalar(select(trial_active(node.id))):
        return True
    if await session.scalar(
        select(ComputeOrder.id)
        .where(ComputeOrder.node_id == node.id, ComputeOrder.status.in_(ACTIVE))
        .limit(1)
    ):
        return True
    if await session.scalar(
        select(ComputeJob.id)
        .where(
            ComputeJob.node_id == node.id,
            ComputeJob.status == "running",
            ComputeJob.lease_until > stamp,
        )
        .limit(1)
    ):
        return True
    if any(
        isinstance(row, dict) and row.get("status") == "running"
        for row in (node.benchmark or {}).get("loads") or []
    ):
        return True
    if claiming_chat:
        if await pc_provider.busy(node, include_chat=False):
            return True
    elif await pc_provider.busy(node):
        return True
    if not exclude_splice and await session.scalar(
        select(ComputeSpliceAttempt.id)
        .where(
            ComputeSpliceAttempt.node_id == node.id,
            ComputeSpliceAttempt.status.in_(OPEN),
            ComputeSpliceAttempt.deadline > stamp,
        )
        .limit(1)
    ):
        return True
    return False


async def _customer_waiting(session, node) -> bool:
    """Whether customer work is assigned to this node or needs it from the queue."""
    from app.services.compute_status import idle

    stamp = now()
    if await session.scalar(select(trial_active(node.id))):
        return True
    if await session.scalar(
        select(ComputeOrder.id)
        .where(ComputeOrder.node_id == node.id, ComputeOrder.status.in_(ACTIVE))
        .limit(1)
    ):
        return True
    if await session.scalar(
        select(ComputeJob.id)
        .where(
            ComputeJob.node_id == node.id,
            ComputeJob.status == "running",
            ComputeJob.lease_until > stamp,
        )
        .limit(1)
    ):
        return True
    if await pc_provider.busy(node):
        return True

    queued = await session.scalar(
        select(ComputeJob.id)
        .where(
            ComputeJob.status == "queued",
            ComputeJob.attempts < 3,
            # Older abandoned queue entries must not block this task forever.
            ComputeJob.created_at > stamp - timedelta(minutes=5),
        )
        .limit(1)
    )
    if queued:
        others = list(
            await session.scalars(
                select(ComputeNode).where(
                    ComputeNode.enabled,
                    ComputeNode.id != node.id,
                    ComputeNode.paused.is_(False),
                    ComputeNode.seen_at > stamp - timedelta(seconds=90),
                    idle(),
                    ~splice_active(ComputeNode.id),
                )
            )
        )
        consented = await compute_consent.accepted_owner_ids(session)
        if not any(
            str(other.owner_id) in consented and accepts_new_jobs(other)
            for other in others
        ):
            return True
    return False


async def yield_node(session, node_id) -> bool:
    """Cancel background splicing work so a customer request can use the node."""
    rows = list(
        await session.scalars(
            select(ComputeSpliceAttempt)
            .where(
                ComputeSpliceAttempt.node_id == str(node_id),
                ComputeSpliceAttempt.status.in_(OPEN),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    for row in rows:
        row.status = "cancelled"
        row.completed_at = now()
    for run_id in {str(row.run_id) for row in rows}:
        run = await session.get(ComputeSpliceRun, run_id)
        await _refresh_run(session, run)
    if rows:
        await session.flush()
    return bool(rows)


async def _model(session, node, *, exclude_splice: bool = False):
    from app.services.compute_internet_models import require_runnable

    metrics = node.metrics or {}
    if (
        not node.enabled
        or node.paused
        or (node.platform or "computer") != "computer"
        or not node.seen_at
        or node.seen_at <= now() - timedelta(seconds=90)
        or metrics.get("catalog_v2") is not True
        or metrics.get("preemptible") is not True
        or not ready(node)
    ):
        return None
    # Wait for a fresh heartbeat after previous background work before starting
    # another splicing task.
    if "background_baseline" in metrics:
        return None
    consent = await compute_consent.current(session, str(node.owner_id))
    if not compute_consent.view(consent)["accepted"]:
        return None
    if await _busy(session, node, exclude_splice=exclude_splice):
        return None
    if await _customer_waiting(session, node):
        return None
    rows = [
        row
        for row in metrics.get("models") or []
        if isinstance(row, dict)
        and row.get("id")
        and row.get("source") in ("ollama", "huggingface", "openai")
    ]
    rows.sort(key=lambda row: (row["id"] != "qwen2.5:3b", row["id"]))
    for row in rows:
        name = row["id"].lower()
        if "embed" in name or name.endswith("-cloud") or ":cloud" in name:
            continue
        selected = device(node, "local", row["id"])
        if not selected:
            continue
        try:
            await require_runnable(session, node, row["id"])
        except HTTPException:
            continue
        return {"model": row["id"], "source": row["source"], "device": selected}
    return None


async def _refresh_run(session, run: ComputeSpliceRun) -> None:
    await session.flush()
    await session.scalar(
        select(ComputeSpliceRun.id)
        .where(ComputeSpliceRun.id == run.id)
        .with_for_update()
    )
    attempts = list(
        await session.scalars(
            select(ComputeSpliceAttempt).where(ComputeSpliceAttempt.run_id == run.id)
        )
    )
    if not attempts:
        return
    if any(a.status in OPEN for a in attempts):
        run.status = "running"
    elif any(a.status == "verified" for a in attempts):
        run.status = "verified"
    elif any(a.answer is not None for a in attempts):
        run.status = "completed_without_match"
    else:
        run.status = "no_answer"


async def expire(session) -> None:
    stamp = now()
    rows = list(
        await session.scalars(
            select(ComputeSpliceAttempt)
            .where(
                ComputeSpliceAttempt.status.in_(OPEN),
                ComputeSpliceAttempt.deadline <= stamp,
            )
            .with_for_update()
        )
    )
    run_ids = set()
    for row in rows:
        row.status = "expired"
        row.completed_at = stamp
        run_ids.add(str(row.run_id))
    for run_id in run_ids:
        run = await session.get(ComputeSpliceRun, run_id)
        await _refresh_run(session, run)


async def start(session) -> dict:
    from app.services.compute_reassembly import coordinator_available

    # Node work locks nodes before the grant; use the same order here.
    nodes = list(
        await session.scalars(
            select(ComputeNode)
            .where(ComputeNode.enabled)
            .order_by(ComputeNode.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    grant = await get_grant(session, lock=True)
    await expire(session)
    existing = await session.scalar(
        select(ComputeSpliceRun.id)
        .where(
            ComputeSpliceRun.grant_id == grant.id,
            ComputeSpliceRun.status == "running",
        )
        .limit(1)
    )
    if existing:
        raise HTTPException(409, "A splicing task run is already active")
    stamp = now()
    run = ComputeSpliceRun(
        id=str(uuid4()),
        grant_id=grant.id,
        status="running",
        prompt=splice_biology.PROMPT,
        reference=splice_biology.reference(),
        created_at=stamp,
    )
    session.add(run)
    await session.flush()
    chosen = []
    if coordinator_available():
        reserve = await health_reserve.refresh(session)
        remainder = reserve["remainder_ids"]
        reserved = reserve["reserved_ids"]
        for group in (remainder, reserved):
            for node in nodes:
                if str(node.id) not in group:
                    continue
                selected = await _model(session, node)
                if selected:
                    chosen.append((node, selected))
            # Use reserve nodes only when no unreserved node can run the task.
            if chosen:
                break
    for node, selected in chosen:
        session.add(
            ComputeSpliceAttempt(
                id=str(uuid4()),
                run_id=run.id,
                node_id=str(node.id),
                owner_id=str(node.owner_id),
                **selected,
                status="queued",
                deadline=stamp + timedelta(minutes=5),
                paid_acp=Decimal(0),
                created_at=stamp,
            )
        )
    if not chosen:
        run.status = "no_suitable_node"
        run.detail = (
            "No consented, benchmarked, idle node with an installed suitable model "
            "and an agent that supports yielding to customer requests is available."
            if coordinator_available()
            else "Compute coordinator is unavailable."
        )
    await session.flush()
    return await run_view(session, run)


def attempt_view(row: ComputeSpliceAttempt) -> dict:
    return {
        "id": str(row.id),
        "node_id": str(row.node_id),
        "model": row.model,
        "source": row.source,
        "device": row.device,
        "status": row.status,
        "answer": row.answer,
        "comparison": row.comparison,
        "paid_acp": _amount(row.paid_acp or 0),
        "deadline": row.deadline,
        "completed_at": row.completed_at,
    }


async def run_view(session, run: ComputeSpliceRun) -> dict:
    attempts = list(
        await session.scalars(
            select(ComputeSpliceAttempt)
            .where(ComputeSpliceAttempt.run_id == run.id)
            .order_by(ComputeSpliceAttempt.node_id)
        )
    )
    return {
        "id": str(run.id),
        "grant_id": str(run.grant_id),
        "status": run.status,
        "detail": run.detail,
        "created_at": run.created_at,
        "attempts": [attempt_view(row) for row in attempts],
    }


async def overview(session) -> dict:
    grant = await get_grant(session, lock=True)
    await expire(session)
    runs = list(
        await session.scalars(
            select(ComputeSpliceRun)
            .where(ComputeSpliceRun.grant_id == grant.id)
            .order_by(ComputeSpliceRun.created_at.desc())
            .limit(20)
        )
    )
    return {
        "grant": grant_view(grant),
        "reference": splice_biology.reference(),
        "runs": [await run_view(session, run) for run in runs],
    }


async def claim(session, node, *, live: bool = True):
    # Most polling requests have no splicing work; avoid locking the grant then.
    pending = await session.scalar(
        select(ComputeSpliceAttempt.id)
        .where(
            ComputeSpliceAttempt.node_id == node.id,
            ComputeSpliceAttempt.status.in_(OPEN),
        )
        .limit(1)
    )
    if not pending:
        return False, None
    await get_grant(session, lock=True)
    await expire(session)
    attempt = await session.scalar(
        select(ComputeSpliceAttempt)
        .where(
            ComputeSpliceAttempt.node_id == node.id,
            ComputeSpliceAttempt.status.in_(OPEN),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt is None:
        return False, None
    if await _customer_waiting(session, node):
        await yield_node(session, node.id)
        return False, None
    if attempt.status == "running":
        return True, None
    run = await session.get(ComputeSpliceRun, attempt.run_id)
    consent = await compute_consent.current(session, str(node.owner_id))
    if (
        not compute_consent.view(consent)["accepted"]
        or str(node.owner_id) != str(attempt.owner_id)
    ):
        attempt.status = "cancelled"
        attempt.completed_at = now()
        await _refresh_run(session, run)
        return False, None
    if not live:
        return True, None
    if not ready(node) or await _busy(session, node, exclude_splice=True):
        # Release the node so customer work keeps priority.
        await yield_node(session, node.id)
        return False, None
    selected = await _model(session, node, exclude_splice=True)
    if not selected:
        return True, None
    # Use the model checked now, which is installed on this node.
    attempt.model = selected["model"]
    attempt.source = selected["source"]
    attempt.device = selected["device"]
    if not consume_job_slot(node):
        return True, None
    stamp = now()
    attempt.status = "running"
    attempt.lease_id = str(uuid4())
    attempt.deadline = stamp + timedelta(minutes=3)
    metrics = node.metrics or {}
    # Customers can preempt this work, so admission uses the capacity measured
    # before background inference started.
    node.metrics = {
        **metrics,
        "background_baseline": {
            "until": attempt.deadline.isoformat(),
            **{
                key: metrics.get(key)
                for key in ("cpu_percent", "ram_used_mb", "gpu_percent")
            },
        },
    }
    await session.flush()
    return True, {
        "kind": "local",
        "device": attempt.device,
        "model": attempt.model,
        "source": attempt.source,
        "id": str(attempt.id),
        "lease_id": str(attempt.lease_id),
        "lease_until": attempt.deadline,
        "text": run.prompt,
        "preemptible": True,
    }


async def submit(session, node, key, body):
    attempt = await session.scalar(
        select(ComputeSpliceAttempt).where(
            ComputeSpliceAttempt.id == str(key),
            ComputeSpliceAttempt.node_id == node.id,
        )
    )
    if attempt is None:
        return None
    await get_grant(session, lock=True)
    attempt = await session.scalar(
        select(ComputeSpliceAttempt)
        .where(ComputeSpliceAttempt.id == str(key))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not attempt.lease_id or str(attempt.lease_id) != str(body.lease_id):
        raise HTTPException(409, "Lease lost")
    if not isinstance(body, Inference):
        raise HTTPException(422, "Expected an inference answer")
    answer = body.answer.strip()
    if not answer or "\x00" in answer or body.device != attempt.device:
        raise HTTPException(422, "Invalid inference")
    if attempt.status in ("verified", "mismatch"):
        if attempt.answer == answer:
            return {"status": attempt.status}
        raise HTTPException(409, "Answer already recorded")
    if attempt.status == "cancelled":
        return {"status": "cancelled"}
    if attempt.status != "running" or attempt.deadline <= now():
        raise HTTPException(409, "Lease lost")
    if await _customer_waiting(session, node):
        await yield_node(session, node.id)
        return {"status": "cancelled"}
    consent = await compute_consent.current(session, str(node.owner_id))
    run = await session.get(ComputeSpliceRun, attempt.run_id)
    if (
        not compute_consent.view(consent)["accepted"]
        or str(node.owner_id) != str(attempt.owner_id)
    ):
        attempt.status = "cancelled"
    else:
        comparison = splice_biology.compare(answer)
        attempt.answer = answer
        attempt.comparison = comparison
        attempt.status = "verified" if comparison["matches"] else "mismatch"
    attempt.completed_at = now()
    await _refresh_run(session, run)
    await session.flush()
    return {"status": attempt.status}


async def lease_status(session, node, key) -> dict:
    attempt = await session.scalar(
        select(ComputeSpliceAttempt).where(
            ComputeSpliceAttempt.id == str(key),
            ComputeSpliceAttempt.node_id == node.id,
        )
    )
    if attempt is None:
        raise HTTPException(404, "Attempt not found")
    if attempt.status in OPEN:
        await get_grant(session, lock=True)
        await expire(session)
        await session.refresh(attempt)
        if attempt.status in OPEN and await _customer_waiting(session, node):
            await yield_node(session, node.id)
    return {"status": attempt.status}
