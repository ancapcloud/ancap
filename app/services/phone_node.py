"""Phone compute nodes reuse consent, heartbeat, pause, and recorded payouts.

A phone joins after sign-in and recorded consent. The node token is returned
once to that phone. Presence and reserve waiting do not earn ACP. This path
does not run a local model on the handset.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import compute_consent
from app.services import compute_queue as queue
from app.services import workflow_market as market
from app.services.compute_clock import now

PHONE_PLATFORMS = queue.PHONE_PLATFORMS
ONLINE_WINDOW = timedelta(seconds=90)


def catalog() -> dict[str, Any]:
    return {
        "title": "Connect a phone and earn ACP",
        "accounting_rate": "1 EUR = 100 ACP",
        "eur_acp_rate": 100,
        "compute_owner_percent": 95,
        "compute_fee_percent": 5,
        "public_chat_free": True,
        "computer_help_free": True,
        "presence_pays_acp": False,
        "reserve_wait_pays_acp": False,
        "income_guaranteed": False,
        "consent_required": True,
        "terms_url": "/legal/terms",
        "join_path": "/connect-earn",
        "desktop_install_os": ["windows", "linux", "macos"],
        "phone_platforms": list(PHONE_PLATFORMS),
        "local_model_on_phone": False,
        "reads_personal_files": False,
        "remote_access": False,
        "recorded_earnings_only": True,
    }


def is_phone(platform: str | None) -> bool:
    return (platform or "") in PHONE_PLATFORMS


def phone_online(row: dict[str, Any], consented: bool) -> bool:
    seen = row.get("seen_at")
    return bool(
        consented
        and row.get("enabled")
        and not row.get("paused")
        and seen
        and seen > now() - ONLINE_WINDOW
    )


def owner_phone(row: dict[str, Any], consented: bool) -> dict[str, Any]:
    earned = Decimal(str(row.get("earned_acp") or 0)).quantize(Decimal("0.00"))
    return {
        "id": row["id"],
        "name": row["name"],
        "platform": row["platform"],
        "enabled": row["enabled"],
        "paused": bool(row.get("paused")),
        "online": phone_online(row, consented),
        "earned_acp": earned,
    }


async def join(session: AsyncSession, user: str, name: str, platform: str) -> dict[str, Any]:
    kind = (platform or "").strip().lower()
    if kind not in PHONE_PLATFORMS:
        raise HTTPException(422, "Phone join accepts android or ios")
    return await queue.register(session, user, name, platform=kind)


async def owner_view(session: AsyncSession, user: str) -> dict[str, Any]:
    consent = compute_consent.view(await compute_consent.current(session, user))
    recorded = await market.earnings(session, user)
    nodes = [
        owner_phone(row, consent["accepted"])
        for row in await queue.nodes(session, user)
        if is_phone(row.get("platform"))
    ]
    return {
        "consent_accepted": consent["accepted"],
        "terms_url": "/legal/terms",
        "recorded_total_acp": Decimal(str(recorded.get("total_acp") or 0)),
        "nodes": nodes,
        "token_hidden": True,
        "income_guaranteed": False,
        "presence_pays_acp": False,
        "reserve_wait_pays_acp": False,
        "local_model_on_phone": False,
        "reads_personal_files": False,
        "remote_access": False,
    }
