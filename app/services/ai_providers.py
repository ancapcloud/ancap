"""Only an owner-bound model connector may be used for a synthetic check."""

import asyncio
import secrets
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from time import monotonic

import httpx
from cryptography.exceptions import InvalidTag
from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.db.models import AIProviderListing as Listing
from app.db.models import WorkflowConnection as Connection
from app.schemas.ai_providers import (
    DraftEstimate,
    ModelEstimate,
    ModelOffer,
    ProviderView,
)
from app.services import pc_provider
from app.services.eur_pricing import eur_to_acp
from app.services.hosted_models import (
    HOSTED_KINDS,
    LISTING_KINDS,
    call_hosted,
    default_model,
    hosted_complete,
)
from app.services.marketplace_quote import QuoteLine, allocate
from app.services.qwen_price_policy import CAP, partner_id, reciprocal_opt_in
from app.services.racp_decimal import RACP_PER_ACP

TTL = timedelta(hours=24)


def now():
    return datetime.now(UTC)


def matching_connection(row, conn):
    return conn.kind in LISTING_KINDS and default_model(conn.kind, conn.config_json) == row.model


def eligible(row, conn):
    return (
        row.status == "published"
        and row.checked_at
        and row.checked_at + TTL > now()
        and row.calls_left > 0
        and row.paid_consent_at
        and matching_connection(row, conn)
    )


def view(row, conn=None):
    result = ProviderView.model_validate(row)
    if conn is not None:
        result.connection_model_matches = matching_connection(row, conn)
    if conn and conn.kind == "pc_qwen":
        policy = conn.config_json.get("renewal", {})
        if policy.get("listing") == str(row.id):
            result.daily_limit = policy["limit"]
    result.paid_enabled = get_settings().ff_ai_paid_calls
    if result.status in ("verified", "published") and result.checked_at <= now() - TTL:
        result.status = "expired"
    return result


def owned(owner):
    return (
        select(Listing, Connection)
        .join(Connection)
        .where(
            Connection.owner_user_id == owner,
            Connection.kind.in_(LISTING_KINDS),
        )
    )


async def register(session, owner, body):
    connection = await session.scalar(
        select(Connection)
        .where(
            Connection.id == str(body.connection_id),
            Connection.owner_user_id == owner,
            Connection.kind.in_(LISTING_KINDS),
        )
        .with_for_update()
    )
    if not connection:
        raise HTTPException(404, "Model connection not found")
    stmt = (
        insert(Listing)
        .values(
            connection_id=connection.id,
            model=default_model(connection.kind, connection.config_json),
            price_eur=body.price_eur,
            status="pending",
        )
        .on_conflict_do_nothing(index_elements=[Listing.connection_id])
        .returning(Listing)
    )
    row = await session.scalar(stmt)
    if not row:
        raise HTTPException(409, "Connection already registered")
    return view(row, connection)


async def mine(session, owner):
    return [
        view(row, conn)
        for row, conn in (
            await session.execute(owned(owner).order_by(Listing.id))
        ).all()
    ]


async def remove(session, owner, listing_id):
    connections = select(Connection.id).where(Connection.owner_user_id == owner)
    removed = await session.scalar(
        delete(Listing)
        .where(Listing.id == str(listing_id), Listing.connection_id.in_(connections))
        .returning(Listing.id)
    )
    if not removed:
        raise HTTPException(404, "Offer not found")


async def probe(connection, model):
    challenge = secrets.token_hex(8)
    key = pc_provider.credential(connection)
    if isinstance(key, pc_provider.Worker):
        return (
            await pc_provider.generate(
                key,
                model,
                f"Copy this string exactly. Output only the string, no punctuation or explanation: {challenge}",
            )
            == challenge
        )
    if not key.strip():
        return False
    text, payload = await asyncio.wait_for(
        call_hosted(
            connection.kind,
            key,
            model,
            f"Reply with only this exact code: {challenge}",
            max_tokens=40,
            timeout=10,
        ),
        timeout=12,
    )
    return text.strip() == challenge and hosted_complete(connection.kind, payload)


