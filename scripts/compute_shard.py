"""Run assigned transformer layers for one ANCAP model shard.

The node talks only to the coordinator. It loads the layers it was given,
keeps a run-local KV cache, and returns activations or the next token.
Weights stay on this computer. Missing weights or a bad activation fail closed.
"""

from __future__ import annotations

import codecs
import hashlib
import heapq
import json
import math
import mmap
import os
import unicodedata
import struct
import time
from pathlib import Path

from app.services.compute_model_shard import (
    activation_shape, decode_activation, encode_activation, layer_count, valid_model_digest,
)

TINY_LAYERS = 4
TINY_WIDTH = 8
TINY_HIDDEN = 16
TINY_VOCAB = 32
TINY_HEADS = 2
RUNS: dict[str, dict] = {}
SHARD_RUN_IDLE_SECONDS = 600
MAX_ACTIVE_SHARD_RUNS = 2
MAX_SHARD_STEPS = 48
MAX_PREFILL_ROWS = 128
MAX_QWEN_VOCAB = 262144
# Bound the temporary decoded float32 weight tile, not total process memory.
PACKED_TILE_BYTES = 8 * 1024**2


def _memory_pressure():
    try:
        import psutil
        return psutil.virtual_memory().available < 256 * 1024**2
    except (ImportError, OSError):
        # Without measurements keep the existing one-range and idle limits.
        return False


def expire_runs():
    """Called by the serialized provider worker, including idle polls."""
    now = time.monotonic()
    if QWEN_CACHE and _memory_pressure():
        # The next step can reload verified weights. Preserve sequence and KV.
        QWEN_CACHE.clear()
    for key, state in list(RUNS.items()):
        if now - state["last_activity"] >= SHARD_RUN_IDLE_SECONDS:
            RUNS.pop(key, None)
    _discard_unused_weights()


def _finite_rows(rows, width):
    if not isinstance(rows, list) or not rows:
        raise ValueError("invalid activation")
    checked = []
    for row in rows:
        if not isinstance(row, list) or len(row) != width:
            raise ValueError("invalid activation width")
        values = []
        for item in row:
            number = float(item)
            if not math.isfinite(number):
                raise ValueError("invalid activation value")
            values.append(number)
        checked.append(values)
    return checked


def _matmul(rows, weights):
    return [
        [sum(a * b for a, b in zip(row, col)) for col in zip(*weights)] for row in rows
    ]


def _rmsnorm(row, weight, eps=1e-6):
    scale = math.sqrt(sum(v * v for v in row) / len(row) + eps)
    return [(v / scale) * w for v, w in zip(row, weight)]


def _softmax(scores):
    peak = max(scores)
    exps = [math.exp(score - peak) for score in scores]
    total = sum(exps) or 1.0
    return [value / total for value in exps]


def _tiny_weight(rows, cols, salt):
    return [
        [math.sin((i + 1) * (j + 3) + salt) * 0.18 for j in range(cols)]
        for i in range(rows)
    ]


def _tiny_embed(token):
    return [math.sin((token + 1) * (i + 1) * 0.17) * 0.2 for i in range(TINY_WIDTH)]


def _tiny_block(rows, layer, cache):
    width = TINY_WIDTH
    heads = TINY_HEADS
    dim = width // heads
    normed = [_rmsnorm(row, [1.0] * width) for row in rows]
    q = _matmul(normed, _tiny_weight(width, width, 10 + layer))
    k = _matmul(normed, _tiny_weight(width, width, 20 + layer))
    v = _matmul(normed, _tiny_weight(width, width, 30 + layer))
    keys = cache.setdefault("k", [])
    vals = cache.setdefault("v", [])
    keys.extend(k)
    vals.extend(v)
    attended = []
    for pos, query in enumerate(q):
        pieces = []
        visible = len(keys) - len(q) + pos + 1
        for head in range(heads):
            qh = query[head * dim : (head + 1) * dim]
            scores = []
            for prev in range(visible):
                kh = keys[prev][head * dim : (head + 1) * dim]
                scores.append(
                    sum(a * b for a, b in zip(qh, kh)) / math.sqrt(dim)
                )
            weights = _softmax(scores)
            mixed = [0.0] * dim
            for prev, weight in enumerate(weights):
                vh = vals[prev][head * dim : (head + 1) * dim]
                mixed = [a + weight * b for a, b in zip(mixed, vh)]
            pieces.extend(mixed)
        attended.append(pieces)
    projected = _matmul(attended, _tiny_weight(width, width, 40 + layer))
    residual = [[a + b for a, b in zip(x, y)] for x, y in zip(rows, projected)]
    hidden = _matmul(
        [_rmsnorm(row, [1.0] * width) for row in residual],
        _tiny_weight(width, TINY_HIDDEN, 50 + layer),
    )
    activated = [[max(0.0, x) for x in row] for row in hidden]
    output = _matmul(activated, _tiny_weight(TINY_HIDDEN, width, 60 + layer))
    return [[a + b for a, b in zip(x, y)] for x, y in zip(residual, output)]


def _checked_token_id(token, vocab):
    if type(token) is not int or not 0 <= token < vocab:
        raise ValueError("invalid shard token ID")
    return token


def _tiny_tokens(prompt):
    raw = (prompt or "a").encode("utf-8")[:64] or b"a"
    return [byte % TINY_VOCAB for byte in raw]


def _tiny_decode_piece(token):
    alphabet = "abcdefghijklmnopqrstuvwxyz012345"
    return alphabet[token % len(alphabet)]


def _run_tiny(job, state):
    start = int(job["layer_start"])
    end = int(job["layer_end"])
    phase = job["phase"]
    if phase == "finish":
        return {"text": "done", "activation": None, "token": None}
    if start == 0:
        if phase == "prefill":
            tokens = _tiny_tokens(job.get("prompt") or "")
            rows = [_tiny_embed(token) for token in tokens]
            state["tokens"] = tokens
        else:
            token = _checked_token_id(job.get("token"), TINY_VOCAB)
            rows = [_tiny_embed(token)]
            state.setdefault("tokens", []).append(token)
    else:
        rows = _finite_rows(decode_activation(job["activation"]), TINY_WIDTH)
    caches = state.setdefault("layers", {})
    for layer in range(start, end):
        rows = _tiny_block(rows, layer, caches.setdefault(layer, {}))
    if end == TINY_LAYERS:
        normed = [_rmsnorm(row, [1.0] * TINY_WIDTH) for row in rows]
        last = [
            sum(a * b for a, b in zip(normed[-1], _tiny_embed(index)))
            for index in range(TINY_VOCAB)
        ]
        token = max(range(TINY_VOCAB), key=lambda index: last[index])
        state.setdefault("tokens", []).append(token)
        piece = _tiny_decode_piece(token)
        text = state.get("text", "") + piece
        state["text"] = text
        done = token == 0 or len(text) >= int(job.get("max_tokens") or 48)
        return {
            "text": text if done or phase == "decode" else piece,
            "activation": None,
            "token": token,
            "done": done,
        }
    return {"text": "shard", "activation": encode_activation(rows), "token": None}


