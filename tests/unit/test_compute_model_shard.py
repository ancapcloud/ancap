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
