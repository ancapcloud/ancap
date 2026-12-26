from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import or_, select

from app.api.deps import (
    CommittedDbSession,
    get_current_user_id,
    is_platform_admin_user,
    require_auth,
    require_platform_admin,
)
from app.config import get_settings
from app.db.models import PaidTask, PaidTaskWorker
from app.schemas.paid_tasks import (
    PaidTaskAction,
    PaidTaskAdultVerification,
    PaidTaskCreate,
    PaidTaskDecision,
    PaidTaskFund,
    PaidTaskParticipantUpdate,
    PaidTaskPause,
    PaidTaskPhotoUpload,
    PaidTaskStart,
    PaidTaskSubmit,
    PaidTaskSuggest,
    PaidTaskView,
    PaidTaskWorkerProfile,
)
from app.services import paid_tasks as svc

router = APIRouter(prefix="/paid-tasks", tags=["Paid tasks"])


def enabled():
    if not get_settings().ff_paid_tasks:
        svc.fail(404, "Paid task network is not enabled")


@router.get("/status")
async def status(session: CommittedDbSession, user: str | None = Depends(get_current_user_id)):
    if not get_settings().ff_paid_tasks:
        return {"enabled": False}
    admin = bool(user and await is_platform_admin_user(session, user))
    return {
        "enabled": True,
        "admitted": bool(user and await svc.admitted(session, user)),
        "admin": admin,
        "user_id": user,
        "paused": await svc.paused(session),
        "acp_per_eur": str(get_settings().acp_per_eur),
        "fee_percent": 5,
        "physical_city": "Köln",
    }


async def participant(
    session: CommittedDbSession,
    user: str = Depends(require_auth),
):
    enabled()
    return user


async def mutation(
    session: CommittedDbSession,
    user: str = Depends(participant),
):
    # Serialize pilot mutations to keep task, assignment and ledger lock ordering consistent.
    await svc.lock(session, "paid_tasks_mutation")
    return user


@router.get("")
async def list_tasks(session: CommittedDbSession, user: str = Depends(participant)):
    rows = (
        await session.scalars(
            select(PaidTask)
            .where(or_(PaidTask.buyer_id == user, PaidTask.worker_id == user))
            .order_by(PaidTask.created_at.desc())
            .limit(100)
        )
    ).all()
    return [await svc.view(session, t, user, details=False) for t in rows]


@router.post("", response_model=PaidTaskView)
async def create(body: PaidTaskCreate, session: CommittedDbSession, user: str = Depends(mutation)):
    t = await svc.create(session, user, body)
    return await svc.view(session, t, user)


@router.post("/suggest")
async def suggest(body: PaidTaskSuggest, session: CommittedDbSession, user: str = Depends(participant)):
    return await svc.suggest(session, user, body)


@router.get("/worker")
async def get_worker(session: CommittedDbSession, user: str = Depends(participant)):
    return {"profile": svc.worker_profile(await session.get(PaidTaskWorker, user))}


@router.put("/worker")
async def put_worker(
    body: PaidTaskWorkerProfile, session: CommittedDbSession, user: str = Depends(mutation)
):
    return {"profile": svc.worker_profile(await svc.save_worker(session, user, body))}


@router.get("/operator")
async def operator_queue(
    session: CommittedDbSession,
    user: str = Depends(require_platform_admin),
):
    enabled()
    rows = (
        await session.scalars(
            select(PaidTask)
            .where(PaidTask.status.in_(svc.OPERATOR))
            .order_by(PaidTask.created_at)
            .limit(100)
        )
    ).all()
    tasks = []
    for t in rows:
        if user == str(t.buyer_id) or user in (t.tried_workers or []):
            continue
        tasks.append(await svc.view(session, t, user, details=False))
    workers = (
        await session.scalars(select(PaidTaskWorker).order_by(PaidTaskWorker.updated_at.desc()).limit(200))
    ).all()
    return {
        "tasks": tasks,
        "workers": [
            svc.worker_profile(w)
            for w in workers
            if set(w.categories) & svc.PHYSICAL and str(w.user_id) != user
        ],
    }


