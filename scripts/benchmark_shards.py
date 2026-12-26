"""Offline diagnostic. Never downloads weights, contacts a node or creates a payment."""
import argparse
import asyncio
import json
from time import perf_counter

from app.services.compute_model_pool import run_sharded
from app.services.compute_model_shard import MODEL_LAYERS
from scripts import compute_shard as runtime


async def measure(model, count, steps, prompt):
    layers = MODEL_LAYERS[model]
    if not 2 <= count <= min(8, layers) or not 1 <= steps <= 48:
        raise ValueError("Invalid shard or token count")
    digest = None if model == "ancap-tiny" else runtime.shard_digest(model)
    if model != "ancap-tiny" and not digest:
        raise ValueError("A local verified model is required")
    shards = [{"node": i, "layer_start": i * layers // count,
               "layer_end": (i + 1) * layers // count} for i in range(count)]
    stores = [({}, {}) for _ in shards]
    tokens = 0
    transferred = 0
    first = None
    start = perf_counter()

    async def exchange(node, job):
        nonlocal tokens, transferred, first
        saved = runtime.RUNS, runtime.QWEN_CACHE
        try:
            runtime.RUNS, runtime.QWEN_CACHE = stores[node]
            result = runtime.run_job(job)
        finally:
            runtime.RUNS, runtime.QWEN_CACHE = saved
        if job["phase"] != "finish":
            transferred += len(result.get("activation") or "")
            if node == count - 1:
                tokens += 1
                if first is None:
                    first = perf_counter() - start
        return result

    answer = await run_sharded({"shards": shards, "model": model,
                                "model_digest": digest, "max_tokens": steps}, prompt, exchange)
    elapsed = perf_counter() - start
    if not answer or not tokens:
        raise RuntimeError("No complete output")
    if model == "ancap-tiny" and answer != runtime.run_tiny_full(prompt, steps=steps):
        raise RuntimeError("Output differs from the reference")
    return dict(local_only=True, model=model, shards=count, first_step_s=first,
                steps=tokens, seconds=elapsed, steps_per_second=tokens / elapsed,
                activation_chars=transferred)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=MODEL_LAYERS, default="ancap-tiny")
    parser.add_argument("--steps", type=int, default=4)
    args = parser.parse_args()
    for size in (2, 4, 8):
        if size <= MODEL_LAYERS[args.model]:
            print(json.dumps(asyncio.run(measure(args.model, size, args.steps, "shard-check"))))
