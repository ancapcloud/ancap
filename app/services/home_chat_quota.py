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
GUEST_ID_KIND = "guest_id"
USER_KIND = "user"
def signed_in_window(now: datetime | None = None) -> str:
    stamp = now or datetime.now(UTC)
    return stamp.astimezone(UTC).date().isoformat()


def guest_window(now: datetime | None = None) -> str:
    return signed_in_window(now)


def guest_limit() -> int:
    value = get_settings().home_chat_guest_limit
    return max(0, int(1000 if value is None else value))


def signed_in_limit() -> int:
    value = get_settings().home_chat_signed_in_daily_limit
    return max(0, int(1000 if value is None else value))


def quota_subjects(
    *,
    user_id: str | None,
    ip: str,
    guest_id: str | None = None,
) -> list[tuple[str, str, str, int]]:
    if user_id:
        return [(USER_KIND, str(user_id), signed_in_window(), signed_in_limit())]
    window = guest_window()
    subjects = [(GUEST_KIND, (ip or "unknown").strip().lower()[:80], window, guest_limit())]
    cookie_key = (guest_id or "").strip().lower()[:80]
    if cookie_key:
        subjects.append((GUEST_ID_KIND, cookie_key, window, guest_limit()))
    return subjects


def quota_subject(*, user_id: str | None, ip: str) -> tuple[str, str, str, int]:
    return quota_subjects(user_id=user_id, ip=ip)[0]


async def _lock_subject(session: AsyncSession, kind: str, key: str, window: str) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"home_chat_quota:{kind}:{key}:{window}"},
    )


async def _load_subject(
    session: AsyncSession,
    kind: str,
    key: str,
    window: str,
) -> HomeChatQuota:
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
    return row


def _limit_error(*, user_id: str | None, limit: int) -> HomeChatError:
    if user_id:
        return HomeChatError(
            "SIGNED_IN_LIMIT",
            429,
            f"You have reached today's chat limit of {limit} answers. Try again tomorrow.",
        )
    return HomeChatError(
        "SIGN_IN_REQUIRED",
        403,
        f"You have used today's {limit} guest answers. Sign in to continue.",
    )


async def reserve_home_chat_answer(
    session: AsyncSession,
    *,
    user_id: str | None,
    ip: str,
    guest_id: str | None = None,
) -> list[HomeChatQuota]:
    subjects = quota_subjects(user_id=user_id, ip=ip, guest_id=guest_id)
    rows: list[HomeChatQuota] = []
    for kind, key, window, limit in sorted(subjects, key=lambda item: (item[0], item[1], item[2])):
        row = await _load_subject(session, kind, key, window)
        if limit <= 0 or row.answer_count >= limit:
            raise _limit_error(user_id=user_id, limit=limit)
        rows.append(row)
    for row in rows:
        row.answer_count += 1
    await session.flush()
    return rows


async def release_home_chat_answer(
    session: AsyncSession,
    rows: HomeChatQuota | list[HomeChatQuota] | None,
) -> None:
    if rows is None:
        return
    pending = rows if isinstance(rows, list) else [rows]
    for row in pending:
        if row.answer_count > 0:
            row.answer_count -= 1
    if pending:
        await session.flush()
