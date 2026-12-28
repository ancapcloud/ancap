from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.config import get_settings
from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import BusinessPlan, LedgerEventTypeEnum, Organization, OrganizationMember, OrgRoleEnum
from app.schemas.business_inbox import PlanStatus
from app.services import ledger

PRICE = Decimal("9900")


def enabled(settings, org):
    return bool(settings.business_pilot_org == org and org and settings.business_imap_host
                and settings.business_imap_user and settings.business_imap_password
                and settings.business_telegram_token and settings.business_telegram_chat)


async def plan_status(session, org):
    row = await session.get(BusinessPlan, org)
    state = "inactive"
    if row:
        state = row.state if row.expires_at > datetime.now(UTC) else "expired"
    return PlanStatus(available=enabled(get_settings(), org), state=state,
                      version=row.version if row else 0, expires_at=row.expires_at if row else None,
                      imported=row.imported if row else 0)


async def charge(session, user, org, version):
    if await ledger.is_ledger_invariant_halted(session):
        raise HTTPException(503, "Abrechnung pausiert")
    buyer = await ledger.get_or_create_account(session, "user", UUID(user))
    await ledger.lock_account_for_spend(session, buyer.id)
    balance = await ledger.balance_for_account(session, buyer.id, "ACP")
    if balance.get("ACP", 0) < PRICE:
        raise HTTPException(402, "Guthaben nicht ausreichend")
    platform = await ledger.get_or_create_account(session, "system", PLATFORM_ACCOUNT_OWNER_ID)
    await ledger.append_event(session, LedgerEventTypeEnum.transfer, "ACP", PRICE,
                              src_account_id=buyer.id, dst_account_id=platform.id,
                              metadata={"service": "business_30d", "org": org, "version": version})


async def change_plan(session, org, user, data):
    await session.scalar(select(Organization.id).where(Organization.id == org).with_for_update())
    role = await session.scalar(select(OrganizationMember.role).where(
        OrganizationMember.org_id == org, OrganizationMember.user_id == user).with_for_update())
    if role != OrgRoleEnum.owner:
        raise HTTPException(403, "Nur für Inhaber")
    row = await session.scalar(select(BusinessPlan).where(BusinessPlan.org_id == org).with_for_update())
    now = datetime.now(UTC)
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "Bitte neu laden")
    if data.action == "purchase":
        if data.confirm_acp != PRICE or not enabled(get_settings(), org):
            raise HTTPException(400, "Angebot nicht verfügbar")
        if row and row.expires_at > now:
            raise HTTPException(409, "Laufzeit nicht abgelaufen")
        from app.jobs.business_pilot import initial_cursor

        mailbox, uid = await initial_cursor(get_settings())
        await charge(session, user, org, data.version + 1)
        if not row:
            row = BusinessPlan(org_id=org)
            session.add(row)
        row.mailbox, row.cursor_uid = mailbox, uid
        row.expires_at, row.state, row.imported = now + timedelta(days=30), "active", 0
        row.notice_key = None
    else:
        transitions = {("active", "pause"): "paused", ("paused", "resume"): "active",
                       ("active", "cancel"): "cancelled", ("paused", "cancel"): "cancelled"}
        state = transitions.get((row.state, data.action)) if row else None
        if not state or row.expires_at <= now:
            raise HTTPException(409, "Aktion nicht verfügbar")
        row.state = state
    row.version = data.version + 1
    await session.flush()
    return await plan_status(session, org)
