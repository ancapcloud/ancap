"""Recorded owner consent before a compute node can join."""

from fastapi import HTTPException
from sqlalchemy import select

from app.db.models import ComputeNodeConsent
from app.schemas.compute import (
    NODE_CONSENT_CLAUSES,
    NODE_TERMS_VERSION,
    NodeConsentAccept,
)
from app.services.compute_clock import now


def view(row: ComputeNodeConsent | None) -> dict:
    accepted = bool(
        row
        and row.withdrawn_at is None
        and row.terms_version == NODE_TERMS_VERSION
        and all(getattr(row, clause) is True for clause in NODE_CONSENT_CLAUSES)
    )
    payload = {
        "accepted": accepted,
        "terms_version": NODE_TERMS_VERSION,
        "terms_url": "/legal/terms",
        "consent_endpoint": "/v1/compute/node-consent",
        "silence_is_not_consent": True,
        "install_is_not_consent": True,
        "required_clauses": list(NODE_CONSENT_CLAUSES),
        "accepted_at": row.accepted_at if row else None,
        "withdrawn_at": row.withdrawn_at if row else None,
    }
    for clause in NODE_CONSENT_CLAUSES:
        payload[clause] = bool(row and getattr(row, clause) and accepted)
    payload["model_download"] = bool(accepted and row.model_download is True)
    return payload


async def model_download_allowed(session, owner_id: str) -> bool:
    return view(await current(session, owner_id))["model_download"]


async def current(session, owner_id: str) -> ComputeNodeConsent | None:
    return await session.scalar(
        select(ComputeNodeConsent).where(ComputeNodeConsent.owner_id == str(owner_id))
    )


async def require_active(session, owner_id: str) -> ComputeNodeConsent:
    row = await current(session, owner_id)
    if not view(row)["accepted"]:
        raise HTTPException(403, "Recorded node consent required")
    return row


async def accepted_owner_ids(session) -> set[str]:
    rows = (await session.scalars(select(ComputeNodeConsent))).all()
    return {str(row.owner_id) for row in rows if view(row)["accepted"]}


async def accept(session, owner_id: str, body: NodeConsentAccept) -> dict:
    stamp = now()
    row = await session.scalar(
        select(ComputeNodeConsent)
        .where(ComputeNodeConsent.owner_id == str(owner_id))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    values = {
        **{clause: True for clause in NODE_CONSENT_CLAUSES},
        "model_download": body.model_download is True,
    }
    if row is None:
        row = ComputeNodeConsent(
            owner_id=str(owner_id),
            terms_version=body.terms_version,
            accepted_at=stamp,
            withdrawn_at=None,
            **values,
        )
        session.add(row)
    else:
        row.terms_version = body.terms_version
        row.accepted_at = stamp
        row.withdrawn_at = None
        for clause, value in values.items():
            setattr(row, clause, value)
    await session.flush()
    return view(row)


async def withdraw(session, owner_id: str) -> dict:
    row = await session.scalar(
        select(ComputeNodeConsent)
        .where(ComputeNodeConsent.owner_id == str(owner_id))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.withdrawn_at is not None:
        raise HTTPException(409, "No active node consent to withdraw")
    row.withdrawn_at = now()
    row.model_download = False
    from app.services.compute_owner import pause_owner_nodes

    await pause_owner_nodes(session, owner_id)
    await session.flush()
    return view(row)
