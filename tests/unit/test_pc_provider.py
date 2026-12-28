from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.services import pc_provider as pc


DIGEST = "sha256:" + "a" * 64


def shard_node(model=pc.MODEL):
    return SimpleNamespace(
        id=uuid4(), owner_id=uuid4(),
        metrics={pc.MODELS[model]: True, "shard": True, "shard_digests": {model: DIGEST}},
    )


def shard_payload(model=pc.MODEL, phase="decode", **extra):
    return {
        "ancap": "shard", "model": model, "model_digest": DIGEST,
        "phase": phase, **extra,
    }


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
    import json

    node = shard_node()
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)
    job = uuid4()
    key = pc.agent_key(node)
    context = f"{key}:{job}"
    payload = json.dumps(shard_payload(phase="prefill", run="r1", layer_start=0, layer_end=2))
    values = {key: str(job), context: pc._encode_job(payload, context, "shard")}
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
    redis.eval.side_effect = [1, pc.RedisError("cleanup failed")]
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
    assert redis.eval.await_count == 2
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
        assert count == 2 and expected == old
        assert answer == f"{slot}:{old}:answer"
        assert slot in {key, pc.Worker(node.id, node.owner_id, pc.CPU_MODEL).key}
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
        assert pc.unseal(box, answer) == "late answer"
        return set_answer(answer, box, nx=True, ex=60) if values.get(slot) == expected else -1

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
        assert count == 2 and expected == job
        assert answer == f"{slot}:{job}:answer"
        assert slot in {key, pc.Worker(node.id, node.owner_id, pc.CPU_MODEL).key}
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
        if values.get(slot) != expected:
            return -1
        if answer in values:
            return None
        values[answer] = box
        return "OK"

    redis.eval.side_effect = guarded_reply
    assert await pc.reply(node, job, "first answer")
    redis.eval.assert_awaited_once()
    assert not await pc.reply(node, job, "second answer")
    assert redis.eval.await_count == 2  # A duplicate never probes another slot.
    assert pc.unseal(values[context], context) == "first answer"
    values.pop(key)
    values.pop(context)
    assert not await pc.reply(node, job, "expired answer")
    assert values == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("shard", [False, True])
async def test_consumed_answer_cannot_be_replaced_during_cleanup(monkeypatch, shard):
    import json

    node = shard_node()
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
        if count == 2 and len(args) == 6:
            slot, payload, job, box, lease_ttl, payload_ttl = args
            if await set_value(slot, job, nx=True, ex=lease_ttl):
                await set_value(payload, box, ex=payload_ttl)
                return 1
            return 0
        if "'getdel'" in script:
            slot, payload, expected = args
            return values.pop(payload, None) if values.get(slot) == expected else None
        if "'set'" in script:
            slot, answer, expected, box = args
            if values.get(slot) == expected:
                return await set_value(answer, box, nx=True, ex=60)
            return -1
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
        if shard:
            assert request["kind"] == "shard" and request["job"]["phase"] == "decode"
        else:
            assert request == {"id": values[key], "prompt": "prompt"}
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
        assert await pc.exchange(node, shard_payload()) == {"text": "first"}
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


@pytest.mark.asyncio
@pytest.mark.parametrize("shard", [False, True])
@pytest.mark.parametrize("failure", ["cancel", "timeout", "redis"])
async def test_acquisition_response_loss_releases_matching_slot(monkeypatch, shard, failure):
    import asyncio

    node = shard_node()
    worker = pc.Worker(node.id, node.owner_id)
    key = worker.key
    values = {}
    failure_type = {"cancel": asyncio.CancelledError, "timeout": TimeoutError, "redis": pc.RedisError}[failure]
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)

    async def lost_set(slot, job, *, nx, ex):
        # Redis applied SET but the client was cancelled before receiving it.
        assert slot == key and nx
        values[slot] = job
        raise failure_type

    async def eval_script(script, count, *args):
        if count == 2:
            slot, context, job, box, lease_ttl, payload_ttl = args
            assert slot == key and context == f"{key}:{job}"
            assert (lease_ttl, payload_ttl) == ((55, 50) if shard else (60, 45))
            assert "redis.call('set',KEYS[1],ARGV[1],'NX','EX',ARGV[3])" in script
            assert "redis.call('set',KEYS[2],ARGV[2],'EX',ARGV[4])" in script
            values[slot] = job
            values[context] = box
            raise failure_type
        slot, context, answer, job = args
        assert count == 3 and slot == key
        if values.get(slot) == job:
            values.pop(slot)
        values.pop(context, None)
        values.pop(answer, None)
        return 2

    redis.set.side_effect = lost_set
    redis.eval.side_effect = eval_script
    async def request():
        if shard:
            return await pc.exchange(node, shard_payload())
        return await pc.generate(worker, pc.MODEL, "prompt")

    if failure == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await request()
    else:
        assert await request() is None
    assert values == {}
    redis.get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("shard", [False, True])
