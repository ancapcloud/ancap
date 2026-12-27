from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.services import pc_provider as pc


@pytest.mark.asyncio
async def test_bound_and_once(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    worker = pc.Worker(node.id, node.owner_id)
    other = SimpleNamespace(id=uuid4(), owner_id=node.owner_id)
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)
    job = uuid4()
    context = f"{worker.key}:{job}"
    values = {worker.key: str(job), context: pc.seal("hello", context)}
    redis.get.side_effect = values.get
    redis.getdel.side_effect = lambda k: values.pop(k, None)
    assert await pc.take(other) is None
    assert await pc.take(node) == {"id": str(job), "prompt": "hello"}


@pytest.mark.asyncio
async def test_take_returns_shard_job(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4(), metrics={"qwen": True})
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)
    job = uuid4()
    key = pc.agent_key(node)
    context = f"{key}:{job}"
    payload = '{"ancap":"shard","run":"r1","model":"qwen2.5:3b","layer_start":0,"layer_end":2,"phase":"prefill"}'
    values = {key: str(job), context: pc.seal(payload, context)}
    redis.get.side_effect = values.get
    redis.getdel.side_effect = lambda k: values.pop(k, None)
    taken = await pc.take(node)
    assert taken["kind"] == "shard"
    assert taken["job"]["layer_end"] == 2
    assert taken["id"] == str(job)


@pytest.mark.asyncio
async def test_invalid_requests_never_sent():
    worker = pc.Worker(uuid4(), uuid4())
    assert await pc.generate(worker, "other", "test") is None
    assert await pc.generate(worker, pc.MODEL, "a" * 2001) is None


@pytest.mark.asyncio
async def test_generate_cleanup_logs_redis_failure_and_keeps_cancel(monkeypatch, caplog):
    import asyncio

    worker = pc.Worker(uuid4(), uuid4())
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.set.return_value = True
    redis.getdel.return_value = None
    redis.delete.side_effect = pc.RedisError("cleanup failed")
    monkeypatch.setattr(pc, "broker", lambda: redis)
    original_sleep = asyncio.sleep

    async def slow_sleep(_seconds):
        await original_sleep(0.2)

    monkeypatch.setattr(pc.asyncio, "sleep", slow_sleep)
    with caplog.at_level("WARNING"):
        task = asyncio.create_task(pc.generate(worker, pc.MODEL, "hello"))
        await original_sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    redis.delete.assert_awaited()
    redis.eval.assert_awaited()
    assert "pc_provider cleanup failed" in caplog.text


@pytest.mark.asyncio
async def test_shard_finish_uses_a_short_provider_slot_window(monkeypatch):
    from app.services.compute_model_pool import _exchange_shard

    exchange = AsyncMock(return_value={"text": "done"})
    monkeypatch.setattr(pc, "exchange", exchange)
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    for phase in ("prefill", "decode", "finish"):
        job = {"ancap": "shard", "phase": phase}
        assert await _exchange_shard(node, job) == {"text": "done"}
        if phase == "finish":
            exchange.assert_awaited_with(node, job, timeout=5)
        else:
            exchange.assert_awaited_with(node, job)
