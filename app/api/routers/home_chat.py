"""Public homepage dialog. Marketplace models first; free fallback if needed."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import DbSession, get_current_user_id
from app.config import get_settings
from app.schemas.home_chat import HomeChatRequest, HomeChatResponse, HomeChatStatus
from app.services.home_chat import HomeChatError, complete_home_chat, home_chat_status
from app.services.home_chat_marketplace import (
    answer_with_marketplace,
    marketplace_chat_available,
    pay_marketplace_reward,
)
from app.services.home_chat_quota import release_home_chat_answer, reserve_home_chat_answer
from app.services.rate_limit import build_rate_limit_key, enforce_rate_limit, get_request_ip

router = APIRouter(prefix="/home-chat", tags=["Home chat"])


@router.get("/status", response_model=HomeChatStatus)
async def home_chat_status_route(session: DbSession) -> HomeChatStatus:
    ready, label = await marketplace_chat_available(session)
    return HomeChatStatus(**home_chat_status(marketplace_ready=ready, marketplace_label=label))


@router.post("/messages", response_model=HomeChatResponse)
async def post_home_chat(
    payload: HomeChatRequest,
    request: Request,
    session: DbSession,
    user_id: str | None = Depends(get_current_user_id),
) -> HomeChatResponse:
    settings = get_settings()
    if not settings.home_chat_enabled:
        raise HTTPException(status_code=503, detail={"code": "DISABLED", "message": "Home chat is disabled."})

    await enforce_rate_limit(
        key=build_rate_limit_key(scope="home-chat", ip=get_request_ip(request)),
        limit=settings.home_chat_ip_limit,
        window_seconds=settings.home_chat_ip_window_seconds,
    )
    await enforce_rate_limit(
        key="home-chat:global",
        limit=settings.home_chat_global_limit,
        window_seconds=settings.home_chat_global_window_seconds,
    )

    quota = None
    try:
        quota = await reserve_home_chat_answer(
            session,
            user_id=user_id,
            ip=get_request_ip(request),
        )
        marketplace = await answer_with_marketplace(
            session,
            messages=payload.messages,
            mode=payload.mode,
            lang=payload.lang,
            session_model=payload.session_model,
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

        if not (settings.openrouter_api_key or "").strip():
            raise HomeChatError(
                "NOT_CONFIGURED",
                503,
                "Marketplace chat is unavailable and the fallback chat is not configured.",
            )
        result = await complete_home_chat(
            messages=payload.messages,
            mode=payload.mode,
            lang=payload.lang,
            session_model=payload.session_model if (payload.session_model or "").endswith(":free") else None,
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
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from None
    except Exception:
        await release_home_chat_answer(session, quota)
        raise