async def test_busy_slot_does_not_publish_or_release_another_job(monkeypatch, shard):
    node = shard_node()
    worker = pc.Worker(node.id, node.owner_id)
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.eval.return_value = 0
    monkeypatch.setattr(pc, "broker", lambda: redis)
    if shard:
        assert await pc.exchange(node, shard_payload()) is None
    else:
        assert await pc.generate(worker, pc.MODEL, "prompt") is None
    redis.eval.assert_awaited_once()
    script, count, slot, context, job, box, lease_ttl, payload_ttl = redis.eval.await_args.args
    assert (count, slot, context) == (2, worker.key, f"{worker.key}:{job}")
    assert (lease_ttl, payload_ttl) == ((55, 50) if shard else (60, 45))
    assert "redis.call('set',KEYS[1],ARGV[1],'NX','EX',ARGV[3])" in script
    assert "redis.call('set',KEYS[2],ARGV[2],'EX',ARGV[4])" in script
    redis.get.assert_not_awaited()
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("original_model", [pc.CPU_MODEL, pc.MODEL])
async def test_reply_uses_claimed_jobs_slot_after_heartbeat_changes(monkeypatch, original_model):
    node = SimpleNamespace(
        id=uuid4(), owner_id=uuid4(),
        metrics={pc.MODELS[original_model]: True},
    )
    other_model = pc.MODEL if original_model == pc.CPU_MODEL else pc.CPU_MODEL
    key = pc.Worker(node.id, node.owner_id, original_model).key
    other_key = pc.Worker(node.id, node.owner_id, other_model).key
    job, other_job = str(uuid4()), str(uuid4())
    context = f"{key}:{job}"
    other_context = f"{other_key}:{other_job}"
    other_answer = pc.seal("unrelated", other_context + ":answer")
    values = {
        key: job, context: pc.seal("first prompt", context),
        other_key: other_job, other_context + ":answer": other_answer,
    }
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    monkeypatch.setattr(pc, "broker", lambda: redis)

    def evaluate(script, count, *args):
        assert count == 2
        if "'getdel'" in script:
            slot, pending, expected = args
            return values.pop(pending, None) if values.get(slot) == expected else None
        slot, answer, expected, box = args
        assert "redis.call('get',KEYS[1])==ARGV[1]" in script
        assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
        if values.get(slot) != expected:
            # Distinguish stale/wrong slot from an occupied answer only when
            # the script uses an explicit mismatch result.
            return -1 if "return -1" in script else None
        if answer in values:
            return None
        values[answer] = box
        return "OK"

    redis.get.side_effect = values.get
    redis.eval.side_effect = evaluate
    assert await pc.take(node) == {"id": job, "prompt": "first prompt"}
    # CPU-only workers report qwen_cpu=False if their health poll times out
    # during inference. The current agent_key then points to a different
    # model slot than the request that was already claimed.
    node.metrics = {} if original_model == pc.CPU_MODEL else {"qwen_cpu": True}
    assert pc.agent_key(node) == other_key
    assert not await pc.reply(SimpleNamespace(id=uuid4(), owner_id=node.owner_id), job, "wrong node")
    assert not await pc.reply(SimpleNamespace(id=node.id, owner_id=uuid4()), job, "wrong owner")
    assert await pc.reply(node, job, "first answer")
    assert pc.unseal(values[context + ":answer"], context + ":answer") == "first answer"
    assert not await pc.reply(node, job, "duplicate")
    assert values[other_key] == other_job
    assert values[other_context + ":answer"] == other_answer
    assert f"{other_key}:{job}:answer" not in values
    values.pop(key)
    values.pop(context + ":answer")
    assert not await pc.reply(node, job, "expired")
    assert values == {other_key: other_job, other_context + ":answer": other_answer}


