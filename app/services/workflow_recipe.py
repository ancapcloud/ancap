"""Recipe shape, Qwen pairing, and live offer inventory without checkout imports."""

from decimal import Decimal

from sqlalchemy import select

from app.db.models import AIProviderListing as Listing
from app.db.models import WorkflowConnection as Connection
from app.services import ai_providers as providers
from app.services import pc_provider


def spec(recipe):
    return (
        {"mode": recipe.steps["mode"], "steps": recipe.steps["steps"]}
        if isinstance(recipe.steps, dict)
        else {"steps": recipe.steps, "mode": "sequential"}
    )


def policy(recipe):
    return recipe.steps.get("qwen_pair") if isinstance(recipe.steps, dict) else None


def resolve(recipe, offers, buyer=None):
    data = spec(recipe)
    pair = policy(recipe)
    if not pair:
        return data
    usable = []
    for oid, model in [
        (pair["primary"], pc_provider.MODEL),
        (pair["reserve"], pc_provider.CPU_MODEL),
    ]:
        if oid not in offers:
            continue
        provider, seller = offers[oid]
        if (
            seller != buyer
            and provider.model == model
            and provider.price_eur == Decimal(pair["price"])
            and provider.calls_left >= len(data["steps"])
        ):
            usable.append(oid)
    if not usable:
        return None
    return {
        "mode": data["mode"],
        "steps": [
            {
                **step,
                "offer_id": usable[0],
                "fallback_id": usable[1] if len(usable) > 1 else None,
            }
            for step in data["steps"]
        ],
    }


async def inventory(s):
    rows = await s.execute(
        select(Listing, Connection)
        .join(Connection)
        .where(
            Listing.status == "published",
            Listing.checked_at > providers.now() - providers.TTL,
            Listing.calls_left > 0,
        )
    )
    return {
        str(row.id): (row, str(conn.owner_user_id))
        for row, conn in rows
        if providers.eligible(row, conn)
    }
