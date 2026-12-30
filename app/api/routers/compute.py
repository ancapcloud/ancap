from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response

from app.api.deps import (
    CommittedDbSession,
    DbSession,
    require_auth,
    require_platform_admin,
)
from app.db.models import ComputeNode
from app.schemas.compute import (
    Assignment,
    DemandView,
    Enqueue,
    HealthReserveView,
    History,
    Inference,
    JobView,
    LearningCandidate,
    LearningView,
    Match,
    Metrics,
    ModelClassConsent,
    ModelClassConsentView,
    ModelIntakeView,
    ModelLoad,
    ModelLoadResult,
    ModelLoadView,
    NetworkPublicView,
    NetworkView,
    NodeConsentAccept,
    NodeConsentView,
    NodeOwnerControls,
    NodeView,
    ReassemblyView,
    Operation,
    OrderView,
    Price,
    Proof,
    ProviderAnswer,
    Purchase,
    Registered,
    Registration,
    Result,
    TrialView,
    Work,
)
from sqlalchemy import select

from app.services import compute_consent
from app.services import compute_health_reserve as health_reserve
from app.services import compute_internet_models as internet_models
from app.services import compute_learning as learning
from app.services import compute_models as models
from app.services import compute_owner
from app.services import compute_orders as orders
from app.services import compute_queue as queue
from app.services import compute_reassembly as reassembly
from app.services import compute_trials
from app.services.rate_limit import enforce_rate_limit, get_request_ip

router = APIRouter(prefix="/compute", tags=["Compute pilot"])


async def require_compute_node_auth(
    node_id: UUID,
    session: CommittedDbSession,
    x_node_token: str = Header(min_length=30, max_length=128),
):
    return await queue.authenticate(session, node_id, x_node_token)