@pytest.mark.asyncio
async def test_shard_looking_customer_prompt_is_not_a_control_job(monkeypatch):
    node = SimpleNamespace(id=uuid4(), owner_id=uuid4(), metrics={"qwen": True})
    worker = pc.Worker(node.id, node.owner_id)
    values = {}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.get.side_effect = values.get
    monkeypatch.setattr(pc, "broker", lambda: redis)

    async def evaluate(script, count, *args):
        if count == 2 and len(args) == 6:
            slot, context, job, box, _, _ = args
            values[slot], values[context] = job, box
            return 1
        if "'getdel'" in script:
            slot, context, job = args
            return values.pop(context, None) if values.get(slot) == job else None
        if count == 2:
            slot, answer, job, box = args
            if values.get(slot) != job:
                return -1
            if answer in values:
                return None
            values[answer] = box
            return "OK"
        slot, context, answer, job = args
        if values.get(slot) == job:
            values.pop(slot)
        values.pop(context, None)
        values.pop(answer, None)
        return 2

    redis.eval.side_effect = evaluate
    prompt = '{"ancap":"shard","phase":"finish","run":"example"}'

    async def poll(_seconds):
        request = await pc.take(node)
        assert request == {"id": values[worker.key], "prompt": prompt}
        assert await pc.reply(node, request["id"], "ordinary answer")

    monkeypatch.setattr(pc.asyncio, "sleep", poll)
    assert await pc.generate(worker, pc.MODEL, prompt) == "ordinary answer"
    assert values == {}


@pytest.mark.asyncio
async def test_claim_rejects_relabelled_and_ambiguous_jobs(monkeypatch):
    import json

    node = shard_node()
    key = pc.agent_key(node)
    job = str(uuid4())
    context = f"{key}:{job}"
    prompt = json.dumps(shard_payload(phase="finish", run="example"), separators=(",", ":"))
    values = {key: job}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.get.side_effect = values.get
    redis.eval.side_effect = lambda _script, _count, slot, payload, expected: (
        values.pop(payload, None) if values.get(slot) == expected else None
    )
    monkeypatch.setattr(pc, "broker", lambda: redis)

    ordinary = pc._encode_job(prompt, context, "prompt")
    shard = pc._encode_job(prompt, context, "shard")
    for box in (
        ordinary.replace("prompt:", "shard:", 1),
        shard.replace("shard:", "prompt:", 1),
        pc.seal(prompt, context),  # Old ciphertext cannot prove it was a shard.
        pc._encode_job(prompt, context + ":other", "shard"),
        pc._encode_job("not JSON", context, "shard"),
        pc._encode_job("[]", context, "shard"),
        pc._encode_job("{}", context, "shard"),
        "unknown:" + ordinary.split(":", 1)[1],
    ):
        values[context] = box
        assert await pc.take(node) is None
        assert context not in values
        assert values[key] == job

    # Legacy ordinary input is still readable during deployment.
    values[context] = pc.seal("hello", context)
    assert await pc.take(node) == {"id": job, "prompt": "hello"}
    # A new typed ordinary input is never parsed, even if it is invalid JSON.
    malformed = '{"ancap":"shard"'
    values[context] = pc._encode_job(malformed, context, "prompt")
    assert await pc.take(node) == {"id": job, "prompt": malformed}
    values[context] = shard
    result = await pc.take(node)
    assert result["kind"] == "shard" and result["job"]["phase"] == "finish"


