"""Public homepage dialog. ANCAP first, then marketplace models; free fallback if needed."""
from __future__ import annotations

import time
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.deps import DbSession, get_current_user_id
from app.config import get_settings
from app.schemas.home_chat import HomeChatRequest, HomeChatResponse, HomeChatStatus
from app.services import home_chat_ancap, home_chat_pc
from app.services.home_chat import (
    HomeChatError,
    complete_home_chat,
    home_chat_status,
    local_guide_reply,
    site_fact_reply,
)
from app.services.home_chat_marketplace import (
    answer_with_marketplace,
    marketplace_chat_available,
    pay_marketplace_reward,
)
from app.services.home_chat_quota import release_home_chat_answer, reserve_home_chat_answer
from app.services.rate_limit import (
    build_rate_limit_key,
    check_rate_limit,
    enforce_rate_limit,
    get_request_ip,
)

router = APIRouter(prefix="/home-chat", tags=["Home chat"])

GUEST_COOKIE = "ancap_guest_chat"
# Browser abort is 45s. Keep marketplace plus free fallback inside that wait.
VISITOR_CHAT_BUDGET_SECONDS = 42.0


def _guest_cookie_domain(request: Request) -> str | None:
    host = (
        (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
        or (request.headers.get("host") or "").split(",")[0].strip()
        or (request.url.hostname or "")
    )
    hostname = host.split(":", 1)[0].strip().lower()
    if hostname == "ancap.cloud" or hostname.endswith(".ancap.cloud"):
        return ".ancap.cloud"
    return None


def _guest_cookie_secure(request: Request) -> bool:
    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    scheme = forwarded_proto or (request.url.scheme or "").strip().lower()
    return scheme == "https"


def resolve_guest_id(request: Request) -> str:
    raw = (request.cookies.get(GUEST_COOKIE) or "").strip()
    try:
        return str(UUID(raw))
    except ValueError:
        return str(uuid4())


def apply_guest_cookie(response: Response, request: Request, guest_id: str) -> None:
    response.set_cookie(
        key=GUEST_COOKIE,
        value=guest_id,
        httponly=True,
        secure=_guest_cookie_secure(request),
        samesite="lax",
        max_age=60 * 60 * 24 * 365,
        path="/",
        domain=_guest_cookie_domain(request),
    )


def _guest_cookie_headers(request: Request, guest_id: str) -> dict[str, str]:
    tmp = Response()
    apply_guest_cookie(tmp, request, guest_id)
    cookie = tmp.headers.get("set-cookie")
    return {"set-cookie": cookie} if cookie else {}


@router.get("/status", response_model=HomeChatStatus)
async def home_chat_status_route(session: DbSession) -> HomeChatStatus:
    if get_settings().home_chat_enabled and (await home_chat_ancap.available(get_settings()) or await home_chat_pc.online()):
        status = home_chat_status()
        status.update(configured=True, provider="ancap", label=home_chat_ancap.MODEL)
        return HomeChatStatus(**status)
    ready, label = await marketplace_chat_available(session)
    return HomeChatStatus(**home_chat_status(marketplace_ready=ready, marketplace_label=label))


@router.post("/messages", response_model=HomeChatResponse)
async def post_home_chat(
    payload: HomeChatRequest,
    request: Request,
    response: Response,
    session: DbSession,
    user_id: str | None = Depends(get_current_user_id),
) -> HomeChatResponse:
    settings = get_settings()
    if not settings.home_chat_enabled:
        raise HTTPException(status_code=503, detail={"code": "DISABLED", "message": "Home chat is disabled."})

    guest_id = None if user_id else resolve_guest_id(request)
    if guest_id:
        apply_guest_cookie(response, request, guest_id)

    await enforce_rate_limit(
        key=build_rate_limit_key(scope="home-chat", ip=get_request_ip(request)),
        limit=settings.home_chat_ip_limit,
        window_seconds=settings.home_chat_ip_window_seconds,
    )
    # The site-wide daily cap protects the OpenRouter fallback. It must not
    # 429 every visitor while a published marketplace listing can still answer.
    fallback_allowed = await check_rate_limit(
        "home-chat:global",
        limit=settings.home_chat_global_limit,
        window_seconds=settings.home_chat_global_window_seconds,
    )

    quota = None
    started = time.monotonic()

    def remaining_budget() -> float:
        return VISITOR_CHAT_BUDGET_SECONDS - (time.monotonic() - started)

    try:
        quota = await reserve_home_chat_answer(
            session,
            user_id=user_id,
            ip=get_request_ip(request),
            guest_id=guest_id,
        )
        fact = site_fact_reply(messages=payload.messages, lang=payload.lang)
        if fact is not None:
            return HomeChatResponse(
                reply=fact.reply,
                model=fact.model,
                label=fact.label,
                selection="automatic",
                provider="ancap",
            )
        primary = await home_chat_ancap.answer(settings, payload)
        if not primary and remaining_budget() > 28:
            primary = await home_chat_pc.answer(payload)
        if primary:
            return HomeChatResponse(
                reply=primary.reply, model=primary.model, label=primary.label, provider="ancap",
            )
        marketplace = await answer_with_marketplace(
            session,
            messages=payload.messages,
            mode=payload.mode,
            lang=payload.lang,
            session_model=payload.session_model,
            budget_seconds=max(0.05, remaining_budget()),
        )
        if marketplace is not None:
            try:
                await pay_marketplace_reward(session, marketplace)
            except Exception:
                marketplace = None
        if marketplace is not None:
            return HomeChatResponse(
                reply=marketplace.reply,
                model=marketplace.model,
                label=marketplace.label,
                selection="automatic",
                provider="marketplace",
            )

        if not fallback_allowed:
            guide = local_guide_reply(
                messages=payload.messages,
                mode=payload.mode,
                lang=payload.lang,
            )
            return HomeChatResponse(
                reply=guide.reply,
                model=guide.model,
                label=guide.label,
                selection="automatic",
                provider="openrouter",
            )

        if not (settings.openrouter_api_key or "").strip():
            raise HomeChatError(
                "NOT_CONFIGURED",
                503,
                "Marketplace chat is unavailable and the fallback chat is not configured.",
            )
        fallback_budget = remaining_budget()
        if fallback_budget < 1.0:
            guide = local_guide_reply(
                messages=payload.messages,
                mode=payload.mode,
                lang=payload.lang,
            )
            return HomeChatResponse(
                reply=guide.reply,
                model=guide.model,
                label=guide.label,
                selection="automatic",
                provider="openrouter",
            )
        result = await complete_home_chat(
            messages=payload.messages,
            mode=payload.mode,
            lang=payload.lang,
            session_model=payload.session_model if (payload.session_model or "").endswith(":free") else None,
            timeout_seconds=min(float(settings.home_chat_timeout_seconds or 40), fallback_budget),
        )
        return HomeChatResponse(
            reply=result.reply,
            model=result.model,
            label=result.label,
            selection="automatic",
            provider="openrouter",
        )
    except HomeChatError as exc:
        await release_home_chat_answer(session, quota)
        headers = _guest_cookie_headers(request, guest_id) if guest_id else None
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
            headers=headers,
        ) from None
    except HTTPException:
        await release_home_chat_answer(session, quota)
        raise
    except Exception:
        await release_home_chat_answer(session, quota)
        raise