def _ollama_roots():
    roots = []
    home = Path.home()
    roots.append(home / ".ollama" / "models")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "Ollama" / "models")
    extra = os.environ.get("OLLAMA_MODELS")
    if extra:
        roots.append(Path(extra))
    return roots


def manifest_gguf(model: str) -> tuple[Path, str] | None:
    if model not in ("qwen2.5:3b", "qwen2.5:1.5b"):
        return None
    name = model.replace(":", "/")
    for root in _ollama_roots():
        manifest = root / "manifests" / "registry.ollama.ai" / "library" / name
        if not manifest.is_file():
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            layers = data.get("layers") if isinstance(data, dict) else None
            if not isinstance(layers, list):
                continue
            models = [
                layer.get("digest") for layer in layers
                if isinstance(layer, dict) and layer.get("mediaType") == "application/vnd.ollama.image.model"
            ]
            if len(models) != 1 or not valid_model_digest(models[0]):
                continue
            digest = models[0]
            blob = root / "blobs" / digest.replace(":", "-")
            if blob.is_file():
                return blob, digest
        except (OSError, ValueError):
            continue
    return None


def find_gguf(model: str) -> Path | None:
    resolved = manifest_gguf(model)
    if resolved:
        return resolved[0]
    override = os.environ.get("ANCAP_SHARD_GGUF")
    if override and Path(override).is_file():
        return Path(override)
    return None


def shard_digest(model: str) -> str | None:
    """Advertise the manifest identity, not proof of the file contents."""
    if not numpy_ready():
        return None
    resolved = manifest_gguf(model)
    return resolved[1] if resolved else None