@pytest.mark.asyncio
async def test_shard_claim_rechecks_current_model_and_digest(monkeypatch):
    import json

    digest = "sha256:" + "a" * 64
    node = SimpleNamespace(
        id=uuid4(), owner_id=uuid4(),
        metrics={"qwen": True, "shard": True, "shard_digests": {pc.MODEL: digest}},
    )
    key, job = pc.agent_key(node), str(uuid4())
    context = f"{key}:{job}"
    payload = {
        "ancap": "shard", "run": "example", "model": pc.MODEL,
        "phase": "prefill", "model_digest": digest, "prompt": "work",
    }
    values = {key: job}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.get.side_effect = values.get
    def evaluate(script, count, slot, target, expected, *args):
        assert count == 2 and slot == key
        if values.get(slot) != expected:
            return -1
        if "'getdel'" in script:
            return values.pop(target, None)
        assert target == context + ":answer"
        if target in values:
            return None
        values[target] = args[0]
        return "OK"

    redis.eval.side_effect = evaluate
    monkeypatch.setattr(pc, "broker", lambda: redis)

    # A worker may replace its model file after the scheduler selected it.
    node.metrics["shard_digests"][pc.MODEL] = "sha256:" + "b" * 64
    values[context] = pc._encode_job(json.dumps(payload), context, "shard")
    assert await pc.take(node) is None
    assert pc.unseal(values[context + ":answer"], context + ":answer") == '{"failed":true}'


@pytest.mark.asyncio
async def test_shard_publication_rejects_incompatible_slots_before_broker(monkeypatch):
    node = shard_node()
    broker = AsyncMock()
    monkeypatch.setattr(pc, "broker", broker)
    for payload in (
        shard_payload(model=pc.CPU_MODEL),
        shard_payload(model="unknown"),
        shard_payload(model=[]),
        shard_payload(model_digest="invalid"),
        shard_payload(model_digest="sha256:" + "b" * 64),
        shard_payload(phase="unknown"),
        shard_payload(phase="finish", prompt="not cleanup"),
    ):
        assert await pc.exchange(node, payload) is None
    node.metrics["shard"] = False
    assert await pc.exchange(node, shard_payload()) is None
    node.metrics["shard"] = True
    node.metrics["qwen_cpu"] = True
    # The preferred slot is CPU. A 3B shard cannot be routed there.
    assert await pc.exchange(node, shard_payload()) is None
    broker.assert_not_called()


@pytest.mark.asyncio
async def test_shard_claim_allows_matching_model_and_cleanup_only(monkeypatch):
    import json

    for model in (pc.MODEL, pc.CPU_MODEL):
        node = shard_node(model)
        key, job = pc.agent_key(node), str(uuid4())
        context = f"{key}:{job}"
        values = {key: job}
        redis = AsyncMock()
        redis.__aenter__.return_value = redis
        redis.get.side_effect = values.get
        def evaluate(script, count, slot, target, expected, *args):
            assert count == 2 and slot == key
            if values.get(slot) != expected:
                return -1
            if "'getdel'" in script:
                return values.pop(target, None)
            assert target == context + ":answer"
            if target in values:
                return None
            values[target] = args[0]
            return "OK"

        redis.eval.side_effect = evaluate
        monkeypatch.setattr(pc, "broker", lambda: redis)
        payload = shard_payload(model=model, phase="prefill", prompt="work")

        async def claim(body):
            values.pop(context + ":answer", None)
            values[context] = pc._encode_job(json.dumps(body), context, "shard")
            return await pc.take(node)

        assert (await claim(payload))["job"] == payload
        node.metrics["shard"] = False
        assert await claim(payload) is None
        node.metrics["shard"] = True
        node.metrics["shard_digests"] = {}
        assert await claim(payload) is None
        # Changing the model's reported digest cannot pass input, but may
        # still permit a data-free finish for the worker's old run binding.
        finish = shard_payload(model=model, phase="finish")
        assert (await claim(finish))["job"] == finish
        assert await claim({**finish, "activation": "not cleanup"}) is None
        other = pc.CPU_MODEL if model == pc.MODEL else pc.MODEL
        assert await claim({**finish, "model": other}) is None


