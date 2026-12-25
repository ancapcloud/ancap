"""One model split across layer shards matches a single-host run."""

import asyncio

from app.services.compute_model_pool import run_sharded
from app.services.compute_model_shard import decode_activation, encode_activation
from scripts.compute_shard import TINY_LAYERS, run_job, run_tiny_full


def test_activation_round_trip_keeps_values():
    rows = [[0.25, -1.5, 3.0], [4.0, 5.5, 6.25]]
    restored = decode_activation(encode_activation(rows))
    assert restored == rows


def test_split_tiny_model_matches_full_run():
    prompt = "shard-check"
    expected = run_tiny_full(prompt, steps=4)

    async def exchange(_node, job):
        return run_job(job)

    planned = {
        "mode": "sharded",
        "model": "ancap-tiny",
        "max_tokens": 4,
        "shards": [
            {"node": "a", "layer_start": 0, "layer_end": 2},
            {"node": "b", "layer_start": 2, "layer_end": TINY_LAYERS},
        ],
    }
    text = asyncio.run(run_sharded(planned, prompt, exchange=exchange))
    assert text
    assert text == expected


def test_dropped_shard_does_not_invent_an_answer():
    async def exchange(node, job):
        if job["phase"] == "finish":
            return {"text": "done"}
        if node == "b":
            return None
        return run_job(job)

    planned = {
        "mode": "sharded",
        "model": "ancap-tiny",
        "max_tokens": 4,
        "shards": [
            {"node": "a", "layer_start": 0, "layer_end": 2},
            {"node": "b", "layer_start": 2, "layer_end": 4},
        ],
    }
    assert asyncio.run(run_sharded(planned, "hello", exchange=exchange)) is None


def test_missing_activation_fails_closed():
    async def exchange(_node, job):
        if job["phase"] == "finish":
            return {"text": "done"}
        return {"text": "shard"}

    planned = {
        "mode": "sharded",
        "model": "ancap-tiny",
        "shards": [
            {"node": "a", "layer_start": 0, "layer_end": 2},
            {"node": "b", "layer_start": 2, "layer_end": 4},
        ],
    }
    assert asyncio.run(run_sharded(planned, "hello", exchange=exchange)) is None


def _planned_three_shards():
    return {
        "mode": "sharded",
        "model": "ancap-tiny",
        "max_tokens": 3,
        "shards": [
            {"node": "a", "layer_start": 0, "layer_end": 1},
            {"node": "b", "layer_start": 1, "layer_end": 2},
            {"node": "c", "layer_start": 2, "layer_end": 4},
        ],
    }


def test_invalid_activation_is_not_forwarded_to_another_node():
    import base64
    import json
    import struct

    from app.services.compute_model_shard import ACTIVATION_LIMIT

    valid = json.loads(encode_activation([[1.0]]))
    invalid_packets = [
        "not-json", 7, [], "[]", "x" * (ACTIVATION_LIMIT + 1),
        json.dumps({**valid, "rows": True}),
        json.dumps({**valid, "cols": "1"}),
        json.dumps({**valid, "rows": 9_000_000}),
        json.dumps({**valid, "data": valid["data"] + "!"}),
        json.dumps({**valid, "data": base64.b64encode(struct.pack("<f", float("nan"))).decode()}),
        json.dumps({**valid, "cols": 2}),
    ]
    for packet in invalid_packets:
        calls, failed = [], []

        async def exchange(node, job):
            calls.append((node, job["phase"]))
            if job["phase"] == "finish":
                return {"text": "done"}
            return {"activation": packet, "token": None}

        assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) is None
        assert failed == ["a"]
        assert calls == [("a", "prefill"), ("a", "finish"), ("b", "finish"), ("c", "finish")]


def test_inconsistent_shape_fails_before_the_next_shard():
    for bad in (encode_activation([[1.0]]), encode_activation([[1.0, 2.0]] * 2)):
        calls, failed = [], []

        async def exchange(node, job):
            calls.append((node, job["phase"]))
            if job["phase"] == "finish":
                return {"text": "done"}
            return {"activation": encode_activation([[1.0, 2.0]]) if node == "a" else bad}

        assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) is None
        assert failed == ["b"]
        assert ("c", "prefill") not in calls


def test_decode_rejects_multiple_rows_and_discards_partial_answer():
    calls, failed = [], []

    async def exchange(node, job):
        calls.append((node, job["phase"]))
        if job["phase"] == "finish":
            return {"text": "done"}
        if job["phase"] == "decode":
            return {"activation": encode_activation([[1.0, 2.0]] * 2)}
        if node == "c":
            return {"token": 1, "done": False, "text": "partial"}
        return {"activation": encode_activation([[1.0, 2.0]])}

    assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) is None
    assert failed == ["a"]
    assert ("b", "decode") not in calls


def test_malformed_terminal_reply_cannot_be_accepted_as_model_text():
    replies = [
        {"text": "invented"},
        {"text": "invented", "token": True, "done": True},
        {"text": "invented", "token": -1, "done": True},
        {"text": "invented", "token": 1, "done": "true"},
        {"text": 123, "token": 1, "done": True},
        {"text": "invented", "token": 1, "done": True, "activation": encode_activation([[1.0]])},
    ]
    for reply in replies:
        failed = []

        async def exchange(node, job):
            if job["phase"] == "finish":
                return {"text": "done"}
            if node == "c":
                return reply
            return {"activation": encode_activation([[1.0, 2.0]])}

        assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) is None
        assert failed == ["c"]


def test_trained_shard_plan_requires_and_transmits_digest():
    planned = _planned_three_shards()
    planned["model"] = "qwen2.5:3b"
    calls = []

    async def exchange(node, job):
        calls.append((node, job))
        if job["phase"] == "finish":
            return {"text": "done"}
        if node == "c":
            return {"text": "answer", "token": 1, "done": True}
        return {"activation": encode_activation([[1.0, 2.0]])}

    assert asyncio.run(run_sharded(planned, "hello", exchange=exchange)) is None
    assert calls == []
    planned["model_digest"] = "sha256:" + "a" * 64
    assert asyncio.run(run_sharded(planned, "hello", exchange=exchange)) == "answer"
    assert all(job["model_digest"] == planned["model_digest"] for _, job in calls)
