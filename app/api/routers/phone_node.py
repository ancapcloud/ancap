"""Phone compute-node join after sign-in and recorded consent."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import CommittedDbSession, DbSession, require_auth
from app.schemas.compute import Registered
from app.schemas.phone_node import PhoneNodeCatalog, PhoneNodeJoin, PhoneNodeOwnerView
from app.services import phone_node as svc
from app.services.rate_limit import enforce_rate_limit, get_request_ip

router = APIRouter(prefix="/phone-node", tags=["Phone node"])


@router.get("", response_model=PhoneNodeCatalog)
@router.get("/", response_model=PhoneNodeCatalog)
async def phone_node_catalog(request: Request, response: Response):
    response.headers["Cache-Control"] = "public, max-age=30"
    await enforce_rate_limit(
        key=f"phone-node-catalog:{get_request_ip(request)}",
        limit=60,
        window_seconds=60,
    )
    return PhoneNodeCatalog(**svc.catalog())


@router.get("/me", response_model=PhoneNodeOwnerView)
async def phone_node_me(
    session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return PhoneNodeOwnerView(**await svc.owner_view(session, user))


@router.post("/join", response_model=Registered, status_code=201)
async def phone_node_join(
    body: PhoneNodeJoin,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"phone-node-join:{user}", limit=10, window_seconds=60
    )
    created = await svc.join(session, user, body.name, body.platform)
    return Registered(**created)