@pytest.mark.asyncio
async def test_shard_publication_uses_exact_model_slot(monkeypatch):
    for model in (pc.MODEL, pc.CPU_MODEL):
        node = shard_node(model)
        redis = AsyncMock()
        redis.__aenter__.return_value = redis
        redis.eval.return_value = 0  # Occupied; no new work is sent.
        monkeypatch.setattr(pc, "broker", lambda: redis)
        assert await pc.exchange(node, shard_payload(model=model)) is None
        redis.eval.assert_awaited_once()
        _, _, key, context, job, _, _, _ = redis.eval.await_args.args
        assert key == pc.Worker(node.id, node.owner_id, model).key
        assert context == f"{key}:{job}"


@pytest.mark.asyncio
async def test_rejected_shard_claim_notifies_waiting_exchange(monkeypatch):
    node = shard_node()
    key = pc.agent_key(node)
    values = {}
    redis = AsyncMock()
    redis.__aenter__.return_value = redis
    redis.get.side_effect = values.get
    monkeypatch.setattr(pc, "broker", lambda: redis)
    polls = 0

    async def evaluate(script, count, *args):
        if count == 2 and len(args) == 6:
            slot, context, job, box, _, _ = args
            values[slot], values[context] = job, box
            return 1
        if "'getdel'" in script:
            slot, context, job = args
            return values.pop(context, None) if values.get(slot) == job else None
        if count == 2:
            slot, answer, job, box = args
            assert slot == key and answer == f"{key}:{job}:answer"
            assert pc.unseal(box, answer) == '{"failed":true}'
            assert "redis.call('get',KEYS[1])==ARGV[1]" in script
            assert "redis.call('set',KEYS[2],ARGV[2],'NX','EX',60)" in script
            if values.get(slot) != job:
                return -1
            if answer in values:
                return None
            values[answer] = box
            return "OK"
        slot, context, answer, job = args
        assert count == 3
        if values.get(slot) == job:
            values.pop(slot)
        values.pop(context, None)
        values.pop(answer, None)
        return 2

    async def poll(_seconds):
        nonlocal polls
        polls += 1
        assert polls == 1, "known claim rejection left the exchange waiting"
        node.metrics["shard_digests"][pc.MODEL] = "sha256:" + "b" * 64
        assert await pc.take(node) is None

    redis.eval.side_effect = evaluate
    monkeypatch.setattr(pc.asyncio, "sleep", poll)
    assert await pc.exchange(node, shard_payload(phase="prefill", prompt="work")) is None
    assert polls == 1
    assert not values


@pytest.mark.asyncio
async def test_rejected_claim_never_overwrites_or_crosses_lease(monkeypatch):
    import json

    for scenario in ("successor", "existing_answer", "expired", "redis_error"):
        node = shard_node()
        key, job, successor = pc.agent_key(node), str(uuid4()), str(uuid4())
        context = f"{key}:{job}"
        answer = context + ":answer"
        other = pc.Worker(node.id, node.owner_id, pc.CPU_MODEL).key
        first = pc.seal('{"text":"first"}', answer)
        values = {
            key: job, other: job,
            context: pc._encode_job(json.dumps(shard_payload()), context, "shard"),
        }
        redis = AsyncMock()
        redis.__aenter__.return_value = redis
        redis.get.side_effect = values.get
        monkeypatch.setattr(pc, "broker", lambda: redis)
        node.metrics["shard"] = False

        def evaluate(script, count, *args):
            assert count == 2
            if "'getdel'" in script:
                slot, pending, expected = args
                assert (slot, pending, expected) == (key, context, job)
                return values.pop(pending)
            slot, target, expected, box = args
            assert (slot, target, expected) == (key, answer, job)
            assert pc.unseal(box, target) == '{"failed":true}'
            if scenario == "successor":
                values[key] = successor
            elif scenario == "expired":
                values.pop(key)
            elif scenario == "existing_answer":
                values[answer] = first
            else:
                raise pc.RedisError("lost rejection response")
            if values.get(slot) != expected:
                return -1
            if target in values:
                return None
            values[target] = box
            return "OK"

        redis.eval.side_effect = evaluate
        assert await pc.take(node) is None
        assert redis.eval.await_count == 2
        assert context not in values
        assert values[other] == job
        assert f"{other}:{job}:answer" not in values
        if scenario == "existing_answer":
            assert values[answer] == first
        else:
            assert answer not in values
        if scenario == "successor":
            assert values[key] == successor
        elif scenario == "expired":
            assert key not in values
