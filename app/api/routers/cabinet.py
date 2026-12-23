"""Signed-in cabinet: stored devices and AI connections."""
from fastapi import APIRouter, Depends, Response

from app.api.deps import DbSession, require_auth
from app.schemas.cabinet import CabinetConnectionsPublic
from app.services.cabinet_connections import list_connections

router = APIRouter(prefix="/cabinet", tags=["Cabinet"])


@router.get("/connections", response_model=CabinetConnectionsPublic)
async def cabinet_connections(
    session: DbSession,
    response: Response,
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await list_connections(session, user_id)
