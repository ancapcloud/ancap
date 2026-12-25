"""Shard runtime keeps tokenizer pieces and loads only assigned tensors."""

import struct
from pathlib import Path

import pytest

from scripts.compute_shard import PackedTensor, _needed_tensor, _read_gguf, _tokenize


def _numpy():
    return pytest.importorskip(
        "numpy",
        reason="optional shard-runtime dependency; node agents install numpy",
    )


def _write_gguf(path: Path):
    def gguf_str(text: str) -> bytes:
        raw = text.encode("utf-8")
        return struct.pack("<Q", len(raw)) + raw

    body = bytearray(b"GGUF")
    body += struct.pack("<IQQ", 3, 2, 1)
    body += gguf_str("general.alignment")
    body += struct.pack("<I", 4)
    body += struct.pack("<I", 32)
    for name, offset in (("blk.0.attn_norm.weight", 0), ("blk.1.attn_norm.weight", 32)):
        body += gguf_str(name)
        body += struct.pack("<I", 1)
        body += struct.pack("<Q", 2)
        body += struct.pack("<IQ", 0, offset)
    while len(body) % 32:
        body.append(0)
    body += struct.pack("<ff", 1.0, 2.0)
    body += b"\x00" * 24
    body += struct.pack("<ff", 3.0, 4.0)
    path.write_bytes(body)


def test_needed_tensor_keeps_only_assigned_layers():
    assert _needed_tensor("blk.0.attn_q.weight", 0, 1, 4)
    assert not _needed_tensor("blk.1.attn_q.weight", 0, 1, 4)
    assert _needed_tensor("token_embd.weight", 0, 1, 4)
    assert not _needed_tensor("token_embd.weight", 1, 3, 4)
    assert _needed_tensor("output_norm.weight", 3, 4, 4)


def test_gguf_reader_loads_only_requested_tensors(tmp_path):
    _numpy()
    path = tmp_path / "shard.gguf"
    _write_gguf(path)
    _meta, tensors = _read_gguf(path, keep=lambda name: name.startswith("blk.0."))
    assert list(tensors) == ["blk.0.attn_norm.weight"]
    assert list(tensors["blk.0.attn_norm.weight"]) == [1.0, 2.0]


def test_qwen_tokenizer_uses_byte_pieces():
    meta = {
        "tokenizer.ggml.tokens": ["<unk>", "h", "i", "hi"],
        "tokenizer.ggml.merges": ["h i"],
        "tokenizer.ggml.bos_token_id": -1,
    }
    assert _tokenize(meta, "hi") == [3]


def _pack_q4_0(np, values):
    raw = bytearray()
    for index in range(0, len(values), 32):
        block = np.asarray(values[index : index + 32], dtype=np.float32)
        scale = float(np.max(np.abs(block)) / 7.0) or 1.0
        quantized = np.clip(np.round(block / scale), -8, 7).astype(np.int8)
        packed = ((quantized[:16] + 8) & 0x0F) | (((quantized[16:] + 8) & 0x0F) << 4)
        raw += np.float16(scale).tobytes()
        raw += packed.astype(np.uint8).tobytes()
    return bytes(raw)


def test_packed_q4_rows_match_full_dequant():
    np = _numpy()
    values = [((i % 15) - 7) * 0.25 for i in range(64)]
    tensor = PackedTensor(_pack_q4_0(np, values), [32, 2], 2)
    full = tensor.dequant()
    assert full.shape == (2, 32)
    assert np.allclose(tensor.rows(0, 1)[0], full[0], atol=0.05)
    assert np.allclose(tensor.rows(1, 2)[0], full[1], atol=0.05)
    assert len(tensor.raw) < full.nbytes
