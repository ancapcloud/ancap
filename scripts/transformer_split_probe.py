"""Offline P4 experiment: two attention blocks in separate local processes.

Synthetic deterministic weights and inputs only. No model download, network,
ANCAP API, credentials, billing, or marketplace integration.
"""
import argparse
import hashlib
import json
import math
import statistics
import subprocess
import sys
import time

TOKENS = 8
WIDTH = 12
HIDDEN = 24
VOCAB = 16
TIMEOUT = 15
TOLERANCE = 1e-10


def matrix(rows, cols, salt):
    return [[math.sin((i + 1) * (j + 3) + salt) * 0.18
             for j in range(cols)] for i in range(rows)]


def linear(rows, weights):
    return [[sum(a * b for a, b in zip(row, col))
             for col in zip(*weights)] for row in rows]


def normalize(row):
    mean = sum(row) / len(row)
    scale = math.sqrt(sum((v - mean) ** 2 for v in row) / len(row) + 1e-5)
    return [(v - mean) / scale for v in row]


def block(rows, index):
    """Single-head causal attention + residual + feed-forward + residual."""
    norm = [normalize(row) for row in rows]
    salt = 20 * index
    q, k, v = [linear(norm, matrix(WIDTH, WIDTH, salt + i)) for i in (1, 2, 3)]
    attended = []
    for pos, query in enumerate(q):
        scores = [sum(a * b for a, b in zip(query, key)) / math.sqrt(WIDTH)
                  for key in k[:pos + 1]]
        exps = [math.exp(score - max(scores)) for score in scores]
        total = sum(exps)
        attended.append([sum(w * value[col] for w, value in zip(exps, v)) / total
                         for col in range(WIDTH)])
    projected = linear(attended, matrix(WIDTH, WIDTH, salt + 4))
    residual = [[a + b for a, b in zip(x, y)] for x, y in zip(rows, projected)]
    hidden = linear([normalize(row) for row in residual], matrix(WIDTH, HIDDEN, salt + 5))
    activated = [[max(0.0, x) for x in row] for row in hidden]
    output = linear(activated, matrix(HIDDEN, WIDTH, salt + 6))
    return [[a + b for a, b in zip(x, y)] for x, y in zip(residual, output)]


def first_stage():
    return block(matrix(TOKENS, WIDTH, 17), 1)


def second_stage(activation):
    return linear([normalize(row) for row in block(activation, 2)],
                  matrix(WIDTH, VOCAB, 91))


def validate_tensor(value, cols):
    if (not isinstance(value, list) or len(value) != TOKENS
            or any(not isinstance(row, list) or len(row) != cols for row in value)):
        raise ValueError("unexpected tensor shape")
    for row in value:
        for x in row:
            if type(x) not in (int, float) or not math.isfinite(x) or abs(x) > 1e6:
                raise ValueError("invalid tensor value")
    return value


def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")


def stage_process(stage, data=b"", *, fail=False):
    # Only this fixed, trusted local module is executed; no arbitrary commands.
    command = [sys.executable, "-m", "scripts.transformer_split_probe", "--worker", stage]
    if fail:
        command.append("--fail")
    started = time.perf_counter()
    result = subprocess.run(command, input=data, capture_output=True,
                            timeout=TIMEOUT, check=True)
    elapsed = time.perf_counter() - started
    if len(result.stdout) > 65536:
        raise ValueError("unexpected response size")
    return json.loads(result.stdout), elapsed


def compare(reference, candidate):
    validate_tensor(reference, VOCAB)
    validate_tensor(candidate, VOCAB)
    return max(abs(a - b) for r, c in zip(reference, candidate) for a, b in zip(r, c))


def trial(*, fail_second=False):
    started = time.perf_counter()
    reference = second_stage(first_stage())
    local_seconds = time.perf_counter() - started
    started = time.perf_counter()
    try:
        activation, first_seconds = stage_process("first")
        packet = encode(validate_tensor(activation, WIDTH))
        candidate, second_seconds = stage_process("second", packet, fail=fail_second)
        error = compare(reference, candidate)
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        return {"status": "failed", "reason": "stage unavailable or invalid response",
                "verified": False}
    split_seconds = time.perf_counter() - started
    if error > TOLERANCE:
        return {"status": "mismatch", "verified": False, "max_abs_error": error}
    return {
        "status": "verified", "verified": True, "max_abs_error": error,
        "reference_sha256": hashlib.sha256(encode(reference)).hexdigest(),
        "activation_bytes": len(packet), "local_seconds": local_seconds,
        "split_seconds": split_seconds, "first_seconds": first_seconds,
        "second_seconds": second_seconds,
        "local_input_positions_per_second": TOKENS / max(local_seconds, 1e-12),
        "split_input_positions_per_second": TOKENS / max(split_seconds, 1e-12),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3, choices=range(1, 11))
    parser.add_argument("--worker", choices=("first", "second"), help=argparse.SUPPRESS)
    parser.add_argument("--fail", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        if args.fail:
            return 2
        if args.worker == "first":
            result = first_stage()
        else:
            raw = sys.stdin.buffer.read(65537)
            if len(raw) > 65536:
                raise ValueError("unexpected activation size")
            result = second_stage(validate_tensor(json.loads(raw), WIDTH))
        print(encode(result).decode("ascii"))
        return 0
    if args.fail:
        parser.error("--fail is only for a test worker")
    runs = [trial() for _ in range(args.trials)]
    failures = sum(not r["verified"] for r in runs)
    fault = trial(fail_second=True)
    summary = {
        "experiment": "synthetic_causal_attention_two_processes_same_host",
        "tokens": TOKENS, "width": WIDTH, "blocks": 2, "trials": args.trials,
        "passed": args.trials - failures, "failed": failures,
        "second_stage_failure_rejected": fault == {
            "status": "failed", "reason": "stage unavailable or invalid response", "verified": False},
        "runs": runs,
        "commercial": False,
    }
    if not failures:
        for key in ("local_seconds", "split_seconds", "local_input_positions_per_second", "split_input_positions_per_second"):
            summary["median_" + key] = statistics.median(r[key] for r in runs)
    print(json.dumps(summary, indent=2))
    return int(bool(failures or not summary["second_stage_failure_rejected"]))


if __name__ == "__main__":
    sys.exit(main())
