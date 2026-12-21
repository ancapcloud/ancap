"""Renew only explicitly opted-in local Qwen offers. No purchases or transfers."""

import asyncio
import logging
from datetime import datetime, timedelta
from time import monotonic

from cryptography.exceptions import InvalidTag
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db.models import AIProviderListing as Listing
from app.db.models import ComputeNode
from app.db.models import WorkflowConnection as Connection
from app.db.session import SessionLocal
from app.services import ai_providers, pc_provider

log = logging.getLogger(__name__)


def reset_day(row, conn, stamp):
    policy = conn.config_json.get("renewal")
    day = stamp.date().isoformat()
    if (
        conn.kind == "pc_qwen"
        and policy
        and policy["listing"] == str(row.id)
        and day > policy["day"]
    ):
        row.calls_left = policy["limit"]
        conn.config_json = {**conn.config_json, "renewal": {**policy, "day": day}}


async def refresh(row, conn, node, stamp):
    policy = conn.config_json.get("renewal")
    if not policy or policy["listing"] != str(row.id):
        return
    if (
        row.status != "published"
        or conn.kind != "pc_qwen"
        or row.model not in pc_provider.MODELS
        or policy["price"] != str(row.price_eur)
        or not node
        or not node.enabled
        or str(node.owner_id) != str(conn.owner_user_id)
        or str(node.id) != conn.config_json["node"]
    ):
        row.paid_consent_at = None
        row.calls_left = 0
        conn.config_json = {k: v for k, v in conn.config_json.items() if k != "renewal"}
        return
    if (
        not node.seen_at
        or node.seen_at <= stamp - timedelta(seconds=90)
        or not (node.metrics or {}).get(pc_provider.MODELS[row.model])
    ):
        row.paid_consent_at = None
        return
    if (
        not row.checked_at
        or row.checked_at <= stamp - timedelta(hours=23, minutes=55)
        or policy.get("retry")
    ):
        if policy.get("retry") and datetime.fromisoformat(policy["retry"]) > stamp:
            return
        started = monotonic()
        if not await ai_providers.probe(conn, row.model):
            row.paid_consent_at = None
            conn.config_json = {
                **conn.config_json,
                "renewal": {
                    **policy,
                    "retry": (stamp + timedelta(minutes=5)).isoformat(),
                },
            }
            return
        row.checked_at = stamp
        row.latency_ms = max(1, int((monotonic() - started) * 1000))
        policy = {k: v for k, v in policy.items() if k != "retry"}
        conn.config_json = {**conn.config_json, "renewal": policy}
    reset_day(row, conn, stamp)
    if row.calls_left and (
        not row.paid_consent_at
        or row.paid_consent_at <= stamp - timedelta(hours=23, minutes=55)
    ):
        row.paid_consent_at = stamp


async def tick():
    query = (
        select(Listing, Connection)
        .join(Connection)
        .where(
            Connection.kind == "pc_qwen",
            Connection.config_json["renewal"]["listing"].as_string().is_not(None),
        )
    )
    async with SessionLocal() as s:
        keys = list(await s.scalars(query))
        ids = [row.id for row in keys]
    for key in ids:
        try:
            async with SessionLocal.begin() as s:
                pair = (
                    await s.execute(
                        query.where(Listing.id == key).with_for_update(skip_locked=True)
                    )
                ).one_or_none()
                if pair:
                    row, conn = pair
                    # Do not lock the node while waiting for its authenticated answer.
                    node = await s.get(ComputeNode, conn.config_json["node"])
                    await refresh(row, conn, node, ai_providers.now())
        except (
            SQLAlchemyError,
            InvalidTag,
            KeyError,
            TypeError,
            ValueError,
            RuntimeError,
            OSError,
        ) as exc:
            log.warning("Qwen renewal failed (%s)", type(exc).__name__)


async def worker():
    from scripts.qwen_demand_pricing import tick_opted_in

    next_price_tick = 0.0
    while True:
        await asyncio.sleep(30)
        try:
            if get_settings().ff_ai_paid_calls:
                await tick()
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            log.warning("Offer renewal unavailable (%s)", type(exc).__name__)
        if get_settings().ff_ai_paid_calls and monotonic() >= next_price_tick:
            next_price_tick = monotonic() + 1800
            try:
                await tick_opted_in()
            except (SQLAlchemyError, RuntimeError, OSError) as exc:
                log.warning("Qwen demand pricing unavailable (%s)", type(exc).__name__)
