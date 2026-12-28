import secrets
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import BigInteger, case, cast, func, select

from app.db.models import BusinessInquiry as Lead
from app.db.models import Organization as Company
from app.db.models import OrganizationMember, OrgRoleEnum
from app.services.business_inbox import revise
from app.services.rate_limit import build_rate_limit_key, enforce_rate_limit


async def owner(session, org, user):
    role = await session.scalar(select(OrganizationMember.role).where(
        OrganizationMember.org_id == org, OrganizationMember.user_id == user))
    return role == OrgRoleEnum.owner


async def receive(session, token, data, ip):
    await enforce_rate_limit(key=build_rate_limit_key(scope="business:sender", ip=ip), limit=10, window_seconds=600)
    org = await session.scalar(select(Company.id).where(Company.business_form == token).with_for_update())
    if not org:
        raise HTTPException(404, "Formular nicht verfügbar")
    await enforce_rate_limit(key="business:form:" + str(org), limit=100, window_seconds=3600)
    session.add(Lead(org_id=str(org), message=data.message, source="website",
                     contact_email=data.contact_email.lower(), contact_name=data.contact_name))
    await session.flush()


async def save_sale(session, org, key, data):
    current = await session.scalar(select(Lead).where(
        Lead.org_id == org, Lead.id == key, Lead.version == data.version).with_for_update())
    if current is None or current.paid_at:
        raise HTTPException(409, "Stand geändert oder bereits bezahlt")
    fields = data.model_dump(exclude={"version"})
    fields["contact_email"] = data.contact_email.lower()
    if current.net_cents and data.net_cents is None:
        raise HTTPException(409, "Angebot kann nicht entfernt werden")
    if data.deal_state == "paid":
        if current.deal_state not in ("quoted", "won") or any(
            fields[k] != getattr(current, k) for k in ("contact_email", "contact_name", "offer_title", "net_cents", "tax_bp")
        ):
            raise HTTPException(409, "Bitte zuerst das Angebot speichern")
        fields["paid_at"] = datetime.now(UTC)
    return await revise(session, org, key, data.version, **fields)


async def customers(session, org, offset):
    latest = func.max(Lead.created_at)
    rows = await session.execute(select(Lead.contact_email, func.count(), latest).where(
        Lead.org_id == org, Lead.contact_email.is_not(None)).group_by(Lead.contact_email)
        .order_by(latest.desc(), Lead.contact_email).offset(offset).limit(26))
    return [dict(email=email, count=count, latest=date) for email, count, date in rows]


async def studio(session, org, code):
    company = await session.scalar(select(Company).where(
        Company.studio_code == code, Company.id != org, Company.studio_code.is_not(None)))
    if not company:
        raise HTTPException(404, "Ungültiger Studiocode")
    return company


async def configure(session, org, user, data):
    if not await owner(session, org, user):
        raise HTTPException(403, "Nur für Inhaber")
    company = await session.scalar(select(Company).where(Company.id == org).with_for_update())
    if data.action == "enable_form":
        company.business_form = company.business_form or secrets.token_urlsafe(24)
    elif data.action == "disable_form":
        company.business_form = None
    elif data.action == "studio_code":
        company.studio_code = company.studio_code or secrets.token_urlsafe(24)
    elif data.action == "disconnect":
        company.studio_id = None
    else:
        partner = await studio(session, org, data.code)
        if company.studio_id or str(partner.id) != str(data.studio_id):
            raise HTTPException(409, "Verbindung prüfen")
        company.studio_id = partner.id
    await session.flush()


async def summary(session, org, user):
    def amount(state, value):
        return func.coalesce(func.sum(case((Lead.deal_state == state, value), else_=0)), 0)

    # Round each offer to whole cents before summing. Widen before multiplication.
    tax = (cast(Lead.net_cents, BigInteger) * Lead.tax_bp + 5000) // 10000
    gross = Lead.net_cents + tax
    totals = (await session.execute(select(
        func.count().label("inquiries"), amount("quoted", 1).label("offered"),
        amount("won", 1).label("won"), amount("lost", 1).label("lost"), amount("paid", 1).label("paid"),
        amount("quoted", gross).label("open_gross"), amount("won", gross).label("won_gross"),
        amount("paid", gross).label("paid_gross"), amount("paid", Lead.net_cents).label("paid_net"),
    ).select_from(Lead).where(Lead.org_id == org))).mappings().one()
    company = await session.get(Company, org)
    partner = await session.get(Company, company.studio_id) if company.studio_id else None
    is_owner = await owner(session, org, user)
    portfolio = []
    if company.studio_code and is_owner:
        result = await session.execute(select(Company.name, func.count(Lead.id),
            func.sum(case((Lead.source == "website", 1), else_=0)))
            .outerjoin(Lead, Lead.org_id == Company.id).where(Company.studio_id == org)
            .group_by(Company.id, Company.name).order_by(Company.name))
        portfolio = [dict(name=name, inquiries=count, website=web) for name, count, web in result]
    return dict(**totals, form=company.business_form if is_owner else None,
                code=company.studio_code if is_owner else None,
                studio=partner.name if partner else None, portfolio=portfolio)
