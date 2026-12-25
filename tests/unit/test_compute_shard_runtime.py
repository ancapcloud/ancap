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


def test_manifest_blob_is_checked_and_changed_bytes_rejected(tmp_path, monkeypatch):
    import hashlib
    import json
    import scripts.compute_shard as shard

    monkeypatch.setattr(shard, "_ollama_roots", lambda: [tmp_path])
    monkeypatch.setattr(shard, "numpy_ready", lambda: True)
    monkeypatch.setattr(shard, "VERIFIED_BLOBS", {})
    model = "qwen2.5:3b"
    data = b"synthetic-model-weights"
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    manifest = tmp_path / "manifests/registry.ollama.ai/library/qwen2.5/3b"
    manifest.parent.mkdir(parents=True)
    blob = tmp_path / "blobs" / digest.replace(":", "-")
    blob.parent.mkdir()
    blob.write_bytes(data)
    manifest.write_text(json.dumps({"layers": [{"mediaType": "application/vnd.ollama.image.model", "digest": digest}]}))
    assert shard.shard_digest(model) == digest
    path, identity = shard.verified_blob(model, digest)
    assert path == blob and shard.VERIFIED_BLOBS[identity] == digest
    assert shard.verified_blob(model, digest) == (path, identity)
    with pytest.raises(ValueError, match="identity"):
        shard.verified_blob(model, "sha256:" + "b" * 64)
    blob.write_bytes(b"corrupt-different-weights")
    with pytest.raises(ValueError, match="digest mismatch"):
        shard.verified_blob(model, digest)
    # An arbitrary override or invalid manifest is not a shard identity.
    monkeypatch.setenv("ANCAP_SHARD_GGUF", str(blob))
    manifest.write_text(json.dumps({"layers": [{"mediaType": "application/vnd.ollama.image.model", "digest": "../other"}]}))
    assert shard.shard_digest(model) is None
    with pytest.raises(ValueError, match="identity"):
        shard.verified_blob(model, digest)


def test_qwen_cache_cannot_reuse_previous_file_identity(tmp_path, monkeypatch):
    import scripts.compute_shard as shard

    blob = tmp_path / "weights.gguf"
    blob.write_bytes(b"first")
    monkeypatch.setattr(shard, "QWEN_CACHE", {})
    calls = []

    def load(model, start, end, *, path):
        calls.append(path.read_bytes())
        return calls[-1], {}, {}

    monkeypatch.setattr(shard, "_load_qwen", load)
    old = shard._file_identity(blob)
    assert shard._qwen_state("qwen2.5:3b", 0, 1, path=blob, identity=old)[0] == b"first"
    assert shard._qwen_state("qwen2.5:3b", 0, 1, path=blob, identity=old)[0] == b"first"
    assert calls == [b"first"]
    blob.write_bytes(b"second-version")
    new = shard._file_identity(blob)
    assert new != old
    assert shard._qwen_state("qwen2.5:3b", 0, 1, path=blob, identity=new)[0] == b"second-version"
    assert calls == [b"first", b"second-version"]
    assert len(shard.QWEN_CACHE) == 1
