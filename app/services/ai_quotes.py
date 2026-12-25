"""Buyer-only snapshots. Never authorize execution or move ACP."""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import AIModelQuote as Quote
from app.schemas.ai_providers import QuoteRequest, SavedQuote
from app.services import ai_providers as providers


def view(row, status):
    # Ordered public terms, including repeated offers; never return the
    # stored seller, connection or allocation identifiers.
    offers = {offer["id"]: offer for offer in row.terms["offers"]}
    return SavedQuote(
        **row.terms["request"],
        id=row.id,
        created_at=row.created_at,
        expires_at=row.expires_at,
        status=status,
        estimate=row.terms["estimate"],
        offer_terms=[
            {field: offers[offer_id][field] for field in ("id", "model", "price_eur")}
            for offer_id in row.terms["request"]["offer_ids"]
        ],
    )


async def refresh(session, row):
    if row.expires_at <= providers.now():
        return view(row, "expired")
    body = QuoteRequest.model_validate(row.terms["request"])
    try:
        _, current, _ = await providers.draft_terms(session, row.buyer_id, body)
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        return view(row, "unavailable")
    current["request"] = row.terms["request"]
    return view(row, "current" if current == row.terms else "changed")


async def read(session, buyer, quote_id):
    row = await session.scalar(
        select(Quote).where(Quote.id == str(quote_id), Quote.buyer_id == str(buyer))
    )
    if row is None:
        raise HTTPException(404, "Quote not found")
    return await refresh(session, row)


async def save(session, buyer, body):
    request = body.model_dump(mode="json")
    query = select(Quote).where(
        Quote.buyer_id == str(buyer), Quote.request_id == str(body.request_id)
    )
    row = await session.scalar(query)
    if row is None:
        created = providers.now()
        _, terms, valid_until = await providers.draft_terms(session, buyer, body)
        terms["request"] = request
        statement = (
            insert(Quote)
            .values(
                buyer_id=str(buyer),
                request_id=str(body.request_id),
                created_at=created,
                expires_at=min(created + timedelta(minutes=15), valid_until),
                terms=terms,
            )
            .on_conflict_do_nothing(constraint="uq_ai_quote_request")
            .returning(Quote)
        )
        inserted = await session.scalar(statement)
        if inserted is not None:
            return view(inserted, "current")
        row = (await session.execute(query)).scalar_one()
    if row.terms["request"] != request:
        raise HTTPException(409, "Request ID already used for different terms")
    return await refresh(session, row)