async def check(session, owner, listing_id, publish):
    pair = (
        await session.execute(owned(owner).where(Listing.id == str(listing_id)))
    ).one_or_none()
    if not pair:
        raise HTTPException(404, "Offer not found")
    listing, connection = pair
    if not matching_connection(listing, connection):
        raise HTTPException(409, "Listing model no longer matches connection")
    stamp = now()
    start = monotonic()
    try:
        passed = await probe(connection, listing.model)
    except (
        httpx.HTTPError,
        TimeoutError,
        ValueError,
        InvalidTag,
        RuntimeError,
        KeyError,
        TypeError,
        AttributeError,
    ):
        passed = False
    status = ("published" if publish else "verified") if passed else "failed"
    # Ignore stale responses if a newer probe finished first or the offer was removed.
    stmt = (
        update(Listing)
        .where(
            Listing.id == str(listing_id),
            (Listing.checked_at.is_(None) | (Listing.checked_at < stamp)),
        )
        .values(
            status=status,
            paid_consent_at=None,
            calls_left=0,
            checked_at=stamp,
            latency_ms=int((monotonic() - start) * 1000),
        )
        .returning(Listing)
    )
    refreshed = await session.scalar(stmt.execution_options(populate_existing=True))
    if not refreshed:
        raise HTTPException(409, "Offer changed during verification")
    if connection.kind == "pc_qwen":
        await session.refresh(connection, with_for_update=True)
        connection.config_json = {
            k: v for k, v in connection.config_json.items() if k != "renewal"
        }
    return view(refreshed, connection)


async def resolve_step_offer(session, owner, offer_id, *, draft=False):
    """Public offers are available for comparison only until provider settlement exists."""
    pair = (
        await session.execute(
            select(Listing, Connection.owner_user_id)
            .join(Connection)
            .where(
                Listing.id == offer_id,
                Listing.status.in_(("published", "verified")),
                Listing.checked_at > now() - TTL,
                Connection.kind.in_(HOSTED_KINDS),
            )
        )
    ).one_or_none()
    if pair:
        listing, seller = pair
        if str(seller) == str(owner):
            connection = await session.scalar(
                select(Connection).where(
                    Connection.id == listing.connection_id,
                    Connection.owner_user_id == str(owner),
                    Connection.kind.in_(HOSTED_KINDS),
                )
            )
            if connection and listing.model == default_model(
                connection.kind, connection.config_json
            ):
                return connection
        elif listing.status == "published":
            if draft:
                return None
            raise HTTPException(
                409, "Third-party offers are available for draft comparison only"
            )
    raise HTTPException(
        409,
        "Model offer unavailable or expired. Refresh verification or change the step.",
    )


async def estimate_draft(session, owner, body):
    """Price external calls only. No prompts, provider calls, reservations or transfers."""
    estimate, _, _ = await draft_terms(session, owner, body)
    return estimate


async def draft_terms(session, owner, body):
    from dataclasses import asdict

    counts = Counter(str(offer) for offer in body.offer_ids)
    pairs = (
        await session.execute(
            select(Listing, Connection.owner_user_id)
            .join(Connection)
            .where(
                Listing.id.in_(list(counts)),
                Listing.status == "published",
                Listing.checked_at > now() - TTL,
                Connection.kind.in_(LISTING_KINDS),
                Connection.owner_user_id != str(owner),
            )
            .order_by(Listing.id)
        )
    ).all()
    if len(pairs) != len(counts):
        raise HTTPException(409, "Select current external offers only")
    amounts = Counter()
    eur = Decimal(0)
    for offer, seller in pairs:
        calls = counts[str(offer.id)] * body.rows
        eur += offer.price_eur * calls
        amounts[str(seller)] += int(eur_to_acp(offer.price_eur) * 100) * calls
    lines = allocate(
        [QuoteLine(seller, "ai", amount) for seller, amount in amounts.items()]
    )
    charge = Decimal(sum(line.charge for line in lines)).scaleb(-2)
    estimate = DraftEstimate(
        requests=len(body.offer_ids) * body.rows,
        price_eur=eur,
        charge_acp=charge,
        racp_equivalent=charge * RACP_PER_ACP,
        fee_acp=Decimal(sum(line.platform_fee for line in lines)).scaleb(-2),
        provider_acp=Decimal(sum(line.payout for line in lines)).scaleb(-2),
    )
    terms = {
        "offers": [
            {
                "id": str(o.id),
                "model": o.model,
                "seller": str(s),
                "connection": str(o.connection_id),
                "price_eur": str(o.price_eur),
            }
            for o, s in pairs
        ],
        "allocations_acp_hundredths": [asdict(line) for line in lines],
        "estimate": estimate.model_dump(mode="json"),
    }
    return estimate, terms, min(o.checked_at + TTL for o, _ in pairs)