@router.get("/node-consent", response_model=NodeConsentView)
async def read_node_consent(
    session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return compute_consent.view(await compute_consent.current(session, user))


@router.post("/node-consent", response_model=NodeConsentView)
async def accept_node_consent(
    body: NodeConsentAccept,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"node-consent:{user}", limit=10, window_seconds=60
    )
    return await compute_consent.accept(session, user, body)


@router.post("/node-consent/withdraw", response_model=NodeConsentView)
async def withdraw_node_consent(
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"node-consent-withdraw:{user}", limit=10, window_seconds=60
    )
    view = await compute_consent.withdraw(session, user)
    await reassembly.reassemble(session)
    return view


@router.post("/nodes", response_model=Registered, status_code=201)
async def register(
    body: Registration,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"node-registration:{user}", limit=10, window_seconds=60
    )
    return await queue.register(session, user, body.name)


@router.get("/nodes", response_model=list[NodeView])
async def mine(
    session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await queue.nodes(session, user)


@router.post("/nodes/{node_id}/models", response_model=ModelLoadView)
async def request_model(
    node_id: UUID,
    body: ModelLoad,
    session: CommittedDbSession,
    user: str = Depends(require_auth),
):
    node = await session.scalar(
        select(ComputeNode)
        .where(
            ComputeNode.id == str(node_id),
            ComputeNode.owner_id == str(user),
            ComputeNode.enabled,
        )
        .with_for_update()
    )
    if not node:
        raise HTTPException(404, "Node unavailable")
    await enforce_rate_limit(
        key=f"node-model:{user}", limit=10, window_seconds=60
    )
    return await internet_models.intake(session, user, node, body)


@router.get("/nodes/{node_id}/model-intake", response_model=ModelIntakeView)
async def read_model_intake(
    node_id: UUID,
    session: DbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    node = await session.scalar(
        select(ComputeNode).where(
            ComputeNode.id == str(node_id),
            ComputeNode.owner_id == str(user),
            ComputeNode.enabled,
        )
    )
    if not node:
        raise HTTPException(404, "Node unavailable")
    return await internet_models.list_pending(session, user, node)


@router.post(
    "/nodes/{node_id}/model-class-consent", response_model=ModelClassConsentView
)
async def decide_model_class(
    node_id: UUID,
    body: ModelClassConsent,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    node = await session.scalar(
        select(ComputeNode)
        .where(
            ComputeNode.id == str(node_id),
            ComputeNode.owner_id == str(user),
            ComputeNode.enabled,
        )
        .with_for_update()
    )
    if not node:
        raise HTTPException(404, "Node unavailable")
    await enforce_rate_limit(
        key=f"node-model-consent:{user}", limit=20, window_seconds=60
    )
    return await internet_models.decide(session, user, node, body)


@router.get("/learning", response_model=LearningView)
async def read_learning(
    session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await learning.current_view(session)


@router.post("/learning/candidates", response_model=LearningView)
async def propose_learning_candidate(
    body: LearningCandidate,
    session: CommittedDbSession,
    response: Response,
    operator: str = Depends(require_platform_admin),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await learning.propose(session, body.source, body.model)


@router.post("/learning/tick", response_model=LearningView)
async def run_learning_tick(
    session: CommittedDbSession,
    response: Response,
    operator: str = Depends(require_platform_admin),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await learning.tick(session)


@router.post("/nodes/{node_id}/controls", response_model=NodeView)
async def owner_controls(
    node_id: UUID,
    body: NodeOwnerControls,
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"node-controls:{user}", limit=20, window_seconds=60
    )
    await compute_owner.apply_controls(session, user, node_id, body)
    await reassembly.reassemble(session)
    rows = await queue.nodes(session, user)
    for row in rows:
        if str(row["id"]) == str(node_id):
            return row
    raise HTTPException(404, "Node not found")


@router.delete("/nodes/{node_id}", status_code=204)
async def revoke(
    node_id: UUID, session: CommittedDbSession, user: str = Depends(require_auth)
):
    await queue.revoke(session, user, node_id)


@router.post("/nodes/{node_id}/offer", status_code=204)
async def offer(
    node_id: UUID,
    body: Price,
    session: CommittedDbSession,
    user: str = Depends(require_auth),
):
    await orders.offer(
        session,
        user,
        node_id,
        body.price_eur,
        body.operation,
        body.allow_bundle,
        body.floor_eur,
        body.daily_limit,
        body.model,
    )


@router.get("/network/demand", response_model=DemandView)
async def network_demand(
    session: DbSession,
    response: Response,
    operator: str = Depends(require_platform_admin),
):
    from app.services.compute_network import demand

    response.headers["Cache-Control"] = "private, no-store"
    return await demand(session, None)


@router.get("/network-public", response_model=NetworkPublicView)
async def network_public(request: Request, session: DbSession, response: Response):
    from app.services.compute_network import public_snapshot

    response.headers["Cache-Control"] = "public, max-age=5"
    await enforce_rate_limit(
        key=f"compute-network-public:{get_request_ip(request)}",
        limit=60,
        window_seconds=60,
    )
    return await public_snapshot(session)


@router.get("/network", response_model=NetworkView)
async def network(
    session: CommittedDbSession, response: Response, user: str = Depends(require_auth)
):
    from app.services.compute_network import snapshot

    response.headers["Cache-Control"] = "private, no-store"
    return await snapshot(session, user)


@router.get("/reassembly", response_model=ReassemblyView)
async def reassembly_status(
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await reassembly.owner_view(session, user)


@router.get("/health-reserve", response_model=HealthReserveView)
async def health_reserve_status(
    session: CommittedDbSession,
    response: Response,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    return health_reserve.public_view(await health_reserve.refresh(session))


@router.get("/match", response_model=Match | None)
async def match(
    session: CommittedDbSession,
    response: Response,
    max_eur: Annotated[Decimal, Query(gt=0, le=10)],
    operation: Operation = "count",
    bundle: bool = False,
    min_threads: Annotated[int, Query(ge=1, le=65536)] = 1,
    min_ram_mb: Annotated[int, Query(ge=0, le=10**10)] = 0,
    gpu_only: bool = False,
    policy: Literal["price", "balanced", "reliability"] = "balanced",
    model: str | None = None,
    user: str = Depends(require_auth),
):
    response.headers["Cache-Control"] = "private, no-store"
    if not await reassembly.before_assign(session):
        return None
    return await orders.match(
        session,
        user,
        max_eur,
        operation,
        policy,
        bundle,
        min_threads,
        min_ram_mb,
        gpu_only,
        model,
    )


@router.post("/trials", response_model=TrialView, status_code=201)
async def trial(session: CommittedDbSession, user: str = Depends(require_auth)):
    await enforce_rate_limit(key=f"compute-trial:{user}", limit=2, window_seconds=60)
    if not await reassembly.before_assign(session):
        raise HTTPException(409, "Two opted-in workers with different owners required")
    return await compute_trials.start(session, user)


@router.get("/trials/{key}", response_model=TrialView)
async def trial_status(
    key: UUID, session: DbSession, user: str = Depends(require_auth)
):
    return await compute_trials.read(session, user, key)


@router.get("/orders", response_model=History)
async def history(
    session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await orders.history(session, user)


@router.post("/orders", response_model=OrderView)
async def purchase(
    body: Purchase, session: CommittedDbSession, user: str = Depends(require_auth)
):
    await enforce_rate_limit(key=f"compute-order:{user}", limit=10, window_seconds=60)
    return await orders.buy(session, user, body)


@router.post("/orders/{key}/accept", response_model=OrderView)
async def accept_inference(
    key: UUID, session: CommittedDbSession, user: str = Depends(require_auth)
):
    return await orders.accept(session, user, key)


@router.get("/orders/{key}", response_model=OrderView)
async def read_order(
    key: UUID, session: DbSession, response: Response, user: str = Depends(require_auth)
):
    response.headers["Cache-Control"] = "private, no-store"
    return await orders.read(session, user, key)


@router.post("/nodes/{node_id}/models/claim", response_model=ModelLoadView | None)
async def claim_model(
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    if not await compute_consent.model_download_allowed(session, str(node.owner_id)):
        return None
    load = models.claim_load(node)
    if load is None:
        return None
    return {**load, "model_download": True}


@router.post("/nodes/{node_id}/models/{load_id}", response_model=ModelLoadView)
async def finish_model(
    load_id: UUID,
    body: ModelLoadResult,
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    if body.status == "ready" and not await compute_consent.model_download_allowed(
        session, str(node.owner_id)
    ):
        raise HTTPException(403, "Recorded model download consent required")
    return models.finish_load(node, load_id, body.status, body.detail)


@router.post("/nodes/{node_id}/work", response_model=Work | None)
async def work(
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    live = await reassembly.before_assign(session)
    from app.services import compute_splice

    handled, assigned = await compute_splice.claim(session, node, live=live)
    if handled:
        return assigned
    return await orders.work(session, node, live=live)


@router.get("/nodes/{node_id}/work/{key}/splice-status")
async def splice_status(
    key: UUID,
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import compute_splice

    return await compute_splice.lease_status(session, node, key)


@router.post("/nodes/{node_id}/work/{key}")
async def prove(
    key: UUID,
    body: Proof | Inference,
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import compute_splice

    spliced = await compute_splice.submit(session, node, key, body)
    if spliced is not None:
        return spliced
    return await orders.prove(session, node, key, body)


@router.post("/nodes/{node_id}/heartbeat", status_code=204)
async def heartbeat(
    body: Metrics,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
    x_ancap_preemptible: Annotated[str | None, Header()] = None,
    x_ancap_background: Annotated[str | None, Header()] = None,
):
    baseline = (node.metrics or {}).get("background_baseline")
    node.seen_at = queue.now()
    node.metrics = body.model_dump()
    if x_ancap_preemptible == "1":
        node.metrics = {**node.metrics, "preemptible": True}
    if x_ancap_background == "1" and baseline:
        node.metrics = {**node.metrics, "background_baseline": baseline}


@router.post("/nodes/{node_id}/claim", response_model=Assignment | None)
async def claim(
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    return await queue.claim(session, node)


@router.post("/nodes/{node_id}/jobs/{job_id}", response_model=JobView)
async def result(
    job_id: UUID,
    body: Result,
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    return await queue.complete(session, node, job_id, body)


@router.post("/jobs", response_model=JobView)
async def enqueue(
    body: Enqueue, session: CommittedDbSession, user: str = Depends(require_auth)
):
    await enforce_rate_limit(key=f"compute-sample:{user}", limit=10, window_seconds=60)
    return await queue.enqueue(session, user, body.request_id)


@router.get("/jobs/{job_id}", response_model=JobView)
async def status(job_id: UUID, session: DbSession, user: str = Depends(require_auth)):
    return await queue.read(session, user, job_id)


@router.post("/nodes/{node_id}/provider/claim")
async def provider_claim(
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import pc_provider
    from app.services.compute_owner import accepts_new_jobs, consume_job_slot

    from app.services.compute_reassembly import before_assign

    if not await before_assign(session):
        return None
    if not accepts_new_jobs(node):
        return None
    if not await health_reserve.may_take_optional(session, node):
        return None
    if any((node.metrics or {}).get(k) for k in ("qwen", "qwen_cpu")):
        job = await pc_provider.take(node)
        if job:
            from app.services import compute_splice

            await compute_splice.yield_node(session, node.id)
        if job and job.get("kind") != "shard":
            consume_job_slot(node)
        return job
    return None


@router.post("/nodes/{node_id}/provider/{job_id}")
async def provider_reply(
    job_id: UUID,
    body: ProviderAnswer,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import pc_provider

    payload = body.text
    if (
        body.failed
        or body.activation is not None
        or body.token is not None
        or body.done is not None
    ):
        import json

        reply = {
            "text": body.text,
            "activation": body.activation,
            "token": body.token,
            "done": body.done,
            "failed": body.failed,
        }
        if body.terminal_text is not None:
            reply["terminal_text"] = body.terminal_text
        payload = json.dumps(reply, separators=(",", ":"))
    if not payload:
        payload = body.text or "shard"
    return {"accepted": bool(await pc_provider.reply(node, job_id, payload))}


@router.get("/network-public/report")
async def compute_report(request: Request, session: DbSession, response: Response):
    from app.services.compute_network import report

    await enforce_rate_limit(
        key=f"compute-report:{get_request_ip(request)}", limit=12, window_seconds=60,
    )
    response.headers["Cache-Control"] = "public, max-age=15"
    return await report(session)


@router.get("/network/reliability")
async def reliability(session: DbSession, response: Response, user: str = Depends(require_auth)):
    from app.services.compute_network import owner_reliability

    response.headers["Cache-Control"] = "private, no-store"
    return await owner_reliability(session, user)


@router.post("/nodes/{node_id}/ancap-chat/claim")
async def claim_ancap_chat(
    session: CommittedDbSession,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import home_chat_pc
    from app.services.compute_owner import accepts_new_jobs, consume_job_slot

    if str(node.id) != home_chat_pc.NODE:
        raise HTTPException(403, "Not the ANCAP chat host")
    await compute_consent.require_active(session, str(node.owner_id))
    if not accepts_new_jobs(node):
        return {"wait": "owner limits"}
    from app.services import compute_splice, compute_reassembly

    if not compute_reassembly.coordinator_available():
        return {"wait": "coordinator offline"}
    # This dedicated desktop may serve a visitor while the fleet is thin.
    # Require membership in the fresh, consented, idle and benchmarked set.
    state = await health_reserve.refresh(session)
    if home_chat_pc.NODE not in state["online_ids"]:
        return {"wait": "node offline"}
    if state["status"] == "thin":
        if home_chat_pc.NODE not in state["reserved_ids"]:
            return {"wait": "not ready"}
    elif state["status"] != "sufficient" or home_chat_pc.NODE not in state["remainder_ids"]:
        return {"wait": "capacity reserved"}
    if await home_chat_pc.system_work_waiting(session):
        return {"wait": "system work queued"}

    # A separate worker cannot preempt an in-flight local inference. Leave it
    # untouched and let the visitor use the fallback if this host stays busy.
    if await compute_splice._busy(session, node, claiming_chat=True):
        return {"wait": "node busy"}
    job = await home_chat_pc.claim()
    if job:
        consume_job_slot(node)
    return job


@router.post("/nodes/{node_id}/ancap-chat/{job_id}")
async def reply_ancap_chat(
    job_id: UUID,
    body: ProviderAnswer,
    node: Annotated[ComputeNode, Depends(require_compute_node_auth)],
):
    from app.services import home_chat_pc

    if str(node.id) != home_chat_pc.NODE:
        raise HTTPException(403, "Not the ANCAP chat host")
    return {"accepted": await home_chat_pc.reply(job_id, body.text)}
