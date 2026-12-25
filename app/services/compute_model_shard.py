"""Layer shards for one model across consented nodes.

Each node holds only its assigned layers. The coordinator relays activations.
Nodes talk only to ANCAP. Combined capacity is measured spare RAM only.
"""

from __future__ import annotations

import base64
import json
import math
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


def decode_activation(text: str) -> list[list[float]]:
    payload = json.loads(text)
    rows = int(payload["rows"])
    cols = int(payload["cols"])
    raw = base64.b64decode(payload["data"])
    if rows <= 0 or cols <= 0 or len(raw) != rows * cols * 4:
        raise ValueError("invalid activation shape")
    flat = struct.unpack(f"<{rows * cols}f", raw)
    if any(not math.isfinite(value) for value in flat):
        raise ValueError("invalid activation")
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
    if prompt is not None:
        job["prompt"] = prompt
    if activation is not None:
        job["activation"] = activation
    if token is not None:
        job["token"] = int(token)
    return job
