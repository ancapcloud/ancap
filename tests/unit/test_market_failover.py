from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from app.services import pc_provider as pc
from app.services import workflow_market as market


def test_pinned_price_and_route():
    recipe = NS(
        price_eur=Decimal(".01"),
        steps={
            "mode": "sequential",
            "steps": [{"instruction": "do"}] * 2,
            "qwen_pair": {"primary": "pc", "reserve": "home", "price": "0.13"},
        },
    )
    offers = {
        key: (NS(model=model, price_eur=Decimal(".13"), calls_left=2), key)
        for key, model in [("pc", pc.MODEL), ("home", pc.CPU_MODEL)]
    }
    assert market.cost(recipe, offers) == 27
    assert market.resolve(recipe, offers)["steps"][0]["fallback_id"] == "home"
    assert market.resolve(recipe, offers, "home")["steps"][0]["fallback_id"] is None
    offers["pc"][0].calls_left = 1
    assert market.resolve(recipe, offers)["steps"][0]["offer_id"] == "home"
    assert market.cost(recipe, offers, "home") is None
    del offers["pc"]
    assert market.cost(recipe, offers) == 27
    offers["home"][0].price_eur = Decimal(".14")
    assert market.resolve(recipe, offers) is None


@pytest.mark.asyncio
async def test_sales_only_repeat_same_buyer_recipe():
    now = datetime.now(UTC)

    async def stream():
        for recipe, user, internal, age in [
            ("a", "u", True, 34),
            ("a", "u", False, 31),
            ("a", "u", False, 1),
            ("b", "u", False, 1),
            ("a", "v", False, 1),
        ]:
            yield recipe, recipe, user, Decimal(2), now - timedelta(days=age), internal

    report = await market.summarize(stream(), now - timedelta(days=30))
    assert report["internal"] == 1 and report["paid"] == 4 and report["repeat"] == 1
    assert (
        report["buyers"] == 2 and report["last_30d"] == "6" and report["earned"] == "8"
    )


@pytest.mark.asyncio
async def test_worker_must_match_model():
    node = NS(id=uuid4(), owner_id=uuid4(), metrics={"qwen_cpu": True})
    worker = pc.Worker(node.id, node.owner_id, pc.CPU_MODEL)
    assert worker.key == pc.agent_key(node)
    assert await pc.generate(worker, pc.MODEL, "test") is None
