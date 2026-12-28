from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CommittedDbSession, require_auth
from app.db.models import BusinessInquiry as Record
from app.db.models import BusinessReview
from app.schemas.business_inbox import Reopen, Review
from app.services.business_inbox import reopen_inquiry
from app.schemas.business_inbox import Approval, InboxFilter, Inquiry, InquiryInput, Revision
from app.schemas.business_inbox import Appointment, PlanAction, PlanStatus
from app.services.business_inbox import berlin_slot
from app.services.business_plan import change_plan, plan_status
from app.services.business_inbox import check_access, inbox_query, revise, suggest


async def authorize(org: UUID, session: CommittedDbSession, response: Response, user: str = Depends(require_auth)):
    response.headers["Cache-Control"] = "private, no-store"
    await check_access(session, str(org), user)


router = APIRouter(prefix="/business/{org}/inquiries", dependencies=[Depends(authorize)])


@router.get("", response_model=list[Inquiry])
async def inbox(org: UUID, session: CommittedDbSession, offset: int = 0):
    query = select(Record).where(Record.org_id == str(org)).order_by(Record.created_at.desc(), Record.id.desc())
    return (await session.scalars(query.offset(max(0, offset)).limit(50))).all()


@router.post("", response_model=Inquiry, status_code=201)
async def create(org: UUID, data: InquiryInput, session: CommittedDbSession):
    row = Record(org_id=str(org), message=data.message)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


@router.post("/{key}/analyze", response_model=Inquiry)
async def analyze(org: UUID, key: UUID, data: Revision, session: CommittedDbSession, user: str = Depends(require_auth)):
    message = await session.scalar(select(Record.message).where(
        Record.org_id == str(org), Record.id == str(key), Record.version == data.version,
        Record.approved_by.is_(None),
    ))
    if message is None:
        raise HTTPException(409, "Bitte neu laden")
    await session.rollback()  # Release the read connection during inference.
    result = await suggest(message)
    await check_access(session, str(org), user)
    return await revise(session, str(org), str(key), data.version, approved_by=None,
                        draft=result.draft, analysis=result.model_dump(exclude={"draft"}))


@router.post("/search", response_model=list[Inquiry])
async def search(org: UUID, filters: InboxFilter, session: CommittedDbSession):
    # Keep search terms out of URL logs. Row 51 signals a following page.
    return (await session.scalars(inbox_query(str(org), filters))).all()


@router.get("/plan", response_model=PlanStatus)
async def status(org: UUID, session: CommittedDbSession):
    return await plan_status(session, str(org))


@router.post("/plan", response_model=PlanStatus)
async def plan(org: UUID, data: PlanAction, session: CommittedDbSession, user: str = Depends(require_auth)):
    return await change_plan(session, str(org), user, data)


@router.post("/{key}/appointment", response_model=Inquiry)
async def schedule(org: UUID, key: UUID, data: Appointment, session: CommittedDbSession):
    slot = berlin_slot(data.slot, datetime.now(UTC))
    try:
        return await revise(session, str(org), str(key), data.version, appointment=slot)
    except IntegrityError:
        raise HTTPException(409, "Termin bereits belegt") from None


@router.post("/{key}/draft", response_model=Inquiry)
async def save_draft(org: UUID, key: UUID, data: Approval, session: CommittedDbSession):
    return await revise(session, str(org), str(key), data.version, draft=data.draft, approved_by=None)


@router.post("/{key}/approve", response_model=Inquiry)
async def approve(org: UUID, key: UUID, data: Approval, session: CommittedDbSession, user: str = Depends(require_auth)):
    return await revise(session, str(org), str(key), data.version, draft=data.draft,
                        approved_by=user, approved_at=datetime.now(UTC))


@router.post("/{key}/reopen", response_model=Inquiry)
async def reopen(org: UUID, key: UUID, data: Reopen, session: CommittedDbSession, user: str = Depends(require_auth)):
    return await reopen_inquiry(session, str(org), str(key), user, data)


@router.get("/{key}/history", response_model=list[Review])
async def history(org: UUID, key: UUID, session: CommittedDbSession, before: int = Query(2147483647, gt=0)):
    query = select(BusinessReview).join(Record, BusinessReview.inquiry_id == Record.id).where(
        Record.org_id == str(org), Record.id == str(key), BusinessReview.version < before,
    ).order_by(BusinessReview.version.desc()).limit(20)
    return (await session.scalars(query)).all()


@router.delete("/{key}", status_code=204)
async def remove(org: UUID, key: UUID, version: int, session: CommittedDbSession):
    result = await session.execute(delete(Record).where(
        Record.org_id == str(org), Record.id == str(key), Record.version == version,
    ))
    if not result.rowcount:
        raise HTTPException(409, "Bitte neu laden")
