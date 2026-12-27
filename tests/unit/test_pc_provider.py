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
    redis.eval.side_effect = lambda _script, _count, slot, payload, expected: (
        values.pop(payload, None) if values.get(slot) == expected else None
    )
    assert await pc.take(other) is None
    assert await pc.take(node) == {"id": str(job), "prompt": "hello"}
    assert await pc.take(node) is None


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
    redis.eval.side_effect = lambda _script, _count, slot, payload, expected: (
        values.pop(payload, None) if values.get(slot) == expected else None
    )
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
    redis.eval.side_effect = pc.RedisError("cleanup failed")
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
    redis.delete.assert_not_awaited()
    redis.eval.assert_awaited_once()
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


@pytest.mark.asyncio
async def test_take_does_not_claim_after_provider_slot_reassigned(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    key, old, new = pc.agent_key(node), str(uuid4()), str(uuid4())
    context = f"{key}:{old}"
    values = {key: old, context: pc.seal("stale prompt", context)}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)

    def get_then_reassign(k):
        value = values.get(k)
        values[key] = new
        return value

    def guarded_claim(script, count, slot, payload, expected):
        assert (count, slot, payload, expected) == (2, key, context, old)
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('getdel',KEYS[2])" in script
        return values.pop(payload, None) if values.get(slot) == expected else None

    redis.get.side_effect = get_then_reassign
    redis.getdel.side_effect = lambda k: values.pop(k, None)
    redis.eval.side_effect = guarded_claim
    assert await pc.take(node) is None
    assert values[key] == new
    assert context in values
    redis.getdel.assert_not_awaited()


@pytest.mark.asyncio
async def test_reply_does_not_create_answer_after_provider_slot_reassigned(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    key, old, new = pc.agent_key(node), str(uuid4()), str(uuid4())
    context = f"{key}:{old}:answer"
    values = {key: old}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)

    def get_then_reassign(k):
        value = values.get(k)
        values[key] = new
        return value

    def set_answer(k, value, *, nx, ex):
        assert nx and ex == 60
        if k in values:
            return None
        values[k] = value
        return True

    def guarded_reply(script, count, slot, answer, expected, box):
        values[key] = new  # slot changed before the atomic operation
        assert (count, slot, answer, expected) == (2, key, context, old)
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
        assert pc.unseal(box, answer) == "late answer"
        return set_answer(answer, box, nx=True, ex=60) if values.get(slot) == expected else None

    redis.get.side_effect = get_then_reassign
    redis.set.side_effect = set_answer
    redis.eval.side_effect = guarded_reply
    assert not await pc.reply(node, old, "late answer")
    assert values == {key: new}
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
async def test_reply_accepts_only_first_answer_for_current_provider_slot(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    key, job = pc.agent_key(node), str(uuid4())
    context = f"{key}:{job}:answer"
    values = {key: job}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)

    def guarded_reply(script, count, slot, answer, expected, box):
        assert (count, slot, answer, expected) == (2, key, context, job)
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
        if values.get(slot) != expected or answer in values:
            return None
        values[answer] = box
        return "OK"

    redis.eval.side_effect = guarded_reply
    assert await pc.reply(node, job, "first answer")
    assert not await pc.reply(node, job, "second answer")
    assert pc.unseal(values[context], context) == "first answer"
    values.pop(key)
    values.pop(context)
    assert not await pc.reply(node, job, "expired answer")
    assert values == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("shard", [False, True])
async def test_consumed_answer_cannot_be_replaced_during_cleanup(monkeypatch, shard):
    import json

    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    worker = pc.Worker(node.id, node.owner_id)
    key = worker.key
    values = {}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)
    accepted = []
    first = json.dumps({"text": "first"}) if shard else "first"

    async def set_value(k, value, *, ex, nx=False):
        if nx and k in values:
            return None
        values[k] = value
        return True

    async def poll(k, *, remove=False):
        value = values.pop(k, None) if remove else values.get(k)
        if k.endswith(":answer") and value:
            # Race: the reader observed the first answer, but cleanup has
            # not run yet. The same node retries the reply.
            accepted.append(await pc.reply(node, values[key], "duplicate"))
        return value

    async def delete(*keys):
        for k in keys:
            values.pop(k, None)
        if key in values:
            # Race between payload/answer deletion and slot release.
            accepted.append(await pc.reply(node, values[key], "late"))
        return 1

    async def eval_script(script, count, *args):
        if "'getdel'" in script:
            slot, payload, expected = args
            return values.pop(payload, None) if values.get(slot) == expected else None
        if "'set'" in script:
            slot, answer, expected, box = args
            if values.get(slot) == expected:
                return await set_value(answer, box, nx=True, ex=60)
            return None
        if count == 1:  # Previous implementation's separate slot release.
            slot, expected = args
            if values.get(slot) == expected:
                values.pop(slot)
            return 1
        assert count == 3
        slot, payload, answer, expected = args
        assert "redis.call('del',KEYS[2],KEYS[3])" in script
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        if values.get(slot) == expected:
            values.pop(slot)
        values.pop(payload, None)
        values.pop(answer, None)
        accepted.append(await pc.reply(node, expected, "late"))
        return 1

    async def worker_poll(_seconds):
        request = await pc.take(node)
        assert request is not None
        assert await pc.reply(node, request["id"], first)

    redis.set.side_effect = set_value
    redis.get.side_effect = poll

    async def getdel(k):
        return await poll(k, remove=True)

    redis.getdel.side_effect = getdel
    redis.delete.side_effect = delete
    redis.eval.side_effect = eval_script
    monkeypatch.setattr(pc.asyncio, "sleep", worker_poll)
    if shard:
        assert await pc.exchange(node, {"ancap": "shard", "phase": "decode"}) == {"text": "first"}
    else:
        assert await pc.generate(worker, pc.MODEL, "prompt") == "first"
    assert accepted == [False, False]
    assert values == {}


@pytest.mark.asyncio
async def test_release_preserves_successor_and_clears_only_old_job():
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4())
    key, old, new = pc.agent_key(node), str(uuid4()), str(uuid4())
    old_context, new_context = f"{key}:{old}", f"{key}:{new}"
    values = {
        key: new, old_context: "old prompt", old_context + ":answer": "old answer",
        new_context: "new prompt", new_context + ":answer": "new answer",
    }
    redis = AsyncMock()

    def release(script, count, slot, payload, answer, expected):
        assert (count, slot, payload, answer, expected) == (
            3, key, old_context, old_context + ":answer", old,
        )
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('del',KEYS[2],KEYS[3])" in script
        if values.get(slot) == expected:
            values.pop(slot)
        values.pop(payload, None)
        values.pop(answer, None)
        return 2

    redis.eval.side_effect = release
    await pc._release(redis, key, old, old_context)
    assert values == {
        key: new, new_context: "new prompt", new_context + ":answer": "new answer",
    }
