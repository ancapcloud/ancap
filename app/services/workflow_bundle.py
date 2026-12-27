"""Single escrow for authored steps and consented public Compute processing."""

import json
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.config import get_settings
from app.db.models import ComputeNode, ComputeOrder, WorkflowRecipe
from app.services import compute_orders as compute
from app.services.ai_require import require
from app.services.eur_pricing import eur_to_acp
from app.services.workflow_recipe import inventory, policy, resolve
from app.services.workflow_recipe import spec as recipe_spec
from app.services.marketplace_quote import QuoteLine, allocate


def available(node, operation, units, grant=None):
    return (
        node
        and get_settings().ff_compute_orders
        and compute.ready(node)
        and node.metrics.get("catalog_v2")
        and (operation == "stats" or compute.device(node, operation))
        and node.benchmark.get("allow_bundle")
        and node.benchmark.get("operation") == operation
        and node.price_eur
        and (
            node.benchmark.get("grant") == grant
            if grant
            else eur_to_acp(compute.price_for(node)) * 100 == units
        )
    )


async def prepare(s, buyer, body):
    bundle = {"nodes": [], "attempts": [], "units": 0, "author_units": 0}
    sellers = set()
    if body.recipe_id:
        recipe = await s.get(WorkflowRecipe, str(body.recipe_id))
        require(recipe and str(recipe.author_id) != str(buyer), "Recipe mismatch")
        expected = recipe_spec(recipe)
        if policy(recipe):
            expected = resolve(recipe, await inventory(s), str(buyer))
        require(
            expected
            == {
                "mode": body.mode,
                "steps": [step.model_dump(mode="json") for step in body.steps],
            },
            "Recipe changed, refresh before confirming",
        )
        bundle.update(
            author=str(recipe.author_id),
            recipe=str(recipe.id),
            author_units=int(eur_to_acp(recipe.price_eur) * 100),
        )
        sellers.add(str(recipe.author_id))
    spec = body.compute
    if spec:
        require(spec.consent_public, "Public summary requires consent")
        from app.services.compute_health_reserve import may_take_optional

        units = int(spec.charge_acp * 100)
        owners = set()
        for key in [spec.node_id] + ([spec.backup_id] if spec.backup_id else []):
            node = await s.scalar(
                select(ComputeNode).where(ComputeNode.id == str(key), compute.idle())
            )
            require(
                available(node, spec.operation, units)
                and await may_take_optional(s, node)
                and str(node.owner_id) != str(buyer)
                and node.owner_id not in owners,
                "Node unavailable or same owner",
            )
            owners.add(node.owner_id)
            sellers.add(str(node.owner_id))
            bundle["nodes"].append(
                {
                    "id": str(key),
                    "owner": str(node.owner_id),
                    "grant": node.benchmark.get("grant"),
                }
            )
        bundle.update(operation=spec.operation, units=units)
    return bundle, sellers


async def advance(s, order, bundle, text):
    """Return pending, completed or exhausted. Only the parent owns funds."""
    now = compute.now()
    attempts = bundle["attempts"]
    if attempts:
        child = await s.get(ComputeOrder, attempts[-1], with_for_update=True)
        require(
            child and child.terms["parent"] == str(order.quote_id),
            "Unknown compute attempt",
        )
        if child.status == "submitted":
            if child.operation == "stats":
                return False, text + "\n\n" + json.dumps(child.counts, sort_keys=True)
            return False, child.answer
        if child.status in compute.ACTIVE:
            if child.deadline > now:
                if child.status == "running":
                    return True, None
                assigned = await s.get(ComputeNode, child.node_id)
                if (
                    assigned
                    and compute.current(assigned)
                    and (
                        child.operation == "stats"
                        or compute.device(assigned, child.operation)
                    )
                ):
                    return True, None
            await compute.finish(s, child)
    if not text or len(text) > 2000 or "\x00" in text or now >= order.due_at:
        return False, None
    for target in bundle["nodes"]:
        if target["id"] in bundle.get("tried", []):
            continue
        bundle.setdefault("tried", []).append(target["id"])
        node = await s.scalar(
            select(ComputeNode)
            .where(ComputeNode.id == target["id"], compute.idle())
            .with_for_update(skip_locked=True)
        )
        op = bundle["operation"]
        units = bundle["units"]
        if (
            not available(node, op, units, target.get("grant"))
            or str(node.owner_id) != target["owner"]
        ):
            continue
        key = str(uuid4())
        attempts.append(key)
        bundle["winner"] = target["owner"]
        (share,) = allocate([QuoteLine(target["owner"], "compute", units)])
        s.add(
            ComputeOrder(
                id=key,
                buyer_id=order.routing["buyer"],
                node_id=node.id,
                owner_id=node.owner_id,
                status="queued",
                deadline=min(now + timedelta(seconds=175), order.due_at),
                payload=text,
                terms={
                    "parent": str(order.quote_id),
                    "device": "cpu" if op == "stats" else compute.device(node, op),
                    "operation": op,
                    "gross": units,
                    "net": share.payout,
                    "fee": share.platform_fee,
                },
            )
        )
        from app.services.compute_splice import yield_node

        await yield_node(s, node.id)
        compute.consume(node)
        return True, None
    return False, None


def extra_lines(bundle):
    lines = []
    if bundle.get("author"):
        lines.append(QuoteLine(bundle["author"], "workflow", bundle["author_units"]))
    if bundle.get("winner"):
        lines.append(QuoteLine(bundle["winner"], "compute", bundle["units"]))
    return lines


async def close(s, order, pay):
    attempts = (order.routing or {}).get("bundle", {}).get("attempts", [])
    if attempts:
        child = await s.get(ComputeOrder, attempts[-1], with_for_update=True)
        require(
            child
            and child.terms["parent"] == str(order.quote_id)
            and (not pay or child.status == "submitted"),
            "Invalid compute settlement",
        )
        child.status = "paid" if pay else "refunded"
        child.payload = None
