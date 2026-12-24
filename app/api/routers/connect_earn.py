"""Public connect-earn page API: recorded payouts and one-command setup."""

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response

from app.api.deps import CommittedDbSession, DbSession, require_auth
from app.db.models import ComputeNodeSetup
from app.schemas.connect_earn import (
    ConnectEarnCatalog,
    ConnectEarnJoin,
    ConnectEarnOwnerView,
)
from app.schemas.compute import Registered
from app.services import connect_earn as svc
from app.services.rate_limit import enforce_rate_limit, get_request_ip

router = APIRouter(prefix="/connect-earn", tags=["Connect and earn"])


async def require_connect_earn_setup_token(
    session: DbSession,
    x_connect_earn_token: str | None = Header(default=None, alias="X-Connect-Earn-Token"),
    x_connect_earn_code: str | None = Header(default=None, alias="X-Connect-Earn-Code"),
    token: str | None = Query(default=None),
    code: str | None = Query(default=None),
) -> ComputeNodeSetup:
    return await svc.resolve_setup(
        session,
        code=(x_connect_earn_code or code or "").strip(),
        token=(x_connect_earn_token or token or "").strip(),
    )


@router.get("", response_model=ConnectEarnCatalog)
@router.get("/", response_model=ConnectEarnCatalog)
async def connect_earn_catalog(request: Request, response: Response):
    response.headers["Cache-Control"] = "public, max-age=30"
    await enforce_rate_limit(
        key=f"connect-earn-catalog:{get_request_ip(request)}",
        limit=60,
        window_seconds=60,
    )
    return ConnectEarnCatalog(**svc.catalog())


@router.get("/me", response_model=ConnectEarnOwnerView)
async def connect_earn_me(
    request: Request,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    return ConnectEarnOwnerView(
        **await svc.owner_view(session, user, svc.request_api_base(request))
    )


@router.get("/install/{os_name}")
async def connect_earn_install(
    os_name: str,
    request: Request,
    session: CommittedDbSession,
    setup: ComputeNodeSetup = Depends(require_connect_earn_setup_token),
):
    if os_name not in {"windows", "linux", "macos"}:
        raise HTTPException(status_code=404, detail="Unknown operating system")
    api_base = svc.request_api_base(request)
    script = svc.install_script(
        os_name, api_base, setup.setup_code, setup.run_token, svc.request_sources(api_base)
    )
    media = "text/plain" if os_name == "windows" else "text/x-shellscript"
    return Response(content=script, media_type=media)


@router.get("/files/{name}")
async def connect_earn_file(
    name: str,
    setup: ComputeNodeSetup = Depends(require_connect_earn_setup_token),
):
    del setup
    payload, media = svc.file_bytes(name)
    return Response(content=payload, media_type=media)


@router.post("/join", response_model=Registered, status_code=201)
async def connect_earn_join(
    body: ConnectEarnJoin,
    session: CommittedDbSession,
    setup: ComputeNodeSetup = Depends(require_connect_earn_setup_token),
):
    await enforce_rate_limit(
        key=f"connect-earn-join:{setup.owner_id}", limit=10, window_seconds=60
    )
    created = await svc.join_with_setup(session, setup, body.name)
    return Registered(**created)
