"""Offline comparison of the actual ANCAP full-range and split shard runtime.

Both layouts run on the SAME host/process with isolated KV/weight caches.
No network, provider account, model download, or marketplace order.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time

from app.services.compute_model_shard import activation_shape, layer_count, shard_job
from scripts import compute_shard as runtime

MODEL_CHOICES = ("ancap-tiny", "qwen2.5:1.5b", "qwen2.5:3b")
PROMPT = "List three colors."
MAX_PROBE_TOKENS = 8


def _layout(model, digest, ranges, limit):
    old_runs, old_cache = runtime.RUNS, runtime.QWEN_CACHE
    stores = [({}, {}) for _ in ranges]
    records = []
    packet_bytes = 0
    token = None
    started = time.perf_counter()
    first_seconds = None
    try:
        for step in range(limit):
            activation = None
            for index, (start, end) in enumerate(ranges):
                runtime.RUNS, runtime.QWEN_CACHE = stores[index]
                job = shard_job(
                    run_id="offline-probe", model=model, model_digest=digest,
                    layer_start=start, layer_end=end,
                    phase="prefill" if step == 0 else "decode",
                    step=step, max_tokens=limit,
                    prompt=PROMPT if index == 0 and step == 0 else None,
                    token=token if index == 0 and step else None,
                    activation=activation if index else None,
                )
                result = runtime.run_job(job)
                if index + 1 < len(ranges):
                    activation = result.get("activation")
                    rows, _width = activation_shape(activation)
                    if result.get("token") is not None or (step and rows != 1):
                        raise ValueError("invalid intermediate reply")
                    packet_bytes += len(activation.encode("utf-8"))
                    continue
                token, answer, done = result.get("token"), result.get("text"), result.get("done")
                if (
                    type(token) is not int or token < 0 or type(done) is not bool
                    or not isinstance(answer, str) or result.get("activation") is not None
                ):
                    raise ValueError("invalid terminal reply")
                records.append((token, answer, done))
                if first_seconds is None:
                    first_seconds = time.perf_counter() - started
            if done:
                break
        if not records or not records[-1][2]:
            raise ValueError("generation did not finish within the agreed limit")
        elapsed = time.perf_counter() - started
        return records, {
            "generated_tokens": len(records),
            "seconds_to_first_token": first_seconds,
            "elapsed_seconds": elapsed,
            "relayed_activation_bytes": packet_bytes,
            "trace_sha256": hashlib.sha256(
                json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        }
    finally:
        # These are process-local stores created solely for the probe. Release
        # them even on failure; never alter a caller's existing runtime state.
        for runs, cache in stores:
            runs.clear()
            cache.clear()
        runtime.RUNS, runtime.QWEN_CACHE = old_runs, old_cache


def compare_layouts(model, digest, split_at, limit):
    layers = layer_count(model)
    if model not in MODEL_CHOICES or type(split_at) is not int or not 1 <= split_at < layers:
        raise ValueError("invalid probe split")
    if type(limit) is not int or not 1 <= limit <= MAX_PROBE_TOKENS:
        raise ValueError("invalid probe token limit")
    full, full_stats = _layout(model, digest, [(0, layers)], limit)
    split, split_stats = _layout(model, digest, [(0, split_at), (split_at, layers)], limit)
    match = full == split
    mismatch = next((i for i, (a, b) in enumerate(zip(full, split)) if a != b), None)
    if mismatch is None and len(full) != len(split):
        mismatch = min(len(full), len(split))
    return {
        "status": "match" if match else "mismatch",
        "model": model,
        "model_digest": digest,
        "synthetic": model == "ancap-tiny",
        "same_host_only": True,
        "split_at": split_at,
        "layer_count": layers,
        "max_tokens": limit,
        "first_mismatch_step": mismatch,
        "full": full_stats,
        "split": split_stats,
    }


class PreflightError(ValueError):
    """An expected, safe-to-report local prerequisite failure."""


def _trained_preflight(model):
    resolved = runtime.manifest_gguf(model)
    if resolved is None:
        raise PreflightError("installed manifest/model blob not found")
    if not runtime.numpy_ready():
        raise PreflightError("NumPy is unavailable")
    path, digest = resolved
    try:
        import psutil
        free = psutil.virtual_memory().available
    except (ImportError, OSError):
        raise PreflightError("available RAM cannot be measured") from None
    # Deliberately conservative screen, NOT an upper bound on actual RAM.
    # Both split ranges share one host; embeddings may be duplicated.
    if free < 2 * path.stat().st_size + 1024**3:
        raise PreflightError("insufficient measured RAM for local comparison")
    _path, identity = runtime.verified_blob(model, digest)
    return digest, identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODEL_CHOICES, default="ancap-tiny")
    parser.add_argument("--split-at", type=int)
    parser.add_argument("--max-tokens", type=int, choices=range(1, MAX_PROBE_TOKENS + 1), default=4)
    parser.add_argument("--allow-trained", action="store_true",
                        help="explicitly allow loading the existing full trained model locally")
    args = parser.parse_args(argv)
    split = args.split_at if args.split_at is not None else layer_count(args.model) // 2
    if not 1 <= split < layer_count(args.model):
        parser.error("--split-at must be inside the model layer range")
    if args.model != "ancap-tiny" and not args.allow_trained:
        parser.error("trained comparison needs --allow-trained and enough RAM for the entire model")
    digest = identity = None
    try:
        if args.model != "ancap-tiny":
            digest, identity = _trained_preflight(args.model)
        report = compare_layouts(args.model, digest, split, args.max_tokens)
        if digest is not None and runtime.verified_blob(args.model, digest)[1] != identity:
            raise ValueError("model identity changed during probe")
    except PreflightError as exc:
        print(json.dumps({"status": "failed", "model": args.model, "reason": str(exc)}))
        return 2
    except (ValueError, OSError, MemoryError, OverflowError):
        # Do not emit local paths, private environment values or model text.
        print(json.dumps({"status": "failed", "model": args.model,
                          "reason": "local preflight or shard computation failed"}))
        return 2
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return 0 if report["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
