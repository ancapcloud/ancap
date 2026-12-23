"""Guest and signed-in answer caps for Ask ANCAP."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import HomeChatQuota
from app.services.home_chat import HomeChatError

GUEST_KIND = "guest_ip"
USER_KIND = "user"
GUEST_WINDOW = "lifetime"


def signed_in_window(now: datetime | None = None) -> str:
    stamp = now or datetime.now(UTC)
    return stamp.astimezone(UTC).date().isoformat()


def guest_limit() -> int:
    return max(0, int(get_settings().home_chat_guest_limit or 5))


def signed_in_limit() -> int:
    return max(0, int(get_settings().home_chat_signed_in_daily_limit or 30))


def quota_subject(*, user_id: str | None, ip: str) -> tuple[str, str, str, int]:
    if user_id:
        return USER_KIND, str(user_id), signed_in_window(), signed_in_limit()
    return GUEST_KIND, (ip or "unknown").strip().lower()[:80], GUEST_WINDOW, guest_limit()


async def _lock_subject(session: AsyncSession, kind: str, key: str, window: str) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"home_chat_quota:{kind}:{key}:{window}"},
    )


async def reserve_home_chat_answer(
    session: AsyncSession,
    *,
    user_id: str | None,
    ip: str,
) -> HomeChatQuota:
    kind, key, window, limit = quota_subject(user_id=user_id, ip=ip)
    await _lock_subject(session, kind, key, window)
    row = (
        await session.execute(
            select(HomeChatQuota)
            .where(
                HomeChatQuota.subject_kind == kind,
                HomeChatQuota.subject_key == key,
                HomeChatQuota.window_key == window,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        row = HomeChatQuota(
            id=str(uuid4()),
            subject_kind=kind,
            subject_key=key,
            window_key=window,
            answer_count=0,
        )
        session.add(row)
        await session.flush()
    if limit <= 0 or row.answer_count >= limit:
        if user_id:
            raise HomeChatError(
                "SIGNED_IN_LIMIT",
                429,
                f"You have reached today's chat limit of {limit} answers. Try again tomorrow.",
            )
        raise HomeChatError(
            "SIGN_IN_REQUIRED",
            403,
            f"You have used the {limit} guest answers. Sign in to continue.",
        )
    row.answer_count += 1
    await session.flush()
    return row


async def release_home_chat_answer(session: AsyncSession, row: HomeChatQuota | None) -> None:
    if row is None:
        return
    if row.answer_count > 0:
        row.answer_count -= 1
        await session.flush()