def _file_identity(path: Path) -> tuple:
    stat = path.stat()
    return (str(path.resolve()), stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


# Hash a stable local blob once per identity. No model contents leave the node.
VERIFIED_BLOBS: dict[tuple, str] = {}


def verified_blob(model: str, expected_digest: str) -> tuple[Path, tuple]:
    resolved = manifest_gguf(model)
    if not valid_model_digest(expected_digest) or resolved is None or resolved[1] != expected_digest:
        raise ValueError("shard model identity changed or unavailable")
    path, digest = resolved
    identity = _file_identity(path)
    if VERIFIED_BLOBS.get(identity) != digest:
        checksum = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                checksum.update(block)
        if "sha256:" + checksum.hexdigest() != digest or _file_identity(path) != identity:
            raise ValueError("shard model digest mismatch")
        # Bounded by the supported models, without retaining obsolete file identities.
        if len(VERIFIED_BLOBS) >= 8:
            VERIFIED_BLOBS.clear()
        VERIFIED_BLOBS[identity] = digest
    return path, identity


def numpy_ready() -> bool:
    try:
        import numpy  # noqa: F401
    except ImportError:
        return False
    return True


def ready(model: str | None = None) -> bool:
    if model == "ancap-tiny":
        return True
    if not numpy_ready():
        return False
    if model:
        return find_gguf(model) is not None
    return any(find_gguf(name) is not None for name in ("qwen2.5:3b", "qwen2.5:1.5b"))


def _needed_tensor(name: str, layer_start: int, layer_end: int, layers: int) -> bool:
    if name == "token_embd.weight" and (layer_start == 0 or layer_end == layers):
        return True
    if name in ("output_norm.weight", "output.weight") and layer_end == layers:
        return True
    if name.startswith("blk."):
        try:
            layer = int(name.split(".", 2)[1])
        except (IndexError, ValueError):
            return False
        return layer_start <= layer < layer_end
    return False


_QUANT_LAYOUT = {2: (32, 18), 8: (32, 34), 12: (256, 144), 14: (256, 210)}


def _tensor_nbytes(count: int, kind: int) -> int:
    if kind == 0:
        return count * 4
    if kind == 1:
        return count * 2
    if kind in _QUANT_LAYOUT:
        block, size = _QUANT_LAYOUT[kind]
        return ((count + block - 1) // block) * size
    raise ValueError("unsupported tensor type")


class PackedTensor:
    """Quantized GGUF weights kept packed until a shard computes."""

    def __init__(self, raw: bytes, dims, kind: int):
        self.raw = raw
        self.dims = [int(dim) for dim in dims]
        self.kind = int(kind)
        self.shape = tuple(reversed(self.dims))

    def dequant(self):
        import numpy as np

        count = 1
        for dim in self.dims:
            count *= dim
        if self.kind == 2:
            data = _dequant_q4_0(np, self.raw, 0, count)
        elif self.kind == 8:
            data = _dequant_q8_0(np, self.raw, 0, count)
        elif self.kind == 12:
            data = _dequant_q4_k(np, self.raw, 0, count)
        elif self.kind == 14:
            data = _dequant_q6_k(np, self.raw, 0, count)
        else:
            raise ValueError("unsupported tensor type")
        return data.reshape(self.shape)

    def rows(self, start: int, end: int):
        import numpy as np

        if len(self.shape) != 2:
            raise ValueError("packed rows need a matrix")
        width = int(self.shape[-1])
        block, size = _QUANT_LAYOUT[self.kind]
        if width <= 0 or width % block:
            raise ValueError("invalid packed matrix width")
        if not 0 <= start <= end <= self.shape[0]:
            raise ValueError("invalid packed row range")
        elem_start = start * width
        count = (end - start) * width
        raw = self.raw[(elem_start // block) * size : ((elem_start + count) // block) * size]
        if self.kind == 2:
            data = _dequant_q4_0(np, raw, 0, count)
        elif self.kind == 8:
            data = _dequant_q8_0(np, raw, 0, count)
        elif self.kind == 12:
            data = _dequant_q4_k(np, raw, 0, count)
        else:
            data = _dequant_q6_k(np, raw, 0, count)
        return data.reshape(end - start, width)


def _as_f32(np, weight):
    if isinstance(weight, PackedTensor):
        return weight.dequant()
    return weight


def _read_gguf(path: Path, keep=None):
    import numpy as np

    handle = path.open("rb")
    blob = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        return _parse_gguf(np, blob, keep)
    finally:
        blob.close()
        handle.close()


def _parse_gguf(np, blob, keep=None):
    if blob[:4] != b"GGUF":
        raise ValueError("not a GGUF file")
    if len(blob) < 24:
        raise ValueError("truncated GGUF header")
    version, n_tensors, n_kv = struct.unpack_from("<IQQ", blob, 4)
    if version not in (2, 3):
        raise ValueError("unsupported GGUF")
    offset = 24
    # Even empty names and the smallest scalar values need these bytes.
    # Reject impossible counts before iterating or collecting descriptors.
    if n_kv * 13 + n_tensors * 32 > len(blob) - offset:
        raise ValueError("invalid GGUF header counts")

    def require_bytes(pos, size, error="truncated GGUF metadata"):
        if pos < 0 or size < 0 or size > len(blob) - pos:
            raise ValueError(error)

    def unpack(fmt, pos):
        require_bytes(pos, struct.calcsize(fmt))
        return struct.unpack_from(fmt, blob, pos)

    def read_str(pos):
        (length,) = unpack("<Q", pos)
        pos += 8
        require_bytes(pos, length, "truncated GGUF string")
        text = blob[pos : pos + length].decode("utf-8")
        return text, pos + length

    scalar_formats = {
        0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i",
        6: "<f", 7: "<B", 10: "<Q", 11: "<q", 12: "<d",
    }
    # For variable-sized values, count only the mandatory length/type fields.
    minimum_bytes = {kind: struct.calcsize(fmt) for kind, fmt in scalar_formats.items()}
    minimum_bytes.update({8: 8, 9: 12})

    def read_value(pos, kind, depth=0):
        if kind in scalar_formats:
            fmt = scalar_formats[kind]
            (value,) = unpack(fmt, pos)
            if kind == 7:
                if value not in (0, 1):
                    raise ValueError("invalid GGUF boolean")
                value = bool(value)
            return value, pos + minimum_bytes[kind]
        if kind == 8:
            return read_str(pos)
        if kind == 9:
            if depth >= 32:
                raise ValueError("GGUF array nesting limit")
            inner, count = unpack("<IQ", pos)
            pos += 12
            if inner not in minimum_bytes:
                raise ValueError("unknown GGUF array element type")
            if count > (len(blob) - pos) // minimum_bytes[inner]:
                raise ValueError("invalid GGUF array length")
            items = []
            for _ in range(count):
                value, pos = read_value(pos, inner, depth + 1)
                items.append(value)
            return items, pos
        raise ValueError("unknown GGUF value")

    meta = {}
    for _ in range(n_kv):
        key, offset = read_str(offset)
        if key in meta:
            raise ValueError("duplicate GGUF metadata key")
        (kind,) = unpack("<I", offset)
        offset += 4
        meta[key], offset = read_value(offset, kind)
    infos = []
    names = set()
    for _ in range(n_tensors):
        name, offset = read_str(offset)
        if name in names:
            raise ValueError("duplicate GGUF tensor name")
        names.add(name)
        (n_dims,) = unpack("<I", offset)
        offset += 4
        if not 1 <= n_dims <= 4:
            raise ValueError("invalid GGUF tensor rank")
        dims = list(unpack("<" + "Q" * n_dims, offset))
        if not all(dims):
            raise ValueError("invalid GGUF tensor dimensions")
        offset += 8 * n_dims
        kind, data_off = unpack("<IQ", offset)
        offset += 12
        infos.append((name, dims, kind, data_off))
    align = meta.get("general.alignment", 32)
    if type(align) is not int or not 1 <= align <= 4096 or align & (align - 1):
        raise ValueError("invalid GGUF alignment")
    data_start = (offset + align - 1) // align * align
    if data_start > len(blob):
        raise ValueError("truncated GGUF data section")
    data_size = len(blob) - data_start
    offsets = sorted(info[3] for info in infos)
    if len(set(offsets)) != len(offsets):
        raise ValueError("duplicate GGUF tensor offset")
    if any(pos % align or pos >= data_size for pos in offsets):
        raise ValueError("invalid GGUF tensor offset")
    # Establish the next declared boundary even for tensors not assigned
    # to this node. Unassigned tensor types need not be supported locally.
    boundaries = dict(zip(offsets, offsets[1:] + [data_size]))
    selected = []
    for name, dims, kind, data_off in infos:
        if keep is not None and not keep(name):
            continue
        block = _QUANT_LAYOUT.get(kind, (1, 0))[0]
        if dims[0] % block:
            raise ValueError("invalid GGUF quantized row width")
        count = math.prod(dims)
        size = _tensor_nbytes(count, kind)
        if size > boundaries[data_off] - data_off:
            raise ValueError("truncated or overlapping GGUF tensor payload")
        selected.append((name, dims, kind, data_start + data_off, size))
    # Do not copy any assigned weight bytes until all selected spans pass.
    tensors = {}
    for name, dims, kind, start, size in selected:
        raw = blob[start : start + size]
        tensors[name] = _load_tensor(np, raw, dims, kind)
    return meta, tensors


def _load_tensor(np, raw, dims, kind):
    count = 1
    for dim in dims:
        count *= int(dim)
    if kind == 0:
        data = np.frombuffer(raw, dtype="<f4", count=count, offset=0)
        return data.reshape(tuple(reversed(dims))).copy()
    if kind == 1:
        data = np.frombuffer(raw, dtype="<f2", count=count, offset=0)
        return data.astype(np.float32).reshape(tuple(reversed(dims)))
    packed = PackedTensor(bytes(raw), dims, kind)
    if len(dims) == 1:
        return packed.dequant()
    return packed


Q32_BATCH_BLOCKS = 2048  # At most 256 KiB of decoded float32 values.


def _q32_batches(blob_size, offset, count, kind):
    if kind not in (2, 8):
        raise ValueError("invalid Q4_0/Q8_0 kind")
    if offset < 0 or count < 0 or offset > blob_size:
        raise ValueError("invalid Q4_0/Q8_0 range")
    block, size = _QUANT_LAYOUT[kind]
    blocks = (count + block - 1) // block
    if offset + blocks * size > blob_size:
        raise ValueError("truncated Q4_0/Q8_0 weights")
    return (
        (start, min(Q32_BATCH_BLOCKS, blocks - start))
        for start in range(0, blocks, Q32_BATCH_BLOCKS)
    )


def _dequant_q32(np, blob, offset, count, kind):
    """Vectorized Q4_0/Q8_0 decode, with bounded temporary blocks."""
    batches = _q32_batches(len(blob), offset, count, kind)
    block, size = _QUANT_LAYOUT[kind]
    out = np.empty(count, dtype=np.float32)
    for start, nblocks in batches:
        raw = np.frombuffer(
            blob, dtype=np.uint8, count=nblocks * size, offset=offset + start * size
        ).reshape(nblocks, size)
        factors = raw[:, :2].copy().view("<f2").astype(np.float32)
        packed = raw[:, 2:]
        if kind == 2:
            values = np.empty((nblocks, block), dtype=np.int8)
            values[:, :16] = (packed & 15).astype(np.int8) - 8
            values[:, 16:] = (packed >> 4).astype(np.int8) - 8
        else:
            values = packed.view(np.int8)
        decoded = values * factors
        first = start * block
        take = min(nblocks * block, count - first)
        out[first : first + take] = decoded.reshape(-1)[:take]
    return out


def _dequant_q4_0(np, blob, offset, count):
    return _dequant_q32(np, blob, offset, count, 2)


def _dequant_q8_0(np, blob, offset, count):
    return _dequant_q32(np, blob, offset, count, 8)


Q4_K_BATCH_BLOCKS = 256


def _q4_k_batches(blob_size, offset, count):
    if offset < 0 or count < 0 or offset > blob_size:
        raise ValueError("invalid Q4_K range")
    blocks = (count + 255) // 256
    if offset + blocks * 144 > blob_size:
        raise ValueError("truncated Q4_K weights")
    return (
        (start, min(Q4_K_BATCH_BLOCKS, blocks - start))
        for start in range(0, blocks, Q4_K_BATCH_BLOCKS)
    )


def _dequant_q4_k(np, blob, offset, count):
    """Decode bounded batches of GGML Q4_K superblocks, preserving row order."""
    batches = _q4_k_batches(len(blob), offset, count)
    out = np.empty(count, dtype=np.float32)
    for start, nblocks in batches:
        raw = np.frombuffer(
            blob, dtype=np.uint8, count=nblocks * 144, offset=offset + start * 144
        ).reshape(nblocks, 144)
        factors = raw[:, :4].copy().view("<f2").astype(np.float32)
        encoded = raw[:, 4:16]
        scales = np.empty((nblocks, 8), dtype=np.uint8)
        minima = np.empty_like(scales)
        scales[:, :4] = encoded[:, :4] & 63
        minima[:, :4] = encoded[:, 4:8] & 63
        scales[:, 4:] = (encoded[:, 8:12] & 15) | ((encoded[:, :4] >> 6) << 4)
        minima[:, 4:] = (encoded[:, 8:12] >> 4) | ((encoded[:, 4:8] >> 6) << 4)
        packed = raw[:, 16:].reshape(nblocks, 4, 32)
        quant = np.empty((nblocks, 8, 32), dtype=np.uint8)
        quant[:, 0::2] = packed & 15
        quant[:, 1::2] = packed >> 4
        decoded = quant * (factors[:, 0, None, None] * scales[:, :, None])
        decoded -= factors[:, 1, None, None] * minima[:, :, None]
        first = start * 256
        take = min(nblocks * 256, count - first)
        out[first : first + take] = decoded.reshape(-1)[:take]
    return out


Q6_K_BATCH_BLOCKS = 256


def _q6_k_batches(blob_size, offset, count):
    if offset < 0 or count < 0 or offset > blob_size:
        raise ValueError("invalid Q6_K range")
    if count % 256:
        raise ValueError("invalid Q6_K block count")
    blocks = count // 256
    if offset + blocks * 210 > blob_size:
        raise ValueError("truncated Q6_K weights")
    return (
        (start, min(Q6_K_BATCH_BLOCKS, blocks - start))
        for start in range(0, blocks, Q6_K_BATCH_BLOCKS)
    )


def _dequant_q6_k(np, blob, offset, count):
    """GGML Q6_K (256 weights, 210 bytes), decoded in bounded batches."""
    batches = _q6_k_batches(len(blob), offset, count)
    out = np.empty(count, dtype=np.float32)
    shifts = np.array([0, 2, 4, 6], dtype=np.uint8).reshape(1, 1, 4, 1)
    for start, nblocks in batches:
        raw = np.frombuffer(
            blob, dtype=np.uint8, count=nblocks * 210, offset=offset + start * 210
        ).reshape(nblocks, 210)
        low = raw[:, :128].reshape(nblocks, 2, 2, 32)
        high = raw[:, 128:192].reshape(nblocks, 2, 32)
        scales = raw[:, 192:208].view(np.int8).astype(np.float32)
        factors = raw[:, 208:210].copy().view("<f2").astype(np.float32)
        # Each half-superblock stores four groups of 32 values. The upper
        # two bits are interleaved by group, and each scale covers 16 values.
        groups = np.concatenate((low & 15, low >> 4), axis=2)
        upper = ((high[:, :, None, :] >> shifts) & 3) << 4
        quant = (groups | upper).reshape(nblocks, 16, 16).astype(np.int16) - 32
        decoded = quant * (scales * factors)[:, :, None]
        out[start * 256 : (start + nblocks) * 256] = decoded.reshape(-1)
    return out


def _qwen_bos(meta, vocab_size):
    # Qwen2.5's byte-BPE tokenizer does not insert BOS by default.
    # A configured token ID is not a request to insert it; GGUF has
    # a separate boolean flag for that purpose.
    bos = meta.get("tokenizer.ggml.bos_token_id", -1)
    add_bos = meta.get("tokenizer.ggml.add_bos_token", False)
    if (
        type(bos) is not int or not -1 <= bos < vocab_size
        or type(add_bos) is not bool or (add_bos and bos < 0)
    ):
        raise ValueError("missing or invalid shard BOS metadata")
    return bos if add_bos else -1


def _qwen_tokenizer_tables(meta):
    """Validate the byte-BPE vocabulary and ordered merge table."""
    tokens = meta.get("tokenizer.ggml.tokens")
    merges = meta.get("tokenizer.ggml.merges")
    if not isinstance(tokens, list) or not 1 <= len(tokens) <= MAX_QWEN_VOCAB:
        raise ValueError("missing or invalid shard tokenizer vocabulary")
    if not isinstance(merges, list) or len(merges) > MAX_QWEN_VOCAB:
        raise ValueError("missing or invalid shard tokenizer merges")
    index = {}
    for i, token in enumerate(tokens):
        if type(token) is not str or not token or token in index:
            raise ValueError("invalid or duplicate shard tokenizer vocabulary entry")
        index[token] = i
    ranks = {}
    for rank, merge in enumerate(merges):
        if type(merge) is not str or merge.count(" ") != 1:
            raise ValueError("invalid shard tokenizer merge")
        left, right = merge.split(" ")
        pair = (left, right)
        if not left or not right or pair in ranks:
            raise ValueError("invalid or duplicate shard tokenizer merge")
        if left not in index or right not in index or left + right not in index:
            raise ValueError("unrepresentable shard prompt token in tokenizer merge")
        ranks[pair] = rank
    return index, ranks


def _qwen_spec(meta, model):
    # The coordinator partitions a fixed layer count for these two model tags.
    # A matching file digest alone does not establish a supported architecture.
    if model not in ("qwen2.5:3b", "qwen2.5:1.5b") or meta.get("general.architecture") != "qwen2":
        raise ValueError("unsupported shard model architecture")

    def integer(name):
        value = meta.get("qwen2." + name)
        if type(value) is not int or value <= 0:
            raise ValueError("missing or invalid shard model dimensions")
        return value

    layers = integer("block_count")
    width = integer("embedding_length")
    heads = integer("attention.head_count")
    kv_heads = integer("attention.head_count_kv")
    ff_width = integer("feed_forward_length")
    if layers != layer_count(model):
        raise ValueError("shard model layer count mismatch")
    if (
        width > 4096 or ff_width > 65536 or heads > 64 or kv_heads > heads
        or width % heads or heads % kv_heads or (width // heads) % 2
    ):
        raise ValueError("unsupported shard attention dimensions")

    def number(name, minimum, maximum):
        value = meta.get("qwen2." + name)
        if type(value) not in (int, float) or not minimum < value <= maximum:
            raise ValueError("missing or invalid shard model numerical settings")
        return float(value)

    eps = number("attention.layer_norm_rms_epsilon", 0, 1)
    theta = number("rope.freq_base", 0, 1_000_000_000)
    tokens = meta.get("tokenizer.ggml.tokens")
    eos = meta.get("tokenizer.ggml.eos_token_id")
    if (
        not isinstance(tokens, list) or not 1 <= len(tokens) <= MAX_QWEN_VOCAB
        or type(eos) is not int or not 0 <= eos < len(tokens)
    ):
        raise ValueError("missing or invalid shard tokenizer metadata")
    _qwen_tokenizer_tables(meta)
    bos = _qwen_bos(meta, len(tokens))
    return {
        "layers": layers, "width": width, "heads": heads, "kv_heads": kv_heads,
        "eps": eps, "theta": theta, "eos": eos, "bos": bos,
        "ff_width": ff_width, "vocab": len(tokens),
    }


def _np_rmsnorm(np, rows, weight, eps):
    weight = _as_f32(np, weight)
    _require_finite(np, rows)
    _require_finite(np, weight)
    # Float32 squares or their sum can overflow for finite activations.
    # Accumulate in float64 without materializing a matrix of squared values;
    # keep the division wide enough for a very small positive epsilon too.
    squared_sum = np.einsum("...i,...i->...", rows, rows, dtype=np.float64)
    scale = np.sqrt(squared_sum / rows.shape[-1] + eps)
    _require_finite(np, scale)
    if np.any(scale <= 0):
        raise ValueError("invalid shard normalization scale")
    normalized = (rows / scale[..., None]).astype(rows.dtype, copy=False)
    result = normalized * weight
    _require_finite(np, result)
    return result


def _matrix(np, weight, inn, out):
    shape = tuple(weight.shape)
    if shape == (out, inn):
        return weight
    if shape == (inn, out):
        return weight.T
    raise ValueError("unexpected weight shape")


def _packed_ranges(weight, inn, out):
    if tuple(weight.shape) != (out, inn) or inn <= 0 or out <= 0:
        raise ValueError("unexpected packed weight shape")
    block, _size = _QUANT_LAYOUT[weight.kind]
    if inn % block or inn * 4 > PACKED_TILE_BYTES:
        raise ValueError("invalid packed matrix width")
    tile = min(2048, PACKED_TILE_BYTES // (inn * 4))
    return ((start, min(out, start + tile)) for start in range(0, out, tile))


def _np_linear(np, rows, weight, bias=None, out_features=None):
    inn = rows.shape[-1]
    out = int(out_features or (weight.shape[0] if weight.shape[-1] == inn else weight.shape[-1]))
    if isinstance(weight, PackedTensor):
        ranges = _packed_ranges(weight, inn, out)
        result = np.empty((rows.shape[0], out), dtype=np.result_type(rows.dtype, np.float32))
        for start, end in ranges:
            result[:, start:end] = rows @ weight.rows(start, end).T
    else:
        aligned = _matrix(np, weight, inn, out)
        result = rows @ aligned.T
    if bias is not None:
        result = result + _as_f32(np, bias)
    return result


def _rope(np, vectors, heads, pos0, theta):
    seq, width = vectors.shape
    dim = width // heads
    half = dim // 2
    shaped = vectors.reshape(seq, heads, dim)
    freqs = 1.0 / (theta ** (np.arange(0, half, dtype=np.float32) / half))
    positions = np.arange(pos0, pos0 + seq, dtype=np.float32)[:, None]
    angles = positions * freqs[None, :]
    cos = np.cos(angles)[:, None, :]
    sin = np.sin(angles)[:, None, :]
    left, right = shaped[..., :half], shaped[..., half:]
    rotated = np.concatenate([left * cos - right * sin, right * cos + left * sin], axis=-1)
    return rotated.reshape(seq, width)


def _qwen_block(np, rows, tensors, layer, spec, cache):
    width = spec["width"]
    heads = spec["heads"]
    kv_heads = spec["kv_heads"]
    dim = width // heads
    prefix = f"blk.{layer}."
    hidden = _np_rmsnorm(np, rows, tensors[prefix + "attn_norm.weight"], spec["eps"])
    kv_width = kv_heads * dim
    q = _np_linear(
        np,
        hidden,
        tensors[prefix + "attn_q.weight"],
        tensors.get(prefix + "attn_q.bias"),
        width,
    )
    k = _np_linear(
        np,
        hidden,
        tensors[prefix + "attn_k.weight"],
        tensors.get(prefix + "attn_k.bias"),
        kv_width,
    )
    v = _np_linear(
        np,
        hidden,
        tensors[prefix + "attn_v.weight"],
        tensors.get(prefix + "attn_v.bias"),
        kv_width,
    )
    pos0 = int(cache.get("pos") or 0)
    q = _rope(np, q, heads, pos0, spec["theta"])
    k = _rope(np, k, kv_heads, pos0, spec["theta"])
    # Do not keep invalid projected values in the run-local KV cache.
    _require_finite(np, q)
    _require_finite(np, k)
    _require_finite(np, v)
    cache.setdefault("k", []).append(k)
    cache.setdefault("v", []).append(v)
    cache["pos"] = pos0 + rows.shape[0]
    keys = np.concatenate(cache["k"], axis=0)
    vals = np.concatenate(cache["v"], axis=0)
    repeat = heads // kv_heads
    attended = np.zeros((rows.shape[0], width), dtype=np.float32)
    for head in range(heads):
        kv = head // repeat
        qh = q[:, head * dim : (head + 1) * dim]
        kh = keys[:, kv * dim : (kv + 1) * dim]
        vh = vals[:, kv * dim : (kv + 1) * dim]
        scores = (qh @ kh.T) / math.sqrt(dim)
        # Reject invalid raw scores before the causal mask can hide them.
        _require_finite(np, scores)
        visible = keys.shape[0] - rows.shape[0]
        for i in range(rows.shape[0]):
            # A finite sentinel can outrank very negative visible scores.
            # Every row has at least its own token visible, so softmax
            # assigns exactly zero probability to future positions.
            scores[i, visible + i + 1 :] = -np.inf
        weights = np.exp(scores - scores.max(axis=-1, keepdims=True))
        weights = weights / weights.sum(axis=-1, keepdims=True)
        attended[:, head * dim : (head + 1) * dim] = weights @ vh
    projected = _np_linear(np, attended, tensors[prefix + "attn_output.weight"], out_features=width)
    residual = rows + projected
    ff = _np_rmsnorm(np, residual, tensors[prefix + "ffn_norm.weight"], spec["eps"])
    gate_w = tensors[prefix + "ffn_gate.weight"]
    hidden_ff = gate_w.shape[0] if gate_w.shape[-1] == width else gate_w.shape[-1]
    gate = _np_linear(np, ff, gate_w, out_features=hidden_ff)
    up = _np_linear(np, ff, tensors[prefix + "ffn_up.weight"], out_features=hidden_ff)
    activated = (gate / (1.0 + np.exp(-gate))) * up
    down = _np_linear(np, activated, tensors[prefix + "ffn_down.weight"], out_features=width)
    return residual + down


def _bytes_to_unicode():
    visible = list(range(ord("!"), ord("~") + 1))
    visible += list(range(ord("¡"), ord("¬") + 1))
    visible += list(range(ord("®"), ord("ÿ") + 1))
    chars = visible[:]
    extra = 0
    for byte in range(256):
        if byte not in visible:
            visible.append(byte)
            chars.append(256 + extra)
            extra += 1
    return dict(zip(visible, [chr(code) for code in chars]))


BYTE_ENCODER = _bytes_to_unicode()
BYTE_DECODER = {char: byte for byte, char in BYTE_ENCODER.items()}


def _bpe(piece, ranks):
    parts = list(piece)
    n = len(parts)
    if n < 2:
        return parts
    # Keep the original left-to-right positions as tie breakers. Updating
    # only neighbors of a merge avoids rescanning every remaining symbol.
    previous = list(range(-1, n - 1))
    following = list(range(1, n + 1))
    revisions = [0] * n
    candidates = []

    def queue(left):
        if left < 0:
            return
        right = following[left]
        if right >= n:
            return
        rank = ranks.get((parts[left], parts[right]))
        if rank is not None:
            heapq.heappush(candidates, (rank, left, right, revisions[left], revisions[right]))

    for left in range(n - 1):
        queue(left)

    while candidates:
        _, left, right, left_revision, right_revision = heapq.heappop(candidates)
        # A previous merge may have removed or changed either symbol.
        if (
            not parts[left] or not parts[right] or following[left] != right
            or revisions[left] != left_revision or revisions[right] != right_revision
        ):
            continue
        parts[left] += parts[right]
        parts[right] = ""
        revisions[left] += 1
        following[left] = following[right]
        if following[left] < n:
            previous[following[left]] = left
        queue(previous[left])
        queue(left)

    return [part for part in parts if part]


def _qwen_pieces(text):
    """Split ordinary text by the Qwen2.5 pre-tokenizer's ordered rules.

    The upstream pattern uses Unicode Letter/Number/White_Space properties
    which the Python standard-library regex engine does not expose.
    This scanner implements those boundaries without an agent dependency.
    """
    categories = [unicodedata.category(char) for char in text]
    letters = [category.startswith("L") for category in categories]
    numbers = [category.startswith("N") for category in categories]
    spaces = [
        category in ("Zs", "Zl", "Zp") or char in "\t\n\v\f\r\x85"
        for char, category in zip(text, categories)
    ]
    n = len(text)
    pos = 0

    def punctuation(index):
        return not (spaces[index] or letters[index] or numbers[index])

    while pos < n:
        start = pos
        # Case-insensitive apostrophe contractions have first priority.
        if text[pos] == "'":
            for suffix in ("s", "t", "re", "ve", "m", "ll", "d"):
                end = pos + 1 + len(suffix)
                if text[pos + 1:end].casefold() == suffix:
                    pos = end
                    break
            if pos != start:
                yield text[start:pos]
                continue
        # A letter run may carry exactly one non-letter/non-number prefix,
        # except for a CR or LF. Numbers always occupy individual pieces.
        if letters[pos] or (
            not numbers[pos] and text[pos] not in "\r\n"
            and pos + 1 < n and letters[pos + 1]
        ):
            if not letters[pos]:
                pos += 1
            while pos < n and letters[pos]:
                pos += 1
        elif numbers[pos]:
            pos += 1
        # A punctuation/symbol run may carry one ASCII space and trailing
        # CR/LF characters.
        elif punctuation(pos) or (
            text[pos] == " " and pos + 1 < n and punctuation(pos + 1)
        ):
            if text[pos] == " ":
                pos += 1
            while pos < n and punctuation(pos):
                pos += 1
            while pos < n and text[pos] in "\r\n":
                pos += 1
        else:
            # Whitespace containing CR/LF ends at the last such character.
            # Otherwise preserve a final space for the next piece when a
            # non-space follows, just like the upstream negative lookahead.
            last_newline = -1
            while pos < n and spaces[pos]:
                if text[pos] in "\r\n":
                    last_newline = pos
                pos += 1
            if last_newline >= start:
                pos = last_newline + 1
            elif pos < n and pos - start > 1:
                pos -= 1
        yield text[start:pos]


def _tokenize(meta, prompt):
    index, ranks = _qwen_tokenizer_tables(meta)
    tokens = meta["tokenizer.ggml.tokens"]
    pieces = _qwen_pieces(prompt or " ")
    ids = []
    bos = _qwen_bos(meta, len(tokens))
    if bos >= 0:
        ids.append(bos)
    for piece in pieces:
        encoded = "".join(BYTE_ENCODER[byte] for byte in piece.encode("utf-8"))
        for token in _bpe(encoded, ranks):
            # Byte-level BPE must represent every input piece. Substituting
            # an unknown token (or arbitrary ID zero) changes the user's input.
            if token not in index:
                raise ValueError("unrepresentable shard prompt token")
            ids.append(index[token])
            # Do not silently run inference on only the first 128 tokens.
            # The existing relay row bound includes any configured BOS.
            if len(ids) > MAX_PREFILL_ROWS:
                raise ValueError("shard prompt exceeds prefill token limit")
    if not ids:
        raise ValueError("empty shard prompt token sequence")
    return ids


def _qwen_is_eog(meta, token):
    """Recognize the configured EOS and Qwen2.5's two EOG vocabulary entries."""
    tokens = meta.get("tokenizer.ggml.tokens") or []
    if type(token) is not int or not 0 <= token < len(tokens):
        raise ValueError("invalid generated token")
    # Both supported Qwen2.5 Instruct sizes stop on im_end and endoftext.
    # GGUF provides a single EOS ID; llama.cpp also recognizes these exact
    # vocabulary entries. Never search decoded output or user prompt text.
    return token == meta.get("tokenizer.ggml.eos_token_id") or tokens[token] in (
        "<|im_end|>", "<|endoftext|>",
    )


def _detokenize(meta, token, state, *, done):
    """Append a byte-BPE token, keeping an incomplete UTF-8 suffix run-local."""
    tokens = meta.get("tokenizer.ggml.tokens") or []
    eog = _qwen_is_eog(meta, token)
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    decoder.setstate((state.get("pending_utf8", b""), 0))
    if eog:
        # EOG is a control token, not part of the answer.
        piece = decoder.decode(b"", final=True)
    else:
        raw = str(tokens[token])
        try:
            encoded = bytes(BYTE_DECODER[char] for char in raw)
        except KeyError:
            # Preserve the existing literal fallback, but do not join a
            # pending byte prefix across a non-byte token.
            piece = decoder.decode(b"", final=True) + raw.replace("Ġ", " ").replace("▁", " ")
        else:
            piece = decoder.decode(encoded, final=done)
    state["pending_utf8"] = decoder.getstate()[0]
    state["text"] = state.get("text", "") + piece
    return state["text"]


def _validate_qwen_tensors(tensors, spec, start, end):
    """Check assigned tensors without unpacking quantized matrices.

    GGUF dimensions are reversed by the reader into (out, in) matrices.
    Require that layout explicitly: a transposed square matrix is otherwise
    indistinguishable by shape. Biases and a tied output head may be absent.
    """
    width = spec["width"]
    kv_width = spec["kv_heads"] * (width // spec["heads"])
    ff = spec["ff_width"]
    vocab = spec["vocab"]

    def check(name, shape, optional=False):
        if name not in tensors:
            if optional:
                return
            raise ValueError(f"missing shard tensor: {name}")
        if tuple(tensors[name].shape) != shape:
            raise ValueError(f"invalid shard tensor shape: {name}")

    if start == 0 or end == spec["layers"]:
        check("token_embd.weight", (vocab, width))
    if end == spec["layers"]:
        check("output_norm.weight", (width,))
        check("output.weight", (vocab, width), optional=True)
    for layer in range(start, end):
        prefix = f"blk.{layer}."
        for name in ("attn_norm.weight", "ffn_norm.weight"):
            check(prefix + name, (width,))
        for name, out_size in (("attn_q", width), ("attn_k", kv_width), ("attn_v", kv_width)):
            check(prefix + name + ".weight", (out_size, width))
            check(prefix + name + ".bias", (out_size,), optional=True)
        check(prefix + "attn_output.weight", (width, width))
        check(prefix + "ffn_gate.weight", (ff, width))
        check(prefix + "ffn_up.weight", (ff, width))
        check(prefix + "ffn_down.weight", (width, ff))


def _load_qwen(model, layer_start=0, layer_end=None, *, path=None):
    path = path if path is not None else find_gguf(model)
    if path is None:
        raise ValueError("model weights missing")
    meta, _unused = _read_gguf(path, keep=lambda _name: False)
    spec = _qwen_spec(meta, model)
    end = spec["layers"] if layer_end is None else layer_end
    start = layer_start
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= spec["layers"]:
        raise ValueError("invalid shard layer range for model")
    _meta, tensors = _read_gguf(
        path,
        keep=lambda name: _needed_tensor(name, start, end, spec["layers"]),
    )
    _validate_qwen_tensors(tensors, spec, start, end)
    return meta, tensors, spec


# The provider worker is serialized. Retain at most one packed range,
# never multiple assignments from earlier runs. KV state is independent.
QWEN_CACHE: dict[tuple, tuple] = {}


def _discard_unused_weights():
    live = set()
    for state in RUNS.values():
        binding = state.get("model_binding")
        if binding and not state.get("done") and state["next_step"] < state["limit"]:
            model, start, end, _digest, identity = binding
            live.add((model, start, end, identity))
    for key in list(QWEN_CACHE):
        if key not in live:
            QWEN_CACHE.pop(key, None)


def _qwen_state(model, layer_start=0, layer_end=None, *, path, identity):
    key = (model, int(layer_start), None if layer_end is None else int(layer_end), identity)
    cached = QWEN_CACHE.get(key)
    if cached is None:
        # Evict before allocating another range (also on a failed load).
        QWEN_CACHE.clear()
        cached = _load_qwen(model, layer_start, layer_end, path=path)
        if _file_identity(path) != identity:
            raise ValueError("shard weights changed during load")
        QWEN_CACHE[key] = cached
    return cached


def _embed_rows(np, embed, tokens, width, vocab):
    ids = [_checked_token_id(token, vocab) for token in tokens]
    if isinstance(embed, PackedTensor):
        if embed.shape[-1] == width:
            return np.stack([embed.rows(token, token + 1)[0] for token in ids], axis=0)
        table = embed.dequant()
        if table.shape[0] == width:
            table = table.T
        return table[np.asarray(ids, dtype=np.int32)]
    table = embed
    if table.shape[-1] != width and table.shape[0] == width:
        table = table.T
    return table[np.asarray(ids, dtype=np.int32)]


def _require_finite(np, values):
    if not np.isfinite(values).all():
        raise ValueError("nonfinite shard computation")


def _next_token(np, hidden, head, width):
    _require_finite(np, hidden)
    vector = hidden[-1]
    if isinstance(head, PackedTensor):
        best = 0
        best_score = None
        vocab = int(head.shape[0])
        for start, end in _packed_ranges(head, width, vocab):
            scores = head.rows(start, end) @ vector
            _require_finite(np, scores)
            local = int(np.argmax(scores))
            score = float(scores[local])
            if best_score is None or score > best_score:
                best = start + local
                best_score = score
        return best
    table = _as_f32(np, head)
    if table.shape[-1] != width and table.shape[0] == width:
        table = table.T
    scores = vector @ table.T
    _require_finite(np, scores)
    return int(np.argmax(scores))


def _qwen_generation_done(state, token, meta):
    # Each successful terminal step emits exactly one token, including prefill.
    # The first shard's prompt tokens are not an output budget, and a terminal
    # shard usually has no local tokenizer state at all.
    return _qwen_is_eog(meta, token) or state["next_step"] + 1 >= state["limit"]


def _run_qwen(job, state):
    import numpy as np

    model = job["model"]
    path, identity = verified_blob(model, job.get("model_digest"))
    binding = (model, job["layer_start"], job["layer_end"], job.get("model_digest"), identity)
    if "model_binding" in state and state["model_binding"] != binding:
        raise ValueError("shard model changed during run")
    state["model_binding"] = binding
    meta, tensors, spec = _qwen_state(
        model, job["layer_start"], job["layer_end"], path=path, identity=identity
    )
    start = int(job["layer_start"])
    end = int(job["layer_end"])
    phase = job["phase"]
    if phase == "finish":
        return {"text": "done", "activation": None, "token": None}
    embed = tensors.get("token_embd.weight")
    if (start == 0 or end == spec["layers"]) and embed is None:
        raise ValueError("embeddings missing")
    if start == 0:
        if phase == "prefill":
            tokens = _tokenize(meta, job.get("prompt") or "")
        else:
            tokens = [job.get("token")]
        rows = _embed_rows(np, embed, tokens, spec["width"], spec["vocab"])
    else:
        decoded = decode_activation(job["activation"])
        rows = np.asarray(decoded, dtype=np.float32)
        if rows.shape[1] != spec["width"]:
            raise ValueError("activation width mismatch")
    _require_finite(np, rows)
    caches = state.setdefault("layers", {})
    for layer in range(start, end):
        rows = _qwen_block(np, rows, tensors, layer, spec, caches.setdefault(layer, {}))
        _require_finite(np, rows)
    if end == spec["layers"]:
        hidden = _np_rmsnorm(
            np, rows, tensors["output_norm.weight"], spec["eps"]
        )
        token = _next_token(np, hidden, tensors.get("output.weight", embed), spec["width"])
        done = _qwen_generation_done(state, token, meta)
        text = _detokenize(meta, token, state, done=done)
        return {"text": text, "activation": None, "token": token, "done": done}
    packed = encode_activation(rows.tolist())
    return {"text": "shard", "activation": packed, "token": None}


def run_tiny_full(prompt: str, steps: int = 4) -> str:
    run_id = "full-tiny"
    RUNS.pop(run_id, None)
    result = run_job(
        {
            "ancap": "shard",
            "run": run_id,
            "model": "ancap-tiny",
            "layer_start": 0,
            "layer_end": TINY_LAYERS,
            "phase": "prefill",
            "step": 0,
            "prompt": prompt,
            "max_tokens": steps,
        }
    )
    text = result.get("text") or ""
    token = result.get("token")
    for step in range(1, steps):
        if result.get("done"):
            break
        result = run_job(
            {
                "ancap": "shard",
                "run": run_id,
                "model": "ancap-tiny",
                "layer_start": 0,
                "layer_end": TINY_LAYERS,
                "phase": "decode",
                "step": step,
                "token": token,
                "max_tokens": steps,
            }
        )
        text = result.get("text") or text
        token = result.get("token")
    run_job(
        {
            "ancap": "shard",
            "run": run_id,
            "model": "ancap-tiny",
            "layer_start": 0,
            "layer_end": TINY_LAYERS,
            "phase": "finish",
        }
    )
    return text


def run_job(job: dict) -> dict:
    expire_runs()
    if not isinstance(job, dict) or job.get("ancap") != "shard":
        raise ValueError("invalid shard job")
    run_id = job.get("run")
    model = job.get("model")
    if not isinstance(run_id, str) or not 1 <= len(run_id) <= 128 or not isinstance(model, str):
        raise ValueError("shard job missing run or model")
    start, end = job.get("layer_start"), job.get("layer_end")
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= layer_count(model):
        raise ValueError("invalid shard layer range")
    phase = job.get("phase")
    binding = (model, start, end, job.get("model_digest"))
    state = RUNS.get(run_id)
    if state is not None and state["binding"] != binding:
        raise ValueError("shard run binding changed")
    if phase == "finish":
        RUNS.pop(run_id, None)
        _discard_unused_weights()
        return {"text": "done", "activation": None, "token": None}
    try:
        step = job.get("step")
        limit = job.get("max_tokens")
        if type(limit) is not int or not 1 <= limit <= MAX_SHARD_STEPS or type(step) is not int:
            raise ValueError("invalid shard step limit")
        if phase == "prefill":
            if step != 0 or state is not None:
                raise ValueError("duplicate or invalid shard prefill")
            if len(RUNS) >= MAX_ACTIVE_SHARD_RUNS:
                raise ValueError("shard run capacity exhausted")
            state = {"binding": binding, "limit": limit, "next_step": 0, "last_activity": time.monotonic()}
            RUNS[run_id] = state
        elif phase != "decode" or state is None:
            raise ValueError("shard decode without active prefill")
        if step != state["next_step"] or limit != state["limit"] or step >= limit or state.get("done"):
            raise ValueError("unexpected shard step")
        # Only the first shard of a decode step consumes a token. Reject
        # malformed IDs before loading weights or modifying attention caches;
        # Qwen also checks the actual vocabulary before indexing embeddings.
        if start == 0 and phase == "decode":
            _checked_token_id(job.get("token"), TINY_VOCAB if model == "ancap-tiny" else MAX_QWEN_VOCAB)
        elif job.get("token") is not None:
            raise ValueError("unexpected shard token ID")
        if start > 0:
            rows, _width = activation_shape(job.get("activation"))
            if (phase == "decode" and rows != 1) or rows > MAX_PREFILL_ROWS:
                raise ValueError("invalid shard activation row count")
        if model == "ancap-tiny":
            result = _run_tiny(job, state)
        else:
            if not ready(model):
                raise ValueError("shard runtime unavailable")
            result = _run_qwen(job, state)
        state["next_step"] += 1
        state["last_activity"] = time.monotonic()
        state["done"] = result.get("done") is True
        return result
    except Exception:
        # Never retain partially updated KV state after failed computation.
        RUNS.pop(run_id, None)
        raise
    finally:
        _discard_unused_weights()
