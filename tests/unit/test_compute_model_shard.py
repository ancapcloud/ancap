"""One model split across layer shards matches a single-host run."""

import asyncio

from app.services.compute_model_pool import run_sharded
from app.services.compute_model_shard import decode_activation, encode_activation
import scripts.compute_shard as runtime


def test_activation_round_trip_keeps_values():
    rows = [[0.25, -1.5, 3.0], [4.0, 5.5, 6.25]]
    restored = decode_activation(encode_activation(rows))
    assert restored == rows


def test_split_tiny_model_matches_full_run(monkeypatch):
    prompt = "shard-check"
    monkeypatch.setattr(runtime, "RUNS", {})
    expected = runtime.run_tiny_full(prompt, steps=4)
    # Each physical node has its own KV state. Simulate separate stores.
    stores = {"a": {}, "b": {}}
    steps = []

    async def exchange(node, job):
        monkeypatch.setattr(runtime, "RUNS", stores[node])
        if job["phase"] != "finish":
            steps.append((node, job["step"]))
        return runtime.run_job(job)

    planned = {
        "mode": "sharded",
        "model": "ancap-tiny",
        "max_tokens": 4,
        "shards": [
            {"node": "a", "layer_start": 0, "layer_end": 2},
            {"node": "b", "layer_start": 2, "layer_end": runtime.TINY_LAYERS},
        ],
    }
    text = asyncio.run(run_sharded(planned, prompt, exchange=exchange))
    assert text
    assert text == expected
    assert stores == {"a": {}, "b": {}}
    assert steps == [(node, step) for step in range(len(steps) // 2) for node in ("a", "b")]


def test_dropped_shard_does_not_invent_an_answer(monkeypatch):
    monkeypatch.setattr(runtime, "RUNS", {})
    async def exchange(node, job):
        if node == "b":
            return None
        return runtime.run_job(job)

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
    assert runtime.RUNS == {}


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


def test_exact_terminal_text_keeps_control_words_whitespace_and_empty_prefix():
    for answers, expected in (
        (["shard"], "shard"),
        (["done"], "done"),
        (["  answer\n"], "  answer\n"),
        (["", "Ж", "Ж🙂"], "Ж🙂"),
        ([""], None),
        ([" \n"], None),
    ):
        steps, failed = [], []

        async def exchange(node, job):
            if job["phase"] == "finish":
                return {"text": "done"}
            if node == "c":
                i = job["step"]
                steps.append(i)
                exact = answers[i]
                return {
                    "text": exact.strip() or "shard",  # legacy transport
                    "terminal_text": exact,
                    "token": i,
                    "done": i == len(answers) - 1,
                }
            return {"activation": encode_activation([[1.0, 2.0]])}

        assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) == expected
        assert steps == list(range(len(answers)))
        assert failed == []


def test_invalid_exact_terminal_text_discards_partial_answer():
    for invalid in (None, 42, "a" * 12001):
        failed = []

        async def exchange(node, job):
            if job["phase"] == "finish":
                return {"text": "done"}
            if node == "c":
                return {
                    "text": "partial",
                    "terminal_text": invalid if job["step"] else "partial",
                    "token": 1,
                    "done": job["step"] > 0,
                }
            return {"activation": encode_activation([[1.0, 2.0]])}

        assert asyncio.run(run_sharded(_planned_three_shards(), "hello", exchange=exchange, failed=failed)) is None
        assert failed == ["c"]
