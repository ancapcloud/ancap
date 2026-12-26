"""Layer shards for one model across consented nodes.

Each node holds only its assigned layers. The coordinator relays activations.
Nodes talk only to ANCAP. Combined capacity is measured spare RAM only.
"""

from __future__ import annotations

import base64
import json
import math
import re
import struct

MODEL_LAYERS = {
    "qwen2.5:3b": 36,
    "qwen2.5:1.5b": 28,
    "ancap-tiny": 4,
}
MAX_SHARDS = 8
ACTIVATION_LIMIT = 8_000_000
# Packed Qwen embeddings stay on the first and last shards. This is measured
# model structure, not extra invented capacity.
EMBED_RAM_MB = {
    "qwen2.5:3b": 256,
    "qwen2.5:1.5b": 192,
    "ancap-tiny": 0,
}


def valid_model_digest(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", value) is not None


def layer_count(model: str | None) -> int:
    if not model:
        return 0
    return int(MODEL_LAYERS.get(model) or 0)


def per_layer_ram_mb(need_ram_mb: int, layers: int) -> int:
    if layers <= 0 or need_ram_mb <= 0:
        return 0
    return max(1, math.ceil(need_ram_mb / layers))


def embed_ram_mb(model: str | None) -> int:
    return int(EMBED_RAM_MB.get(model or "") or 0)


def shard_ram_need(
    need_ram_mb: int,
    layers: int,
    layer_start: int,
    layer_end: int,
    model: str | None = None,
) -> int:
    held = max(0, layer_end - layer_start)
    need = held * per_layer_ram_mb(need_ram_mb, layers)
    if held and (layer_start == 0 or layer_end == layers):
        need += embed_ram_mb(model)
    return need


def max_layers_for(spare_mb: int, need_ram_mb: int, layers: int) -> int:
    per = per_layer_ram_mb(need_ram_mb, layers)
    if spare_mb < per or per <= 0:
        return 0
    return spare_mb // per


def assign_layers(nodes, model: str, need_ram_mb: int, spare_of) -> list[dict] | None:
    """Give contiguous layers to lower-ping nodes by measured spare RAM."""
    layers = layer_count(model)
    if layers <= 0 or not nodes:
        return None
    remaining = layers
    cursor = 0
    shards = []
    for index, node in enumerate(nodes):
        if remaining <= 0 or len(shards) >= MAX_SHARDS:
            break
        spare = int(spare_of(node) or 0)
        start = cursor
        tax = embed_ram_mb(model) if start == 0 else 0
        cap = max_layers_for(max(0, spare - tax), need_ram_mb, layers)
        if cap <= 0:
            continue
        take = min(remaining, cap)
        later = any(int(spare_of(other) or 0) > 0 for other in nodes[index + 1 :])
        if take == remaining and later and remaining > 1:
            take = max(1, remaining - 1)
        end = start + take
        if end == layers:
            tax += embed_ram_mb(model)
            while take > 1 and spare < shard_ram_need(
                need_ram_mb, layers, start, start + take, model
            ):
                take -= 1
            end = start + take
            if take == remaining and later and remaining > 1:
                take = max(1, remaining - 1)
                end = start + take
        need = shard_ram_need(need_ram_mb, layers, start, end, model)
        if spare < need or take <= 0:
            continue
        shards.append(
            {
                "node": node,
                "layer_start": start,
                "layer_end": end,
                "need_ram_mb": need,
                "spare_ram_mb": spare,
            }
        )
        cursor = end
        remaining -= take
    if remaining > 0 or len(shards) < 2:
        return None
    if shards[-1]["layer_end"] != layers:
        return None
    last = shards[-1]
    last_need = shard_ram_need(
        need_ram_mb, layers, last["layer_start"], last["layer_end"], model
    )
    if last["spare_ram_mb"] < last_need:
        return None
    last["need_ram_mb"] = last_need
    return shards


def encode_activation(rows: list[list[float]]) -> str:
    if not rows or not rows[0]:
        raise ValueError("empty activation")
    width = len(rows[0])
    flat = []
    for row in rows:
        if len(row) != width:
            raise ValueError("ragged activation")
        for value in row:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("invalid activation")
            flat.append(number)
    packed = struct.pack(f"<{len(flat)}f", *flat)
    payload = {
        "rows": len(rows),
        "cols": width,
        "data": base64.b64encode(packed).decode("ascii"),
    }
    text = json.dumps(payload, separators=(",", ":"))
    if len(text) > ACTIVATION_LIMIT:
        raise ValueError("activation too large")
    return text


def _activation_packet(text: str) -> tuple[int, int, bytes]:
    if not isinstance(text, str) or not 0 < len(text) <= ACTIVATION_LIMIT:
        raise ValueError("invalid activation size")
    payload = json.loads(text)
    if not isinstance(payload, dict) or set(payload) != {"rows", "cols", "data"}:
        raise ValueError("invalid activation packet")
    rows, cols, data = payload["rows"], payload["cols"], payload["data"]
    if (
        type(rows) is not int or type(cols) is not int
        or rows <= 0 or cols <= 0 or not isinstance(data, str)
        or rows * cols * 4 > ACTIVATION_LIMIT
    ):
        raise ValueError("invalid activation shape")
    raw = base64.b64decode(data, validate=True)
    if len(raw) != rows * cols * 4:
        raise ValueError("invalid activation shape")
    if any(not math.isfinite(value) for (value,) in struct.iter_unpack("<f", raw)):
        raise ValueError("invalid activation")
    return rows, cols, raw


def activation_shape(text: str) -> tuple[int, int]:
    """Validate wire data without expanding it into Python float lists."""
    rows, cols, _ = _activation_packet(text)
    return rows, cols


def decode_activation(text: str) -> list[list[float]]:
    rows, cols, raw = _activation_packet(text)
    flat = struct.unpack(f"<{rows * cols}f", raw)
    return [list(flat[index * cols : (index + 1) * cols]) for index in range(rows)]


def shard_job(
    *,
    run_id: str,
    model: str,
    layer_start: int,
    layer_end: int,
    phase: str,
    prompt: str | None = None,
    activation: str | None = None,
    token: int | None = None,
    max_tokens: int = 48,
    model_digest: str | None = None,
    step: int | None = None,
) -> dict:
    job = {
        "ancap": "shard",
        "run": run_id,
        "model": model,
        "layer_start": int(layer_start),
        "layer_end": int(layer_end),
        "phase": phase,
        "max_tokens": int(max_tokens),
    }
    if step is not None:
        job["step"] = step
    if model_digest is not None:
        job["model_digest"] = model_digest
    if prompt is not None:
        job["prompt"] = prompt
    if activation is not None:
        job["activation"] = activation
    if token is not None:
        job["token"] = int(token)
    return job
