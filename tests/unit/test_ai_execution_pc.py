"""Direct model invocation must not queue work for an unavailable owner node."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app.services import ai_execution, compute_model_pool as pool, pc_provider


def test_pc_invoke_does_not_publish_to_missing_direct_node():
    worker = pc_provider.Worker(uuid4(), uuid4(), pc_provider.MODEL)
    calls = []

    class Session:
        async def get(self, _model, key):
            assert key == str(worker.node)
            return None

    @asynccontextmanager
    async def begin():
        yield Session()

    async def generate(*_args):
        calls.append("direct")
        return "unexpected direct answer"

    async def run_prompt(_session, model, prompt, *, optional):
        assert (model, prompt, optional) == (worker.model, "example", True)
        calls.append("pool")
        return "pool answer"

    with (
        patch("app.db.session.SessionLocal", SimpleNamespace(begin=begin)),
        patch.object(pc_provider, "generate", generate),
        patch.object(pool, "run_prompt", run_prompt),
    ):
        result = asyncio.run(ai_execution.invoke(worker, worker.model, "example", kind="pc_qwen"))
    assert result == "pool answer"
    assert calls == ["pool"]


def test_direct_host_preflight_checks_owner_freshness_limits_consent_and_reserve():
    from datetime import timedelta

    worker = pc_provider.Worker(uuid4(), uuid4(), pc_provider.MODEL)
    node = SimpleNamespace(
        id=worker.node, owner_id=worker.owner,
        seen_at=pool.now(), enabled=True, paused=False,
        ceiling_cpu_percent=90, ceiling_ram_spare_mb=128,
        metrics={
            "qwen": True, "cpu_percent": 10, "ram_total_mb": 8192,
            "ram_used_mb": 512,
        },
    )
    owners = {str(worker.owner)}
    reserve = {"allowed": True, "held": False}

    class Session:
        async def get(self, _model, key):
            assert key == str(worker.node)
            return node

    async def accepted(_session):
        return owners

    async def allowed(_session):
        return reserve["allowed"]

    def ready():
        return asyncio.run(pool.direct_host_available(Session(), worker, worker.model))

    with (
        patch.object(pool, "accepted_owner_ids", accepted),
        patch.object(pool, "optional_allowed", allowed),
        patch.object(pool, "is_reserved", lambda _node: reserve["held"]),
    ):
        assert ready()
        node.owner_id = uuid4()
        assert not ready()
        node.owner_id = worker.owner
        node.seen_at -= timedelta(seconds=91)
        assert not ready()
        node.seen_at = pool.now()
        node.paused = True
        assert not ready()
        node.paused = False
        node.enabled = False
        assert not ready()
        node.enabled = True
        node.ceiling_jobs_per_day = 1
        node.ceiling_jobs_day = pool.now().date().isoformat()
        node.ceiling_jobs_used = 1
        assert not ready()
        node.ceiling_jobs_per_day = None
        node.metrics["ram_used_mb"] = 7000
        assert not ready()
        node.metrics["ram_used_mb"] = 512
        node.metrics["qwen"] = False
        assert not ready()
        node.metrics["qwen"] = True
        owners.clear()
        assert not ready()
        owners.add(str(worker.owner))
        reserve["allowed"] = False
        assert not ready()
        reserve["allowed"] = True
        reserve["held"] = True
        assert not ready()
        reserve["held"] = False
        assert ready()


def test_pc_invoke_keeps_valid_direct_answer_and_existing_failure_fallback():
    worker = pc_provider.Worker(uuid4(), uuid4(), pc_provider.MODEL)
    calls = []
    response = {"text": "direct answer"}

    @asynccontextmanager
    async def begin():
        yield object()

    async def available(_session, candidate, model):
        assert candidate == worker and model == worker.model
        return True

    async def generate(candidate, model, prompt):
        assert (candidate, model, prompt) == (worker, worker.model, "example")
        calls.append("direct")
        return response["text"]

    async def run_prompt(_session, model, prompt, *, optional):
        assert (model, prompt, optional) == (worker.model, "example", True)
        calls.append("pool")
        return "pool answer"

    with (
        patch("app.db.session.SessionLocal", SimpleNamespace(begin=begin)),
        patch.object(pool, "direct_host_available", available),
        patch.object(pc_provider, "generate", generate),
        patch.object(pool, "run_prompt", run_prompt),
    ):
        assert asyncio.run(ai_execution.invoke(worker, worker.model, "example")) == "direct answer"
        assert calls == ["direct"]
        calls.clear()
        response["text"] = None
        assert asyncio.run(ai_execution.invoke(worker, worker.model, "example")) == "pool answer"
        assert calls == ["direct", "pool"]
