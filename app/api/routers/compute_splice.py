from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.deps import CommittedDbSession, require_platform_admin
from app.schemas.compute_splice import SpliceSettlement
from app.services import compute_splice

router = APIRouter(prefix="/compute/splice-task", tags=["Compute splicing task"])


@router.get("")
async def read_task(
    session: CommittedDbSession,
    response: Response,
    operator: str = Depends(require_platform_admin),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await compute_splice.overview(session)


@router.post("/runs", status_code=201)
async def start_run(
    session: CommittedDbSession,
    operator: str = Depends(require_platform_admin),
):
    return await compute_splice.start(session)


@router.post("/fund")
async def fund_grant(
    session: CommittedDbSession,
    operator: str = Depends(require_platform_admin),
):
    return await compute_splice.fund(session, operator)


@router.post("/attempts/{attempt_id}/settle")
async def settle_attempt(
    attempt_id: UUID,
    body: SpliceSettlement,
    session: CommittedDbSession,
    operator: str = Depends(require_platform_admin),
):
    return await compute_splice.settle(session, operator, attempt_id, body.amount_acp)
