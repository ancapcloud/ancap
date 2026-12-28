from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.api.deps import CommittedDbSession, require_auth
from app.schemas.business_inbox import Inquiry
from app.schemas.business_sales import Connection, Customer, Sale, Studio, Summary, WebsiteRequest
from app.services import business_sales as sales
from app.services.business_inbox import check_access
from app.services.rate_limit import get_request_ip

router = APIRouter(prefix="/business")


@router.post("/forms/{token}", response_class=HTMLResponse, status_code=201)
async def submit(token: str, data: Annotated[WebsiteRequest, Form()], request: Request, session: CommittedDbSession):
    if len(token) != 32:
        raise HTTPException(404, "Formular nicht verfügbar")
    await sales.receive(session, token, data, get_request_ip(request))
    return '<!doctype html><html lang="de"><meta charset="utf-8"><title>Anfrage</title><h1>Vielen Dank!</h1><p>Ihre Anfrage ist eingegangen. Sie können dieses Fenster schließen.</p></html>'


async def access(org: UUID, session: CommittedDbSession, response: Response, user: str = Depends(require_auth)):
    response.headers["Cache-Control"] = "private, no-store"
    await check_access(session, str(org), user)
    return user


@router.post("/{org}/sales/{key}/save", response_model=Inquiry)
async def save(org: UUID, key: UUID, data: Sale, session: CommittedDbSession, user: str = Depends(access)):
    return await sales.save_sale(session, str(org), str(key), data)


@router.get("/{org}/customers", response_model=list[Customer])
async def customers(org: UUID, session: CommittedDbSession, offset: int = Query(0, ge=0, le=2147483647),
                    user: str = Depends(access)):
    return await sales.customers(session, str(org), offset)


@router.get("/{org}/sales", response_model=Summary)
async def dashboard(org: UUID, session: CommittedDbSession, user: str = Depends(access)):
    return await sales.summary(session, str(org), user)


@router.post("/{org}/studio", response_model=Studio)
async def lookup(org: UUID, data: Connection, session: CommittedDbSession, user: str = Depends(access)):
    if not await sales.owner(session, str(org), user):
        raise HTTPException(403, "Nur für Inhaber")
    return await sales.studio(session, str(org), data.code)


@router.post("/{org}/settings", response_model=Summary)
async def settings(org: UUID, data: Connection, session: CommittedDbSession, user: str = Depends(access)):
    await sales.configure(session, str(org), user, data)
    return await sales.summary(session, str(org), user)