async def catalog(session, offset, limit, *, runtime="all", sort="price", model_query=None, offer_id=None, buyer=None):
    # Filtering and ordering must happen before pagination. The UUID is a
    # stable tie-breaker, so the look-ahead row never replaces a page member.
    query = (
        select(Listing, Connection)
        .join(Connection)
        .where(Listing.status == "published", Listing.checked_at > now() - TTL)
    )
    if offer_id is not None:
        query = query.where(Listing.id == str(offer_id))
    if buyer is not None:
        query = query.where(Connection.owner_user_id != str(buyer))
    if runtime == "local":
        query = query.where(Connection.kind == "pc_qwen")
    elif runtime == "hosted":
        query = query.where(Connection.kind != "pc_qwen")
    if model_query:
        # Search only the already-public model name. Bound parameters and
        # escape literal LIKE metacharacters, including the escape character.
        query = query.where(Listing.model.icontains(model_query, autoescape=True))
    ordering = {
        "price": Listing.price_eur,
        "latency": Listing.latency_ms.asc().nulls_last(),
        "freshness": Listing.checked_at.desc(),
    }[sort]
    rows = (await session.execute(
        query.order_by(ordering, Listing.id).offset(offset).limit(limit)
    )).all()
    opted = {
        str(offer.id): (conn.config_json or {}).get("qwen_demand_pricing")
        for offer, conn in rows if conn.kind == "pc_qwen"
    }
    partners = {key: partner_id(policy, key) for key, policy in opted.items()}
    active_partners = {value for value in partners.values() if value is not None}
    matched = {}
    if active_partners and get_settings().ff_ai_paid_calls and eur_to_acp(Decimal("0.03")) == CAP:
        candidates = await session.execute(
            select(Listing.id, Connection.config_json)
            .join(Connection)
            .where(Listing.id.in_(active_partners), Listing.status == "published",
                   Connection.kind == "pc_qwen")
        )
        matched = {str(key): (cfg or {}).get("qwen_demand_pricing") for key, cfg in candidates}
    return [
        public_offer(
            row, conn,
            demand_price_cap_acp=CAP if reciprocal_opt_in(
                opted.get(str(row.id)), matched.get(partners.get(str(row.id))), str(row.id)
            ) else None,
            runtime="local" if conn.kind == "pc_qwen" else "hosted",
        )
        for row, conn in rows
    ]


async def exact_public_offer(session, key, *, buyer=None):
    """Only share current orderable public terms; hide why other IDs are missing."""
    rows = await catalog(session, 0, 1, offer_id=key, buyer=buyer)
    return rows[0] if rows and rows[0].paid_available and rows[0].check_fresh else None


async def inspect_team_offers(session, buyer, keys):
    """Bounded, buyer-scoped snapshot of requested orderable public terms."""
    if not get_settings().ff_ai_paid_calls:
        return []
    rows = (await session.execute(
        select(Listing, Connection)
        .join(Connection)
        .where(
            Listing.id.in_([str(key) for key in keys]),
            Listing.status == "published",
            Listing.checked_at > now() - TTL,
            Connection.owner_user_id != str(buyer),
        )
    )).all()
    # Do not expose connection metadata or a reason for missing private offers.
    terms = {
        str(row.id): public_offer(row, conn, runtime="local" if conn.kind == "pc_qwen" else "hosted")
        for row, conn in rows if eligible(row, conn)
    }
    return [terms[str(key)] for key in keys
            if str(key) in terms and terms[str(key)].paid_available]


def public_offer(row, conn, *, demand_price_cap_acp=None, runtime="hosted"):
    """Estimate a standalone request in hundredths of ACP, with no tier discount."""
    charge = eur_to_acp(row.price_eur)
    (line,) = allocate([QuoteLine(str(row.id), "ai", int(charge * 100))])
    check_fresh = bool(row.checked_at and row.checked_at > now() - TTL)
    paid_available = (
        get_settings().ff_ai_paid_calls
        and bool(eligible(row, conn))
    )
    return ModelOffer(
        demand_price_cap_acp=demand_price_cap_acp,
        paid_available=paid_available,
        id=row.id,
        model=row.model,
        price_eur=row.price_eur,
        checked_at=row.checked_at,
        latency_ms=row.latency_ms,
        runtime="local" if runtime == "local" else "hosted",
        check_fresh=check_fresh,
        per_request=ModelEstimate(
            charge_acp=charge,
            racp_equivalent=charge * RACP_PER_ACP,
            fee_acp=Decimal(line.platform_fee).scaleb(-2),
            provider_acp=Decimal(line.payout).scaleb(-2),
        ),
    )