@router.post("/operator/participants")
async def set_participant(
    body: PaidTaskParticipantUpdate,
    session: CommittedDbSession,
    user: str = Depends(require_platform_admin),
):
    enabled()
    await svc.lock(session, "paid_tasks_mutation")
    await svc.set_participant(session, user, body.user_id, body.admitted)
    return {"user_id": str(body.user_id), "admitted": body.admitted}


@router.post("/operator/workers/{worker_id}/verify")
async def verify_worker(
    worker_id: UUID,
    body: PaidTaskAdultVerification,
    session: CommittedDbSession,
    user: str = Depends(require_platform_admin),
):
    enabled()
    await svc.lock(session, "paid_tasks_mutation")
    if str(worker_id) == user:
        svc.fail(403, "Independent operator required")
    w = await session.get(PaidTaskWorker, str(worker_id), populate_existing=True)
    if not w:
        svc.fail(404, "Worker not found")
    if body.verified and (not w.adult_declared or w.worker_type != "human"):
        svc.fail(409, "Worker must declare adult status and work as a person")
    w.adult_verified = body.verified
    await session.flush()
    return {"profile": svc.worker_profile(w)}


@router.post("/operator/pause")
async def pause(
    body: PaidTaskPause,
    session: CommittedDbSession,
    user: str = Depends(require_platform_admin),
):
    enabled()
    await svc.lock(session, "paid_tasks_mutation")
    await svc.set_paused(session, body.paused)
    return {"paused": body.paused}


@router.get("/{task_id}", response_model=PaidTaskView)
async def get_task(task_id: UUID, session: CommittedDbSession, user: str = Depends(participant)):
    t = await svc.load(session, task_id, for_update=False)
    return await svc.view(session, t, user)


@router.post("/{task_id}/fund", response_model=PaidTaskView)
async def fund(
    task_id: UUID,
    body: PaidTaskFund,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    await svc.fund(session, t, user, body.confirmed_acp)
    return await svc.view(session, t, user)


@router.post("/{task_id}/start", response_model=PaidTaskView)
async def start(
    task_id: UUID,
    body: PaidTaskStart,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    await svc.start(session, t, user, body)
    return await svc.view(session, t, user)


@router.post("/{task_id}/submit", response_model=PaidTaskView)
async def submit(
    task_id: UUID,
    body: PaidTaskSubmit,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    await svc.submit(session, t, user, body)
    return await svc.view(session, t, user)


@router.post("/{task_id}/actions")
async def actions(
    task_id: UUID,
    body: PaidTaskAction,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    await svc.action(session, t, user, body)
    if body.action in {"decline", "withdraw"} and str(t.worker_id or "") != user:
        return {"id": str(t.id), "left": True}
    return await svc.view(session, t, user)


@router.post("/{task_id}/decision")
async def decision(
    task_id: UUID,
    body: PaidTaskDecision,
    session: CommittedDbSession,
    user: str = Depends(require_platform_admin),
):
    enabled()
    await svc.lock(session, "paid_tasks_mutation")
    t = await svc.load(session, task_id)
    await svc.decide(session, t, user, body)
    return {"id": str(t.id), "status": t.status}


@router.post("/{task_id}/photos")
async def upload(
    task_id: UUID,
    body: PaidTaskPhotoUpload,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    p = await svc.upload(session, t, user, body)
    return {"id": str(p.id), "sha256": p.sha256}


@router.get("/{task_id}/photos/{photo_id}")
async def photo(
    task_id: UUID,
    photo_id: UUID,
    session: CommittedDbSession,
    user: str = Depends(participant),
):
    t = await svc.load(session, task_id, for_update=False)
    data, kind = await svc.read_photo(session, t, user, photo_id)
    return Response(
        content=data,
        media_type=kind,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{task_id}/photos/{photo_id}", status_code=204)
async def delete_photo(
    task_id: UUID,
    photo_id: UUID,
    session: CommittedDbSession,
    user: str = Depends(mutation),
):
    t = await svc.load(session, task_id)
    await svc.delete_photo(session, t, user, photo_id)
    return Response(status_code=204)
