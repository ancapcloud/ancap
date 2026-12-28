from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.api.deps import CommittedDbSession, require_auth
from app.db.models import QuestCampaign
from app.schemas.quests import Launch, Plan, Review, Submission
from app.services import quests

router = APIRouter(prefix="/quests")


@router.get("/ranking")
async def ranking(session: CommittedDbSession):
    return await quests.rankings(session)


@router.post("")
async def launch(data: Launch, session: CommittedDbSession, user: str = Depends(require_auth)):
    return await quests.launch(session, user, data)


@router.get("")
async def mine(session: CommittedDbSession, response: Response, user: str = Depends(require_auth)):
    response.headers["Cache-Control"] = "private, no-store"
    rows = await session.execute(select(QuestCampaign.id, QuestCampaign.brief).where(
        QuestCampaign.owner == user).order_by(QuestCampaign.id))
    return [{"id": str(key), "brief": brief[:80]} for key, brief in rows]


@router.get("/{key}")
async def campaign(key: UUID, session: CommittedDbSession, response: Response, user: str = Depends(require_auth)):
    response.headers["Cache-Control"] = "private, no-store"
    return quests.view(await quests.load(session, key), user)


@router.post("/{key}/submit")
async def submit(key: UUID, data: Submission, session: CommittedDbSession, user: str = Depends(require_auth)):
    row = await quests.load(session, key, lock=True)
    quests.submit(row, user, data)
    return quests.view(row, user)


@router.post("/{key}/review")
async def review(key: UUID, data: Review, session: CommittedDbSession, user: str = Depends(require_auth)):
    row = await quests.load(session, key, user, lock=True)
    quests.review(row, data)
    return quests.view(row, user)


@router.post("/{key}/plan")
async def plan(key: UUID, data: Plan, session: CommittedDbSession, user: str = Depends(require_auth)):
    row = await quests.load(session, key, user, lock=True)
    await quests.plan(session, row, user, data)
    return quests.view(row, user)
