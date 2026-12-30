from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response

from app.api.deps import (
    CommittedDbSession,
    DbSession,
    require_auth,
    require_platform_admin,
)
from app.schemas.ai_providers import (
    BuyerOrder,
    CallBudget,
    DisputeResolution,
    DraftEstimate,
    DraftEstimateRequest,
    ModelOffer,
    OpenDispute,
    OptimizeRequest,
    OrderDecision,
    OrderView,
    PaidConsent,
    PaidRequest,
    PaidWorkflow,
    ProviderCheck,
    ProviderCreate,
    ProviderView,
    Publication,
    QuoteRequest,
    Recipe,
    SavedQuote,
    SubscriptionRequest,
    SubscriptionView,
)
from app.services import ai_execution, ai_orders, ai_quotes, paid_workflows, pc_provider
from app.services import ai_providers as providers
from app.services import workflow_market as market
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(tags=["AI Marketplace"])


@router.get("/ai-models/market")
async def recipe_catalog(
    session: DbSession,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=50),
):
    response.headers["Cache-Control"] = "no-store"
    return await market.catalog(session, offset, limit)


@router.get("/ai-models/my-recipes")
async def own_recipes(
    session: DbSession, response: Response, user_id: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await market.owned(session, user_id)


@router.post("/ai-models/recipes/{key}/publication")
async def publish(
    key: UUID,
    body: Publication,
    session: CommittedDbSession,
    user_id: str = Depends(require_auth),
):
    return await market.publish(session, user_id, key, body)


@router.post("/ai-models/optimize")
async def optimize(
    body: OptimizeRequest, session: DbSession, response: Response, user_id: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(key=f"optimize:{user_id}", limit=20, window_seconds=60)
    return await market.optimize(session, user_id, body)


@router.get("/ai-models/network-income")
async def network_income(session: DbSession, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await market.network_income(session)


@router.get("/ai-models/earnings")
async def earnings(
    session: DbSession, response: Response, user_id: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await market.earnings(session, user_id)


@router.post("/ai-models/recipes/{key}/subscriptions", response_model=SubscriptionView)
async def subscribe(
    key: UUID,
    body: SubscriptionRequest,
    session: CommittedDbSession,
    user_id: str = Depends(require_auth),
):
    return await market.subscribe(session, user_id, key, body)


@router.get("/ai-models/subscriptions", response_model=list[SubscriptionView])
async def schedules(
    session: DbSession, response: Response, user_id: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await market.subscriptions(session, user_id)


@router.delete("/ai-models/subscriptions/{key}", response_model=SubscriptionView)
async def cancel(
    key: UUID, session: CommittedDbSession, user_id: str = Depends(require_auth)
):
    return await market.cancel(session, user_id, key)


@router.post("/ai-models/recipes", status_code=201)
async def publish_recipe(
    body: Recipe, session: CommittedDbSession, user_id: str = Depends(require_auth)
):
    from uuid import uuid4

    from app.db.models import WorkflowRecipe

    await enforce_rate_limit(key=f"recipe:{user_id}", limit=10, window_seconds=60)
    ai_orders.require(
        body.mode != "synthesis" or len(body.steps) >= 3,
        "Synthesis needs two inputs and one final step",
    )
    key = str(uuid4())
    session.add(
        WorkflowRecipe(
            id=key,
            author_id=str(user_id),
            steps={"mode": body.mode, "steps": body.model_dump(mode="json")["steps"]},
            price_eur=body.price_eur,
        )
    )
    return {"id": key}


@router.get("/ai-models/recipes/{key}")
async def load_recipe(
    key: UUID, session: DbSession, user_id: str = Depends(require_auth)
):
    from app.db.models import WorkflowRecipe

    row = await session.get(WorkflowRecipe, str(key))
    ai_orders.require(row, "Recipe unavailable")
    offers = await market.inventory(session)
    data = market.resolve(row, offers, str(user_id))
    ai_orders.require(data, "Offer unavailable")
    total = market.cost(row, offers, str(user_id))
    return {
        "id": row.id,
        "steps": data["steps"],
        # The inspected route may differ from the anonymous catalogue (e.g.
        # the buyer owns the primary of a pair). Only expose public terms.
        "offer_terms": (
            [
                {
                    "id": step["offer_id"],
                    "model": offers[step["offer_id"]][0].model,
                    "price_eur": str(offers[step["offer_id"]][0].price_eur),
                }
                for step in data["steps"]
            ]
            if total is not None
            else []
        ),
        "total_acp": str(total) if total is not None else None,
        "automatic_pair": bool(market.policy(row)),
        "route_models": (
            [
                pc_provider.CPU_MODEL
                if data["steps"][0]["offer_id"] == market.policy(row)["reserve"]
                else pc_provider.MODEL
            ]
            + ([pc_provider.CPU_MODEL] if data["steps"][0].get("fallback_id") else [])
        )
        if market.policy(row)
        else [],
        "mode": "sequential" if isinstance(row.steps, list) else row.steps["mode"],
        "author_id": row.author_id,
        "price_eur": str(row.price_eur),
    }


@router.post("/ai-providers/{listing_id}/budget", response_model=ProviderView)
async def call_budget(
    listing_id: UUID,
    body: CallBudget,
    session: CommittedDbSession,
    user_id: str = Depends(require_auth),
):
    return await ai_execution.consent(
        session, user_id, listing_id, body.calls, body.renew_daily
    )


@router.post(
    "/ai-models/quotes/{quote_id}/workflow", response_model=BuyerOrder, status_code=202
)
async def start_workflow(
    quote_id: UUID,
    body: PaidWorkflow,
    tasks: BackgroundTasks,
    user_id: str = Depends(require_auth),
):
    await enforce_rate_limit(key=f"paid-model:{user_id}", limit=10, window_seconds=60)
    order = await paid_workflows.start(user_id, quote_id, body)
    tasks.add_task(paid_workflows.run, quote_id)
    return order


@router.post("/ai-providers/{listing_id}/consent", response_model=ProviderView)
async def paid_consent(
    listing_id: UUID,
    body: PaidConsent,
    session: CommittedDbSession,
    user_id: str = Depends(require_auth),
):
    return await ai_execution.consent(session, user_id, listing_id, body.allow_one_call)


@router.post("/ai-models/quotes/{quote_id}/execute", response_model=BuyerOrder)
async def execute_quote(
    quote_id: UUID,
    body: PaidRequest,
    response: Response,
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(key=f"paid-model:{user_id}", limit=10, window_seconds=60)
    return await ai_execution.execute(user_id, quote_id, body)


@router.get("/ai-models/orders", response_model=list[BuyerOrder])
async def buyer_orders(
    session: DbSession,
    response: Response,
    user_id: str = Depends(require_auth),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await ai_execution.inbox(session, user_id, offset, limit)


@router.get("/ai-models/disputes", response_model=list[OpenDispute])
async def disputes(
    session: DbSession,
    response: Response,
    operator: str = Depends(require_platform_admin),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await ai_orders.disputes(session, operator, offset, limit)


@router.get("/ai-models/orders/{quote_id}", response_model=BuyerOrder)
async def read_order(
    quote_id: UUID,
    session: DbSession,
    response: Response,
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    quote, order = await ai_orders.existing(session, quote_id, user_id)
    return ai_execution.buyer_view(order, quote)


@router.post("/ai-models/orders/{quote_id}/decision", response_model=OrderView)
async def decide_order(
    quote_id: UUID,
    body: OrderDecision,
    session: CommittedDbSession,
    user_id: str = Depends(require_auth),
):
    return await ai_orders.decide(session, quote_id, user_id, body)


@router.post("/ai-models/orders/{quote_id}/resolution", response_model=OrderView)
async def resolve_order(
    quote_id: UUID,
    body: DisputeResolution,
    session: CommittedDbSession,
    operator: str = Depends(require_platform_admin),
):
    return await ai_orders.resolve(session, quote_id, operator, body)


@router.post("/ai-models/quotes", response_model=SavedQuote)
async def save_quote(
    body: QuoteRequest,
    session: CommittedDbSession,
    response: Response,
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(key=f"model-quote:{user_id}", limit=30, window_seconds=60)
    return await ai_quotes.save(session, user_id, body)


@router.get("/ai-models/quotes/{quote_id}", response_model=SavedQuote)
async def read_quote(
    quote_id: UUID,
    session: DbSession,
    response: Response,
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await ai_quotes.read(session, user_id, quote_id)


@router.post("/ai-models/estimate", response_model=DraftEstimate)
async def estimate(
    body: DraftEstimateRequest, session: DbSession, user_id: str = Depends(require_auth)
):
    return await providers.estimate_draft(session, user_id, body)


@router.post("/ai-providers", status_code=201, response_model=ProviderView)
async def register(
    body: ProviderCreate, session: DbSession, user_id: str = Depends(require_auth)
):
    return await providers.register(session, user_id, body)


@router.get("/ai-providers", response_model=list[ProviderView])
async def mine(
    session: DbSession, response: Response, user_id: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await providers.mine(session, user_id)


@router.post("/ai-providers/{listing_id}/checks", response_model=ProviderView)
async def check(
    listing_id: UUID,
    body: ProviderCheck,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    await enforce_rate_limit(key=f"model-check:{user_id}", limit=10, window_seconds=60)
    return await providers.check(session, user_id, listing_id, body.publish_on_success)


@router.delete("/ai-providers/{listing_id}", status_code=204)
async def remove(
    listing_id: UUID, session: DbSession, user_id: str = Depends(require_auth)
):
    await providers.remove(session, user_id, listing_id)
    return Response(status_code=204)


@router.get("/ai-models", response_model=list[ModelOffer], response_model_exclude_none=True)
async def catalog(
    session: DbSession,
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    runtime: Literal["all", "hosted", "local"] = "all",
    sort: Literal["price", "latency", "freshness"] = "price",
    q: str | None = Query(None, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$"),
):
    response.headers["Cache-Control"] = "no-store"
    if q is not None and not q.strip():
        raise HTTPException(422, "Model name filter must not be blank")
    return await providers.catalog(session, offset, limit, runtime=runtime, sort=sort, model_query=q.strip() if q is not None else None)


@router.get("/ai-models/team-offers", response_model=list[ModelOffer], response_model_exclude_none=True)
async def team_offers(
    session: DbSession,
    response: Response,
    offer_id: list[UUID] = Query(..., min_length=2, max_length=5),
    user_id: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    if len(set(offer_id)) != len(offer_id):
        raise HTTPException(422, "Select distinct offers")
    return await providers.inspect_team_offers(session, user_id, offer_id)

async def _exact_public_offer(session, response, offer_id, *, buyer=None):
    cache = "private, no-store" if buyer is not None else "no-store"
    response.headers["Cache-Control"] = cache
    offer = await providers.exact_public_offer(session, offer_id, buyer=buyer)
    if offer is None:
        raise HTTPException(404, "Model offer unavailable", headers={"Cache-Control": cache})
    return offer


@router.get("/ai-models/offers/{offer_id}", response_model=ModelOffer, response_model_exclude_none=True)
async def public_offer(offer_id: UUID, session: DbSession, response: Response):
    return await _exact_public_offer(session, response, offer_id)


@router.get("/ai-models/offers/{offer_id}/buyer", response_model=ModelOffer, response_model_exclude_none=True)
async def buyer_offer(
    offer_id: UUID, session: DbSession, response: Response, user_id: str = Depends(require_auth),
):
    return await _exact_public_offer(session, response, offer_id, buyer=user_id)
