"""Shard runtime keeps tokenizer pieces and loads only assigned tensors."""

import builtins
import math
import os
import struct
from types import SimpleNamespace
from pathlib import Path

import pytest

import scripts.compute_shard as shard
from scripts import compute_shard_probe


def _numpy():
    if os.environ.get("ANCAP_REQUIRE_SHARD_NUMPY") == "1":
        import numpy

        return numpy
    return pytest.importorskip(
        "numpy",
        reason="optional shard-runtime dependency; node agents install numpy",
    )


def test_required_numpy_cannot_silently_skip(monkeypatch):
    monkeypatch.setenv("ANCAP_REQUIRE_SHARD_NUMPY", "1")
    original_import = builtins.__import__

    def missing_numpy(name, *args, **kwargs):
        if name == "numpy":
            raise ModuleNotFoundError("test missing numpy")
        return original_import(name, *args, **kwargs)

    def unexpected_skip(*args, **kwargs):
        raise AssertionError("Required numerical tests may not skip")

    monkeypatch.setattr(builtins, "__import__", missing_numpy)
    monkeypatch.setattr(pytest, "importorskip", unexpected_skip)
    with pytest.raises(ModuleNotFoundError, match="test missing numpy"):
        _numpy()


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
    assert shard._needed_tensor("blk.0.attn_q.weight", 0, 1, 4)
    assert not shard._needed_tensor("blk.1.attn_q.weight", 0, 1, 4)
    assert shard._needed_tensor("token_embd.weight", 0, 1, 4)
    assert not shard._needed_tensor("token_embd.weight", 1, 3, 4)
    assert shard._needed_tensor("output_norm.weight", 3, 4, 4)


def test_gguf_reader_loads_only_requested_tensors(tmp_path):
    _numpy()
    path = tmp_path / "shard.gguf"
    _write_gguf(path)
    _meta, tensors = shard._read_gguf(path, keep=lambda name: name.startswith("blk.0."))
    assert list(tensors) == ["blk.0.attn_norm.weight"]
    assert list(tensors["blk.0.attn_norm.weight"]) == [1.0, 2.0]


def test_qwen_tokenizer_uses_byte_pieces():
    meta = {
        "tokenizer.ggml.tokens": ["<unk>", "h", "i", "hi"],
        "tokenizer.ggml.merges": ["h i"],
        "tokenizer.ggml.bos_token_id": -1,
    }
    assert shard._tokenize(meta, "hi") == [3]


def test_qwen_tokenizer_rejects_missing_pieces_and_overlong_prompts():
    meta = {"tokenizer.ggml.tokens": ["a", "b", "ab"],
            "tokenizer.ggml.merges": ["a b"]}
    assert shard._tokenize(meta, "ab") == [2]
    assert shard._tokenize(meta, "a" * 128) == [0] * 128
    with pytest.raises(ValueError, match="prefill token limit"):
        shard._tokenize(meta, "a" * 129)
    # A configured BOS consumes a prefill row, including when its ID is zero.
    bos = {**meta, "tokenizer.ggml.bos_token_id": 0, "tokenizer.ggml.add_bos_token": True}
    assert shard._tokenize(bos, "b" * 127) == [0] + [1] * 127
    with pytest.raises(ValueError, match="prefill token limit"):
        shard._tokenize(bos, "b" * 128)
    for vocabulary in (["a"], ["a", "<unk>"]):
        missing = {"tokenizer.ggml.tokens": vocabulary, "tokenizer.ggml.merges": []}
        for prompt in ("ab", "Ж"):
            with pytest.raises(ValueError, match="unrepresentable shard prompt"):
                shard._tokenize(missing, prompt)
    # A malformed merge referencing an absent vocabulary entry must fail,
    # even when its constituent bytes are present.
    with pytest.raises(ValueError, match="unrepresentable shard prompt"):
        shard._tokenize({**meta, "tokenizer.ggml.tokens": ["a", "b"]}, "ab")


def test_qwen_tokenizer_rejects_ambiguous_vocab_and_merge_metadata():
    valid = {"tokenizer.ggml.tokens": ["a", "b", "ab", "[PAD3]", "<|im_end|>"],
             "tokenizer.ggml.merges": ["a b"], "tokenizer.ggml.eos_token_id": 4}
    assert shard._tokenize(valid, "ab") == [2]
    assert shard._qwen_spec(_qwen_metadata(**valid), "qwen2.5:3b")["vocab"] == 5
    for changes in (
        {"tokenizer.ggml.tokens": ["a", "b", "ab", "a", "<|im_end|>"]},
        {"tokenizer.ggml.tokens": ["a", "b", "ab", 3, "<|im_end|>"]},
        {"tokenizer.ggml.tokens": ["a", "b", "ab", "", "<|im_end|>"]},
        {"tokenizer.ggml.merges": None},
        {"tokenizer.ggml.merges": "a b"},
        {"tokenizer.ggml.merges": ["a b", "a b"]},
        {"tokenizer.ggml.merges": ["ab"]},
        {"tokenizer.ggml.merges": ["a  b"]},
        {"tokenizer.ggml.merges": [" a"]},
        {"tokenizer.ggml.merges": ["a "]},
        {"tokenizer.ggml.merges": [42]},
        {"tokenizer.ggml.merges": ["a b", "x b"]},
        {"tokenizer.ggml.merges": ["a b", "b a"]},
    ):
        invalid = {**valid, **changes}
        # Even an unrelated otherwise representable prompt cannot silently
        # use a partial or ambiguous tokenizer table.
        with pytest.raises(ValueError):
            shard._tokenize(invalid, "a")
        with pytest.raises(ValueError):
            shard._qwen_spec(_qwen_metadata(**invalid), "qwen2.5:3b")
    missing = {**valid}
    del missing["tokenizer.ggml.merges"]
    with pytest.raises(ValueError, match="tokenizer merges"):
        shard._tokenize(missing, "a")


def test_qwen_bad_tokenizer_is_rejected_before_assigned_weights(tmp_path, monkeypatch):
    calls = []
    meta = _qwen_metadata(**{"tokenizer.ggml.tokens": ["a", "b", "a"]})

    def read(_path, keep):
        calls.append(keep("blk.0.attn_q.weight"))
        return meta, {}

    monkeypatch.setattr(shard, "_read_gguf", read)
    with pytest.raises(ValueError, match="duplicate shard tokenizer vocabulary"):
        shard._load_qwen("qwen2.5:3b", 0, 1, path=tmp_path / "bad.gguf")
    assert calls == [False]


def test_qwen_bos_insertion_depends_on_boolean_not_token_id():
    meta = {"tokenizer.ggml.tokens": ["a", "b", "eos"], "tokenizer.ggml.merges": [],
            "tokenizer.ggml.bos_token_id": 0, "tokenizer.ggml.eos_token_id": 2}
    for model, layers in (("qwen2.5:3b", 36), ("qwen2.5:1.5b", 28)):
        for flag, expected in ((None, [1]), (False, [1]), (True, [0, 1])):
            settings = dict(meta)
            if flag is not None:
                settings["tokenizer.ggml.add_bos_token"] = flag
            spec = shard._qwen_spec(_qwen_metadata(**settings, **{"qwen2.block_count": layers}), model)
            assert spec["bos"] == (0 if flag else -1)
            assert shard._tokenize(settings, "b") == expected
        # An available but disabled BOS must not consume one of 128 rows.
        assert shard._tokenize(meta, "b" * 128) == [1] * 128
    for changes in (
        {"tokenizer.ggml.add_bos_token": 1},
        {"tokenizer.ggml.add_bos_token": "false"},
        {"tokenizer.ggml.add_bos_token": None},
        {"tokenizer.ggml.add_bos_token": True, "tokenizer.ggml.bos_token_id": -1},
        {"tokenizer.ggml.add_bos_token": True, "tokenizer.ggml.bos_token_id": 3},
        {"tokenizer.ggml.bos_token_id": True},
    ):
        invalid = {**meta, **changes}
        with pytest.raises(ValueError, match="BOS metadata"):
            shard._qwen_spec(_qwen_metadata(**invalid), "qwen2.5:3b")
        with pytest.raises(ValueError, match="BOS metadata"):
            shard._tokenize(invalid, "b")
    missing = {**meta, "tokenizer.ggml.add_bos_token": True}
    del missing["tokenizer.ggml.bos_token_id"]
    with pytest.raises(ValueError, match="BOS metadata"):
        shard._tokenize(missing, "b")


def test_gguf_boolean_encoding_is_strict():
    key = b"tokenizer.ggml.add_bos_token"
    prefix = b"GGUF" + struct.pack("<IQQ", 3, 0, 1)
    prefix += struct.pack("<Q", len(key)) + key + struct.pack("<I", 7)
    for value in (0, 1, 2, 255):
        blob = prefix + bytes([value])
        blob += bytes(-len(blob) % 32)
        if value in (0, 1):
            meta, tensors = shard._parse_gguf(None, blob)
            assert meta[key.decode()] is bool(value)
            assert tensors == {}
        else:
            with pytest.raises(ValueError, match="invalid GGUF boolean"):
                shard._parse_gguf(None, blob)


def test_gguf_metadata_rejects_impossible_lengths_before_reading_payload():
    def string(raw):
        return struct.pack("<Q", len(raw)) + raw

    def metadata(value):
        return b"GGUF" + struct.pack("<IQQ", 3, 0, 1) + string(b"x") + value

    # An empty array still has to declare a known element type.
    bad = metadata(struct.pack("<IIQ", 9, 99, 0))
    bad += bytes(-len(bad) % 32)
    with pytest.raises(ValueError, match="unknown GGUF array element type"):
        shard._parse_gguf(None, bad)

    # Guard the slice itself, not just the later data-section alignment check.
    class GuardedBytes(bytes):
        def __getitem__(self, index):
            if isinstance(index, slice) and index.stop is not None and index.stop > len(self):
                raise AssertionError("out-of-bounds metadata slice")
            return super().__getitem__(index)

    with pytest.raises(ValueError, match="truncated GGUF string"):
        shard._parse_gguf(None, GuardedBytes(metadata(struct.pack("<IQ", 8, 2**64 - 1))))

    for kind, width in ((0, 1), (7, 1), (8, 8), (9, 12), (12, 8)):
        value = metadata(struct.pack("<IIQ", 9, kind, 2**64 - 1))
        with pytest.raises(ValueError, match="invalid GGUF array length"):
            shard._parse_gguf(None, value + bytes(width))

    for tensors, kv in ((2**64 - 1, 0), (0, 2**64 - 1), (3, 3)):
        with pytest.raises(ValueError, match="invalid GGUF header counts"):
            shard._parse_gguf(None, b"GGUF" + struct.pack("<IQQ", 3, tensors, kv) + bytes(32))

    with pytest.raises(ValueError, match="truncated GGUF header"):
        shard._parse_gguf(None, b"GGUF")
    with pytest.raises(ValueError, match="truncated GGUF metadata"):
        shard._parse_gguf(None, metadata(struct.pack("<I", 12) + b"\x00" * 4))

    nested = metadata(struct.pack("<IIQ", 9, 9, 1) + struct.pack("<IQ", 0, 1) + b"\x2a")
    nested += bytes(-len(nested) % 32)
    assert shard._parse_gguf(None, nested) == ({"x": [[42]]}, {})
    empty = metadata(struct.pack("<IIQ", 9, 8, 0))
    empty += bytes(-len(empty) % 32)
    assert shard._parse_gguf(None, empty) == ({"x": []}, {})
    deep = metadata(struct.pack("<I", 9) + struct.pack("<IQ", 9, 1) * 33 + struct.pack("<IQ", 0, 0))
    deep += bytes(-len(deep) % 32)
    with pytest.raises(ValueError, match="GGUF array nesting limit"):
        shard._parse_gguf(None, deep)


def test_gguf_metadata_preserves_valid_scalars_and_large_string_array():
    def string(raw):
        return struct.pack("<Q", len(raw)) + raw

    fields = [
        (0, "B", 255), (1, "b", -128), (2, "H", 65535), (3, "h", -32768),
        (4, "I", 2**32 - 1), (5, "i", -2**31), (6, "f", 0.125),
        (10, "Q", 2**64 - 1), (11, "q", -2**63), (12, "d", -0.125),
    ]
    n_strings = 151936  # representative Qwen2.5 tokenizer table size
    tokens = [f"токен_{i}" for i in range(n_strings)]
    for version in (2, 3):
        data = bytearray(b"GGUF" + struct.pack("<IQQ", version, 0, len(fields) + 2))
        expected = {}
        for kind, fmt, value in fields:
            key = str(kind)
            data += string(key.encode()) + struct.pack("<I" + fmt, kind, value)
            expected[key] = value
        data += string(b"empty") + struct.pack("<I", 8) + string(b"")
        expected["empty"] = ""
        data += string(b"tokens") + struct.pack("<IIQ", 9, 8, n_strings)
        data += b"".join(string(token.encode("utf-8")) for token in tokens)
        expected["tokens"] = tokens
        data += bytes(-len(data) % 32)
        assert shard._parse_gguf(None, bytes(data)) == (expected, {})


def test_qwen_ordinary_text_pretokenization_boundaries():
    # Expected pieces independently evaluated from the published Qwen2.5
    # Unicode pre-tokenizer expression. No model weights or network needed.
    for prompt, expected in (
        ("abc123def", ["abc", "1", "2", "3", "def"]),
        (" I’M I'M DON'T we'RE", [" I", "’M", " I", "'M", " DON", "'T", " we", "'RE"]),
        ("  Hello\tworld\n  !\r\n\tNext",
         [" ", " Hello", "\tworld", "\n", " ", " !\r\n", "\tNext"]),
        ("привет_мир １２３ Ⅷ½", ["привет", "_мир", " ", "１", "２", "３", " ", "Ⅷ", "½"]),
        ("a\u0301👩‍💻  !!next", ["a", "\u0301👩‍💻", " ", " !!", "next"]),
        ("x\r\n  y", ["x", "\r\n", " ", " y"]),
        ("x  ", ["x", "  "]),
        ("x\x85y", ["x", "\x85y"]),
        ("x\x1cy", ["x", "\x1cy"]),
        ("我爱 AI 42", ["我爱", " AI", " ", "4", "2"]),
        ("it'ſ a\ufeffb  \r  c", ["it", "'ſ", " a", "\ufeffb", "  \r", " ", " c"]),
        ("", []),
    ):
        pieces = list(shard._qwen_pieces(prompt))
        assert pieces == expected
        assert "".join(pieces) == prompt


def test_qwen_bpe_does_not_merge_across_number_or_letter_boundaries():
    # All cross-boundary merges are deliberately present in this synthetic
    # vocabulary. Only the ordinary-letter merge may be applied.
    tokens = ["a", "b", "1", "2", "a1", "12", "2b", "ab"]
    meta = {"tokenizer.ggml.tokens": tokens,
            "tokenizer.ggml.merges": ["a 1", "1 2", "2 b", "a b"]}
    assert shard._tokenize(meta, "a12b") == [0, 2, 3, 1]
    assert shard._tokenize(meta, "ab") == [7]


def test_qwen_bpe_heap_preserves_rank_and_leftmost_tie_order():
    import itertools
    import random

    def reference(piece, ranks):
        parts = list(piece)
        while True:
            candidates = [
                (ranks[pair], i)
                for i, pair in enumerate(zip(parts, parts[1:]))
                if pair in ranks
            ]
            if not candidates:
                return parts
            _, i = min(candidates)
            parts[i:i + 2] = ["".join(parts[i:i + 2])]

    # Include overlapping candidates, ties, stale adjacency and repeated
    # symbols. Some synthetic ranked merges can become available out of order.
    words = ["".join(chars) for count in (1, 2, 3) for chars in itertools.product("ab", repeat=count)]
    pairs = list(itertools.product(words, repeat=2))
    rng = random.Random(2026)
    for _ in range(32):
        ranks = {pair: rng.randrange(20) for pair in rng.sample(pairs, 64)}
        for count in range(7):
            for chars in itertools.product("ab", repeat=count):
                piece = "".join(chars)
                assert shard._bpe(piece, ranks) == reference(piece, ranks)
    assert shard._bpe("aaa", {("a", "a"): 0}) == ["aa", "a"]


def test_qwen_bpe_long_piece_checks_only_linear_number_of_pairs():
    class CountingRanks(dict):
        lookups = 0

        def get(self, pair, default=None):
            self.lookups += 1
            return super().get(pair, default)

    # Qwen carries double-space and larger repeated-space tokens.
    ranks = CountingRanks({("Ġ" * (2**i), "Ġ" * (2**i)): i for i in range(7)})
    piece = "Ġ" * 8000
    expected = ["Ġ" * 128] * 62 + ["Ġ" * 64]
    assert shard._bpe(piece, ranks) == expected
    # Initial adjacent pairs plus at most two new pairs per merge.
    assert ranks.lookups <= 3 * len(piece)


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
    tensor = shard.PackedTensor(_pack_q4_0(np, values), [32, 2], 2)
    full = tensor.dequant()
    assert full.shape == (2, 32)
    assert np.allclose(tensor.rows(0, 1)[0], full[0], atol=0.05)
    assert np.allclose(tensor.rows(1, 2)[0], full[1], atol=0.05)
    assert len(tensor.raw) < full.nbytes


def test_manifest_blob_is_checked_and_changed_bytes_rejected(tmp_path, monkeypatch):
    import hashlib
    import json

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



def _tiny_job(run="r", **changes):
    return {"ancap": "shard", "run": run, "model": "ancap-tiny", "layer_start": 0,
            "layer_end": 2, "phase": "prefill", "step": 0, "max_tokens": 3,
            "prompt": "test", **changes}


def test_shard_run_expiry_capacity_and_unknown_decode(monkeypatch):
    monkeypatch.setattr(shard, "RUNS", {})
    clock = [100.0]
    monkeypatch.setattr(shard.time, "monotonic", lambda: clock[0])
    shard.run_job(_tiny_job("a"))
    shard.run_job(_tiny_job("b"))
    with pytest.raises(ValueError, match="capacity"):
        shard.run_job(_tiny_job("c"))
    assert set(shard.RUNS) == {"a", "b"}
    clock[0] += shard.SHARD_RUN_IDLE_SECONDS - 1
    shard.run_job(_tiny_job("a", phase="decode", step=1, token=1))
    clock[0] += 1
    shard.expire_runs()
    assert set(shard.RUNS) == {"a"}
    with pytest.raises(ValueError, match="without active prefill"):
        shard.run_job(_tiny_job("b", phase="decode", step=1, token=1))
    shard.run_job(_tiny_job("a", phase="finish"))
    assert shard.RUNS == {}
    shard.run_job(_tiny_job("c"))
    clock[0] += shard.SHARD_RUN_IDLE_SECONDS
    shard.expire_runs()
    assert shard.RUNS == {}


def test_shard_rejects_repeated_steps_changed_binding_and_limit(monkeypatch):
    monkeypatch.setattr(shard, "RUNS", {})
    shard.run_job(_tiny_job())
    with pytest.raises(ValueError, match="binding"):
        shard.run_job(_tiny_job(layer_end=3, phase="finish"))
    assert "r" in shard.RUNS
    shard.run_job(_tiny_job(phase="decode", step=1, token=1))
    with pytest.raises(ValueError, match="unexpected shard step"):
        shard.run_job(_tiny_job(phase="decode", step=1, token=1))
    assert shard.RUNS == {}
    for invalid in ({}, {"phase": "decode", "step": 2, "token": 1},
                    {"phase": "decode", "step": 1, "token": 1, "max_tokens": 4}):
        shard.run_job(_tiny_job())
        with pytest.raises(ValueError):
            shard.run_job(_tiny_job(**invalid))
        assert shard.RUNS == {}
    shard.run_job(_tiny_job(max_tokens=1))
    with pytest.raises(ValueError, match="unexpected shard step"):
        shard.run_job(_tiny_job(phase="decode", step=1, token=1, max_tokens=1))
    assert shard.RUNS == {}


def test_shard_releases_failed_partial_cache_and_checks_row_bound(monkeypatch):
    monkeypatch.setattr(shard, "RUNS", {})
    with pytest.raises(ValueError, match="row count"):
        shard.run_job(_tiny_job(layer_start=1, activation=shard.encode_activation([[0.0] * 8] * 129)))
    assert shard.RUNS == {}

    def fail(_job, state):
        state["layers"] = {0: {"k": [1], "v": [2]}}
        raise ValueError("synthetic compute failure")

    monkeypatch.setattr(shard, "_run_tiny", fail)
    with pytest.raises(ValueError, match="synthetic compute failure"):
        shard.run_job(_tiny_job())
    assert shard.RUNS == {}


def test_packed_cache_evicts_before_loading_another_range(tmp_path, monkeypatch):
    blob = tmp_path / "weights.gguf"
    blob.write_bytes(b"mock-model")
    identity = shard._file_identity(blob)
    monkeypatch.setattr(shard, "QWEN_CACHE", {})
    calls = []

    def load(model, start, end, *, path):
        assert path == blob and shard.QWEN_CACHE == {}
        calls.append((model, start, end))
        if end == 4:
            raise ValueError("synthetic load failure")
        return {}, {"range": (start, end)}, {}

    monkeypatch.setattr(shard, "_load_qwen", load)
    first = shard._qwen_state("qwen2.5:3b", 0, 1, path=blob, identity=identity)
    assert shard._qwen_state("qwen2.5:3b", 0, 1, path=blob, identity=identity) is first
    second = shard._qwen_state("qwen2.5:3b", 1, 2, path=blob, identity=identity)
    assert second is not first and len(shard.QWEN_CACHE) == 1
    assert calls == [("qwen2.5:3b", 0, 1), ("qwen2.5:3b", 1, 2)]
    with pytest.raises(ValueError, match="synthetic load failure"):
        shard._qwen_state("qwen2.5:3b", 2, 4, path=blob, identity=identity)
    assert shard.QWEN_CACHE == {}


def test_packed_cache_released_after_finish_expiry_limit_or_failure(tmp_path, monkeypatch):
    blob = tmp_path / "weights.gguf"
    blob.write_bytes(b"mock-model")
    identity = shard._file_identity(blob)
    digest = "sha256:" + "a" * 64
    monkeypatch.setattr(shard, "QWEN_CACHE", {})
    monkeypatch.setattr(shard, "RUNS", {})
    monkeypatch.setattr(shard, "ready", lambda _model: True)
    clock = [100.0]
    monkeypatch.setattr(shard.time, "monotonic", lambda: clock[0])
    loads = []

    def load(model, start, end, *, path):
        assert path == blob
        loads.append((model, start, end))
        return {}, {}, {}

    def synthetic_run(job, state):
        model, start, end = job["model"], job["layer_start"], job["layer_end"]
        state["model_binding"] = (model, start, end, digest, identity)
        shard._qwen_state(model, start, end, path=blob, identity=identity)
        if job.get("fail"):
            raise ValueError("synthetic compute failure")
        return {"activation": shard.encode_activation([[0.0] * 8]), "done": False}

    monkeypatch.setattr(shard, "_load_qwen", load)
    monkeypatch.setattr(shard, "_run_qwen", synthetic_run)

    def job(run, **changes):
        return _tiny_job(run, **{"model": "qwen2.5:3b", "model_digest": digest, **changes})

    shard.run_job(job("a"))
    shard.run_job(job("b"))
    assert len(shard.QWEN_CACHE) == 1 and len(loads) == 1
    shard.run_job(job("a", phase="finish"))
    assert len(shard.QWEN_CACHE) == 1  # b still needs the range
    shard.run_job(job("b", phase="decode", step=1, token=1))
    assert len(loads) == 1
    shard.run_job(job("b", phase="decode", step=2, token=1))
    assert shard.QWEN_CACHE == {}  # no remaining generation step
    shard.run_job(job("b", phase="finish"))
    shard.run_job(job("c"))
    assert len(loads) == 2
    clock[0] += shard.SHARD_RUN_IDLE_SECONDS
    shard.expire_runs()
    assert shard.RUNS == {} and shard.QWEN_CACHE == {}
    with pytest.raises(ValueError, match="synthetic compute failure"):
        shard.run_job(job("d", fail=True))
    assert shard.RUNS == {} and shard.QWEN_CACHE == {}
    shard.run_job(job("e"))
    shard.run_job(job("e", phase="finish"))
    assert shard.RUNS == {} and shard.QWEN_CACHE == {}


def _qwen_metadata(**changes):
    return {
        "general.architecture": "qwen2", "qwen2.block_count": 36,
        "qwen2.embedding_length": 2048, "qwen2.attention.head_count": 16,
        "qwen2.attention.head_count_kv": 2, "qwen2.feed_forward_length": 11008,
        "qwen2.attention.layer_norm_rms_epsilon": 1e-6,
        "qwen2.rope.freq_base": 1_000_000.0, "tokenizer.ggml.tokens": ["a", "b", "eos"],
        "tokenizer.ggml.eos_token_id": 2, "tokenizer.ggml.merges": [], **changes,
    }


def test_qwen_model_metadata_must_match_supported_layer_plan():
    meta = _qwen_metadata()
    spec = shard._qwen_spec(meta, "qwen2.5:3b")
    assert (spec["layers"], spec["width"], spec["heads"], spec["kv_heads"]) == (36, 2048, 16, 2)
    assert spec["bos"] == -1 and spec["eos"] == 2
    smaller = _qwen_metadata(**{"qwen2.block_count": 28, "qwen2.embedding_length": 1536,
                                "qwen2.attention.head_count": 12})
    assert shard._qwen_spec(smaller, "qwen2.5:1.5b")["layers"] == 28
    with pytest.raises(ValueError, match="layer count"):
        shard._qwen_spec(smaller, "qwen2.5:3b")
    with pytest.raises(ValueError, match="architecture"):
        shard._qwen_spec(meta, "unknown:3b")
    for key in ("general.architecture", "qwen2.block_count", "qwen2.embedding_length",
                "qwen2.attention.head_count", "qwen2.attention.head_count_kv", "qwen2.feed_forward_length",
                "qwen2.attention.layer_norm_rms_epsilon", "qwen2.rope.freq_base",
                "tokenizer.ggml.tokens", "tokenizer.ggml.eos_token_id"):
        with pytest.raises(ValueError):
            shard._qwen_spec({k: v for k, v in meta.items() if k != key}, "qwen2.5:3b")


def test_qwen_rejects_bad_geometry_settings_and_token_ids():
    for changes in (
        {"general.architecture": "llama"}, {"qwen2.block_count": "36"},
        {"qwen2.embedding_length": True}, {"qwen2.embedding_length": 8192},
        {"qwen2.feed_forward_length": 0}, {"qwen2.feed_forward_length": 65537},
        {"qwen2.embedding_length": 2047}, {"qwen2.embedding_length": 16},
        {"qwen2.attention.head_count": 0}, {"qwen2.attention.head_count": 3},
        {"qwen2.attention.head_count_kv": 3}, {"qwen2.attention.head_count_kv": 32},
        {"qwen2.rope.freq_base": float("inf")}, {"qwen2.rope.freq_base": -1},
        {"qwen2.attention.layer_norm_rms_epsilon": float("nan")},
        {"tokenizer.ggml.eos_token_id": True}, {"tokenizer.ggml.eos_token_id": 3},
        {"tokenizer.ggml.bos_token_id": -2}, {"tokenizer.ggml.bos_token_id": 3},
        {"tokenizer.ggml.tokens": "not a vocabulary"},
    ):
        with pytest.raises(ValueError):
            shard._qwen_spec(_qwen_metadata(**changes), "qwen2.5:3b")


def test_invalid_metadata_or_range_fails_before_weight_loading(tmp_path, monkeypatch):
    blob = tmp_path / "model.gguf"
    calls = []
    meta = _qwen_metadata(**{"qwen2.block_count": 28})

    def read(path, keep):
        assert path == blob
        calls.append(keep("blk.0.attn_norm.weight"))
        tensors = _qwen_tensor_shapes(meta, 0, 1)
        return meta, {name: tensor for name, tensor in tensors.items() if keep(name)}

    monkeypatch.setattr(shard, "_read_gguf", read)
    with pytest.raises(ValueError, match="layer count"):
        shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)
    assert calls == [False]
    meta = _qwen_metadata()
    for start, end in ((0, 37), (1, 1), (-1, 1), (False, 1)):
        calls.clear()
        with pytest.raises(ValueError, match="layer range"):
            shard._load_qwen("qwen2.5:3b", start, end, path=blob)
        assert calls == [False]
    calls.clear()
    assert shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)[2]["layers"] == 36
    assert calls == [False, True]

def _qwen_tensor_shapes(meta, start, end):
    width = meta["qwen2.embedding_length"]
    kv = width // meta["qwen2.attention.head_count"] * meta["qwen2.attention.head_count_kv"]
    ff = meta["qwen2.feed_forward_length"]
    vocab = len(meta["tokenizer.ggml.tokens"])
    shapes = {}
    if start == 0 or end == meta["qwen2.block_count"]:
        shapes["token_embd.weight"] = (vocab, width)
    if end == meta["qwen2.block_count"]:
        shapes["output_norm.weight"] = (width,)
    for layer in range(start, end):
        prefix = f"blk.{layer}."
        shapes.update({prefix + name: shape for name, shape in {
            "attn_norm.weight": (width,), "ffn_norm.weight": (width,),
            "attn_q.weight": (width, width), "attn_k.weight": (kv, width),
            "attn_v.weight": (kv, width), "attn_output.weight": (width, width),
            "ffn_gate.weight": (ff, width), "ffn_up.weight": (ff, width),
            "ffn_down.weight": (width, ff),
        }.items()})
    return {name: SimpleNamespace(shape=shape) for name, shape in shapes.items()}


def test_qwen_load_rejects_missing_or_misshaped_assigned_tensors(tmp_path, monkeypatch):
    meta = _qwen_metadata()
    blob = tmp_path / "model.gguf"
    original = _qwen_tensor_shapes(meta, 0, 1)
    tensors = dict(original)

    def read(_path, keep):
        return meta, {name: tensor for name, tensor in tensors.items() if keep(name)}

    monkeypatch.setattr(shard, "_read_gguf", read)
    assert shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)[1] == original
    for name in original:
        tensors = dict(original)
        del tensors[name]
        with pytest.raises(ValueError, match="missing shard tensor"):
            shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)
        tensors = dict(original)
        tensors[name] = SimpleNamespace(shape=(1,))
        with pytest.raises(ValueError, match="invalid shard tensor shape"):
            shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)
    tensors = dict(original)
    tensors["blk.0.attn_k.bias"] = SimpleNamespace(shape=(1,))
    with pytest.raises(ValueError, match="invalid shard tensor shape"):
        shard._load_qwen("qwen2.5:3b", 0, 1, path=blob)


def test_qwen_middle_and_terminal_ranges_require_correct_own_weights(tmp_path, monkeypatch):
    meta = _qwen_metadata()
    blob = tmp_path / "model.gguf"
    tensors = _qwen_tensor_shapes(meta, 1, 2)

    def read(_path, keep):
        return meta, {name: tensor for name, tensor in tensors.items() if keep(name)}

    monkeypatch.setattr(shard, "_read_gguf", read)
    assert shard._load_qwen("qwen2.5:3b", 1, 2, path=blob)[1] == tensors
    tensors = _qwen_tensor_shapes(meta, 35, 36)
    assert shard._load_qwen("qwen2.5:3b", 35, 36, path=blob)[1] == tensors
    tensors["output.weight"] = SimpleNamespace(shape=(3, 2048))
    assert "output.weight" in shard._load_qwen("qwen2.5:3b", 35, 36, path=blob)[1]
    tensors["output.weight"] = SimpleNamespace(shape=(4, 2048))
    with pytest.raises(ValueError, match="invalid shard tensor shape"):
        shard._load_qwen("qwen2.5:3b", 35, 36, path=blob)
    del tensors["output.weight"]
    del tensors["output_norm.weight"]
    with pytest.raises(ValueError, match="missing shard tensor"):
        shard._load_qwen("qwen2.5:3b", 35, 36, path=blob)

def _custom_gguf(path, entries, payload, alignment=32, duplicate_alignment=False):
    """Small valid header with caller-controlled tensor descriptors and bytes."""
    def string(value):
        raw = value.encode("utf-8")
        return struct.pack("<Q", len(raw)) + raw

    body = bytearray(b"GGUF")
    body += struct.pack("<IQQ", 3, len(entries), 2 if duplicate_alignment else 1)
    for _ in range(2 if duplicate_alignment else 1):
        body += string("general.alignment") + struct.pack("<II", 4, alignment)
    for name, dims, kind, offset in entries:
        body += string(name) + struct.pack("<I", len(dims))
        body += struct.pack("<" + "Q" * len(dims), *dims)
        body += struct.pack("<IQ", kind, offset)
    while len(body) % 32:
        body.append(0)
    path.write_bytes(body + payload)


def test_gguf_rejects_truncated_or_overlapping_packed_spans_before_copy(tmp_path, monkeypatch):
    # Packed payload validation must run even without optional NumPy.
    path = tmp_path / "weights.gguf"
    calls = []
    original = shard._load_tensor

    def load(*args):
        calls.append(True)
        return original(*args)

    monkeypatch.setattr(shard, "_load_tensor", load)
    entries = [("a", [32, 2], 2, 0), ("b", [32, 2], 2, 64)]
    _custom_gguf(path, entries, bytes(100))
    _, tensors = shard._parse_gguf(None, path.read_bytes())
    assert tensors["a"].shape == (2, 32) and len(tensors["b"].raw) == 36
    calls.clear()
    _custom_gguf(path, entries, bytes(99))
    with pytest.raises(ValueError, match="truncated or overlapping"):
        shard._parse_gguf(None, path.read_bytes())
    assert calls == []
    # The next offset is a boundary even for an unassigned unsupported type.
    _custom_gguf(path, [entries[0], ("b", [32, 2], 99, 32)], bytes(100))
    with pytest.raises(ValueError, match="truncated or overlapping"):
        shard._parse_gguf(None, path.read_bytes(), keep=lambda name: name == "a")
    assert calls == []
    _custom_gguf(path, [entries[0], ("b", [32, 2], 99, 64)], bytes(100))
    _, tensors = shard._parse_gguf(None, path.read_bytes(), keep=lambda name: name == "a")
    assert list(tensors) == ["a"] and len(tensors["a"].raw) == 36


def test_gguf_rejects_ambiguous_names_offsets_and_bad_dimensions(tmp_path):
    path = tmp_path / "weights.gguf"
    first = ("a", [32, 2], 2, 0)
    for entries, error in (
        ([first, ("a", [32, 2], 2, 64)], "duplicate GGUF tensor name"),
        ([first, ("b", [32, 2], 2, 0)], "duplicate GGUF tensor offset"),
        ([first, ("b", [32, 2], 2, 63)], "invalid GGUF tensor offset"),
        ([first, ("b", [32, 2], 2, 128)], "invalid GGUF tensor offset"),
        ([("a", [], 2, 0)], "invalid GGUF tensor rank"),
        ([("a", [32, 0], 2, 0)], "invalid GGUF tensor dimensions"),
        ([("a", [16, 2], 2, 0)], "invalid GGUF quantized row width"),
    ):
        _custom_gguf(path, entries, bytes(128))
        with pytest.raises(ValueError, match=error):
            shard._parse_gguf(None, path.read_bytes())
    _custom_gguf(path, [first], bytes(128), duplicate_alignment=True)
    with pytest.raises(ValueError, match="duplicate GGUF metadata key"):
        shard._parse_gguf(None, path.read_bytes())
    for align in (0, 3, 8192):
        _custom_gguf(path, [first], bytes(128), alignment=align)
        with pytest.raises(ValueError, match="invalid GGUF alignment"):
            shard._parse_gguf(None, path.read_bytes())


def _q6_fixture(seed):
    # Independent scalar packing: arbitrary signed six-bit values and signed
    # per-16 scales, no dependency on the implementation's vector layout.
    quants = [((i * 13 + seed + i // 32) % 64) - 32 for i in range(256)]
    scales = [((i * 3 + seed) % 17) - 8 for i in range(16)]
    factor = 0.25 if seed == 5 else -0.5
    low, high = bytearray(128), bytearray(64)
    for i, quant in enumerate(quants):
        half, within = divmod(i, 128)
        group, lane = divmod(within, 32)
        code = quant + 32
        low[half * 64 + (group % 2) * 32 + lane] |= (code & 15) << (4 * (group // 2))
        high[half * 32 + lane] |= (code >> 4) << (2 * group)
    raw = bytes(low + high) + struct.pack("<16be", *scales, factor)
    return raw, [q * scales[i // 16] * factor for i, q in enumerate(quants)]


def test_q6_k_packed_span_and_row_width(tmp_path):
    path = tmp_path / "weights.gguf"
    payload = _q6_fixture(5)[0] + _q6_fixture(9)[0]
    _custom_gguf(path, [("matrix", [256, 2], 14, 0)], payload)
    _, tensors = shard._parse_gguf(None, path.read_bytes())
    assert tensors["matrix"].shape == (2, 256)
    assert tensors["matrix"].raw == payload
    _custom_gguf(path, [("matrix", [256, 2], 14, 0)], payload[:-1])
    with pytest.raises(ValueError, match="truncated or overlapping"):
        shard._parse_gguf(None, path.read_bytes())
    _custom_gguf(path, [("matrix", [128, 4], 14, 0)], payload)
    with pytest.raises(ValueError, match="invalid GGUF quantized row width"):
        shard._parse_gguf(None, path.read_bytes())


def test_q6_k_dequant_and_independent_row_values():
    np = _numpy()
    a, expected_a = _q6_fixture(5)
    b, expected_b = _q6_fixture(9)
    tensor = shard.PackedTensor(a + b, [256, 2], 14)
    expected = np.asarray([expected_a, expected_b], dtype=np.float32)
    assert np.array_equal(tensor.dequant(), expected)
    assert np.array_equal(tensor.rows(0, 1), expected[:1])
    assert np.array_equal(tensor.rows(1, 2), expected[1:])
    assert np.array_equal(tensor.rows(0, 2), expected)


def test_packed_ranges_respect_float_tile_bound(monkeypatch):
    # No optional NumPy needed: verify exact coverage, limit and rejection.
    monkeypatch.setattr(shard, "PACKED_TILE_BYTES", 256 * 4 * 3)
    weight = shard.PackedTensor(b"", [256, 8], 14)
    assert list(shard._packed_ranges(weight, 256, 8)) == [(0, 3), (3, 6), (6, 8)]
    with pytest.raises(ValueError, match="unexpected packed weight shape"):
        list(shard._packed_ranges(weight, 128, 8))
    with pytest.raises(ValueError, match="invalid packed matrix width"):
        list(shard._packed_ranges(shard.PackedTensor(b"", [128, 8], 14), 128, 8))
    monkeypatch.setattr(shard, "PACKED_TILE_BYTES", 512)
    with pytest.raises(ValueError, match="invalid packed matrix width"):
        list(shard._packed_ranges(weight, 256, 8))


def test_packed_linear_and_head_decode_only_bounded_rows(monkeypatch):
    np = _numpy()
    raw, expected = zip(*[_q6_fixture(seed) for seed in range(5, 10)])
    weight = shard.PackedTensor(b"".join(raw), [256, 5], 14)
    dense = np.asarray(expected, dtype=np.float32)
    rows = (np.arange(512, dtype=np.float32).reshape(2, 256) % 13) / 8
    bias = np.asarray([1, 2, 3, 4, 5], dtype=np.float32)
    monkeypatch.setattr(shard, "PACKED_TILE_BYTES", 256 * 4 * 2)
    calls = []
    actual_rows = shard.PackedTensor.rows

    def track(self, start, end):
        calls.append((start, end))
        return actual_rows(self, start, end)

    def no_full_decode(self):
        raise AssertionError("matrix must not decode in full")

    monkeypatch.setattr(shard.PackedTensor, "rows", track)
    monkeypatch.setattr(shard.PackedTensor, "dequant", no_full_decode)
    result = shard._np_linear(np, rows, weight, bias, 5)
    np.testing.assert_allclose(result, rows @ dense.T + bias, rtol=1e-5, atol=1e-5)
    assert calls == [(0, 2), (2, 4), (4, 5)]
    calls.clear()
    assert shard._next_token(np, rows, weight, 256) == int(np.argmax(dense @ rows[-1]))
    assert calls == [(0, 2), (2, 4), (4, 5)]
    # Invalid row ranges fail instead of slicing or decoding a different range.
    with pytest.raises(ValueError, match="invalid packed row range"):
        weight.rows(-1, 1)
    with pytest.raises(ValueError, match="invalid packed row range"):
        weight.rows(4, 6)


def _q4_k_fixture(seed):
    # Independent scalar encoding of the eight 6-bit scale/minimum values.
    scales = [(i * 19 + seed) % 64 for i in range(8)]
    minima = [(i * 23 + seed * 3) % 64 for i in range(8)]
    d, dmin = (-0.125 if seed % 2 else 0.25), 0.0625
    header = bytearray(12)
    for i in range(4):
        header[i] = scales[i] | ((scales[i + 4] >> 4) << 6)
        header[i + 4] = minima[i] | ((minima[i + 4] >> 4) << 6)
        header[i + 8] = (scales[i + 4] & 15) | ((minima[i + 4] & 15) << 4)
    quants = [(i * 7 + i // 32 + seed) % 16 for i in range(256)]
    packed = bytes(quants[j * 64 + i] | (quants[j * 64 + i + 32] << 4)
                   for j in range(4) for i in range(32))
    expected = [d * scales[i // 32] * q - dmin * minima[i // 32]
                for i, q in enumerate(quants)]
    return struct.pack("<ee", d, dmin) + bytes(header) + packed, expected


def test_q4_k_batch_ranges_are_bounded_and_prevalidated(monkeypatch):
    monkeypatch.setattr(shard, "Q4_K_BATCH_BLOCKS", 2)
    assert list(shard._q4_k_batches(7 + 5 * 144, 7, 4 * 256 + 1)) == [(0, 2), (2, 2), (4, 1)]
    assert list(shard._q4_k_batches(7, 7, 0)) == []
    with pytest.raises(ValueError, match="truncated"):
        shard._q4_k_batches(7 + 5 * 144 - 1, 7, 4 * 256 + 1)
    for offset, count in ((-1, 1), (8, 0), (0, -1)):
        with pytest.raises(ValueError, match="invalid Q4_K range"):
            shard._q4_k_batches(7, offset, count)


def test_q4_k_batched_decode_matches_independent_scalar_values(monkeypatch):
    np = _numpy()
    raw, expected = zip(*[_q4_k_fixture(i) for i in range(5)])
    blob = b"prefix!" + b"".join(raw)
    expected = np.asarray(expected, dtype=np.float32).reshape(-1)
    monkeypatch.setattr(shard, "Q4_K_BATCH_BLOCKS", 2)
    assert np.array_equal(shard._dequant_q4_k(np, blob, 7, len(expected)), expected)
    assert np.array_equal(shard._dequant_q4_k(np, blob, 7, 1025), expected[:1025])
    tensor = shard.PackedTensor(b"".join(raw), [256, 5], 12)
    assert np.array_equal(tensor.rows(1, 5), expected.reshape(5, 256)[1:])
    assert shard._dequant_q4_k(np, b"", 0, 0).size == 0
    with pytest.raises(ValueError, match="truncated"):
        shard._dequant_q4_k(np, blob[:-1], 7, len(expected))


def test_q6_k_batch_ranges_are_bounded_and_prevalidated(monkeypatch):
    monkeypatch.setattr(shard, "Q6_K_BATCH_BLOCKS", 2)
    assert list(shard._q6_k_batches(7 + 5 * 210, 7, 5 * 256)) == [(0, 2), (2, 2), (4, 1)]
    assert list(shard._q6_k_batches(7, 7, 0)) == []
    with pytest.raises(ValueError, match="truncated"):
        shard._q6_k_batches(7 + 5 * 210 - 1, 7, 5 * 256)
    with pytest.raises(ValueError, match="invalid Q6_K block count"):
        shard._q6_k_batches(1000, 0, 257)
    for offset, count in ((-1, 256), (8, 0), (0, -256)):
        with pytest.raises(ValueError, match="invalid Q6_K range"):
            shard._q6_k_batches(7, offset, count)


def test_q6_k_batched_decode_matches_independent_scalar_values(monkeypatch):
    np = _numpy()
    raw, expected = zip(*[_q6_fixture(i) for i in range(5, 10)])
    blob = b"prefix!" + b"".join(raw)
    expected = np.asarray(expected, dtype=np.float32).reshape(-1)
    monkeypatch.setattr(shard, "Q6_K_BATCH_BLOCKS", 2)
    result = shard._dequant_q6_k(np, blob, 7, len(expected))
    assert result.dtype == np.float32
    assert np.array_equal(result, expected)
    tensor = shard.PackedTensor(b"".join(raw), [256, 5], 14)
    assert np.array_equal(tensor.rows(1, 5), expected.reshape(5, 256)[1:])
    assert shard._dequant_q6_k(np, b"", 0, 0).size == 0
    with pytest.raises(ValueError, match="truncated"):
        shard._dequant_q6_k(np, blob[:-1], 7, len(expected))


def _q32_fixture(seed, kind):
    factor = -0.125 if seed % 2 else 0.25
    if kind == 2:
        values = [(i * 11 + seed) % 16 - 8 for i in range(32)]
        packed = bytes((values[i] + 8) | ((values[i + 16] + 8) << 4)
                       for i in range(16))
    else:
        values = [(i * 37 + seed * 17) % 256 - 128 for i in range(32)]
        packed = struct.pack("<32b", *values)
    return struct.pack("<e", factor) + packed, [factor * value for value in values]


def test_q32_batch_ranges_are_bounded_and_prevalidated(monkeypatch):
    monkeypatch.setattr(shard, "Q32_BATCH_BLOCKS", 2)
    for kind, size in ((2, 18), (8, 34)):
        assert list(shard._q32_batches(7 + 5 * size, 7, 129, kind)) == [(0, 2), (2, 2), (4, 1)]
        assert list(shard._q32_batches(7, 7, 0, kind)) == []
        with pytest.raises(ValueError, match="truncated"):
            shard._q32_batches(7 + 5 * size - 1, 7, 129, kind)
        for offset, count in ((-1, 32), (8, 0), (0, -32)):
            with pytest.raises(ValueError, match="invalid Q4_0/Q8_0 range"):
                shard._q32_batches(7, offset, count, kind)
    with pytest.raises(ValueError, match="invalid Q4_0/Q8_0 kind"):
        shard._q32_batches(0, 0, 0, 12)


def test_q32_batched_decode_matches_independent_scalar_values(monkeypatch):
    np = _numpy()
    monkeypatch.setattr(shard, "Q32_BATCH_BLOCKS", 2)
    for kind, decode in ((2, shard._dequant_q4_0), (8, shard._dequant_q8_0)):
        raw, expected = zip(*[_q32_fixture(i, kind) for i in range(5)])
        blob = b"prefix!" + b"".join(raw)
        expected = np.asarray(expected, dtype=np.float32).reshape(-1)
        result = decode(np, blob, 7, len(expected))
        assert result.dtype == np.float32
        assert np.array_equal(result, expected)
        assert np.array_equal(decode(np, blob, 7, 129), expected[:129])
        tensor = shard.PackedTensor(b"".join(raw), [32, 5], kind)
        assert np.array_equal(tensor.rows(1, 5), expected.reshape(5, 32)[1:])
        assert decode(np, b"", 0, 0).size == 0
        with pytest.raises(ValueError, match="truncated"):
            decode(np, blob[:-1], 7, len(expected))


def test_qwen_output_limit_counts_generated_steps_not_prompt_tokens():
    meta = {"tokenizer.ggml.tokens": ["a", "b", "eos"], "tokenizer.ggml.eos_token_id": 2}
    for prompt_tokens in ([], [0] * 128):
        state = {"next_step": 0, "limit": 3, "tokens": prompt_tokens}
        assert not shard._qwen_generation_done(state, 1, meta)
        assert shard._qwen_generation_done(state, 2, meta)
        state["next_step"] = 1
        assert not shard._qwen_generation_done(state, 1, meta)
        state["next_step"] = 2
        assert shard._qwen_generation_done(state, 1, meta)
    assert shard._qwen_generation_done({"next_step": 0, "limit": 1}, 1, meta)


def test_qwen_synthetic_full_and_split_generation_budget(monkeypatch, tmp_path):
    np = _numpy()
    meta = _qwen_metadata(**{
        "qwen2.embedding_length": 4,
        "qwen2.attention.head_count": 2,
        "qwen2.attention.head_count_kv": 1,
        "qwen2.feed_forward_length": 8,
    })
    model = "qwen2.5:3b"
    spec = shard._qwen_spec(meta, model)
    tensors = {}
    for name, info in _qwen_tensor_shapes(meta, 0, 36).items():
        if len(info.shape) == 1:
            tensors[name] = np.ones(info.shape, dtype=np.float32)
        else:
            # Positive, nonzero weights with genuine attention/FFN and KV state.
            values = np.arange(np.prod(info.shape), dtype=np.float32)
            tensors[name] = ((values % 7 + 1) * 0.001).reshape(info.shape)
    tensors["token_embd.weight"] = np.asarray([[1, 2, 3, 4], [2, 3, 4, 5], [1, 1, 1, 1]], dtype=np.float32)
    tensors["output.weight"] = np.asarray([[0, 0, 0, 0], [1, 1, 1, 1], [-1, -1, -1, -1]], dtype=np.float32)
    monkeypatch.setattr(shard, "ready", lambda _model: True)
    monkeypatch.setattr(shard, "verified_blob", lambda *_args: (tmp_path / "synthetic.gguf", ("synthetic",)))
    monkeypatch.setattr(shard, "QWEN_CACHE", {})

    def state(_model, start, end, **_kwargs):
        return meta, {name: value for name, value in tensors.items()
                      if shard._needed_tensor(name, start, end, spec["layers"])}, spec

    monkeypatch.setattr(shard, "_qwen_state", state)

    def generate(ranges, limit, prompt="aaaaaa"):
        stores = [{} for _ in ranges]
        replies = []
        token = None
        for step in range(limit):
            activation = None
            for index, (start, end) in enumerate(ranges):
                monkeypatch.setattr(shard, "RUNS", stores[index])
                result = shard.run_job({
                    "ancap": "shard", "run": "synthetic-qwen", "model": model,
                    "model_digest": "sha256:" + "a" * 64,
                    "layer_start": start, "layer_end": end,
                    "phase": "prefill" if step == 0 else "decode",
                    "step": step, "max_tokens": limit, "prompt": prompt,
                    "token": token if start == 0 and step > 0 else None, "activation": activation,
                })
                activation = result.get("activation")
            token = result["token"]
            replies.append((token, result["text"], result["done"]))
            if result["done"]:
                break
        for index, (start, end) in enumerate(ranges):
            monkeypatch.setattr(shard, "RUNS", stores[index])
            shard.run_job({
                "ancap": "shard", "run": "synthetic-qwen", "model": model,
                "model_digest": "sha256:" + "a" * 64,
                "layer_start": start, "layer_end": end, "phase": "finish",
            })
        assert all(not store for store in stores)
        return replies

    # The first range must reject an ID outside the actual (three-token)
    # vocabulary before NumPy can wrap it or index a nonexistent row.
    first = {"ancap": "shard", "run": "invalid-qwen", "model": model,
             "model_digest": "sha256:" + "a" * 64, "layer_start": 0, "layer_end": 18,
             "phase": "prefill", "step": 0, "max_tokens": 3, "prompt": "aaaa"}
    # Real first-range prefill must receive exactly the configured number
    # of rows, rather than inserting the known BOS ID unconditionally.
    for flag, rows in ((False, 4), (True, 5)):
        meta["tokenizer.ggml.bos_token_id"] = 1
        meta["tokenizer.ggml.add_bos_token"] = flag
        monkeypatch.setattr(shard, "RUNS", {})
        result = shard.run_job(first)
        assert len(shard.decode_activation(result["activation"])) == rows
        shard.run_job({**first, "phase": "finish"})
        assert shard.RUNS == {}
    del meta["tokenizer.ggml.bos_token_id"]
    del meta["tokenizer.ggml.add_bos_token"]
    for invalid_prompt, message in (("x", "unrepresentable shard prompt"), ("a" * 129, "prefill token limit")):
        monkeypatch.setattr(shard, "RUNS", {})
        with pytest.raises(ValueError, match=message):
            shard.run_job({**first, "prompt": invalid_prompt})
        assert shard.RUNS == {}
    for invalid in (-1, True, 1.5, "1", spec["vocab"]):
        monkeypatch.setattr(shard, "RUNS", {})
        shard.run_job(first)
        with pytest.raises(ValueError, match="invalid shard token ID"):
            shard.run_job({**first, "phase": "decode", "step": 1, "token": invalid})
        assert shard.RUNS == {}
    monkeypatch.setattr(shard, "RUNS", {})
    shard.run_job(first)
    valid = shard.run_job({**first, "phase": "decode", "step": 1, "token": spec["vocab"] - 1})
    assert shard.decode_activation(valid["activation"])
    shard.run_job({**first, "phase": "finish"})
    assert shard.RUNS == {}

    expected = [(1, "b", False), (1, "bb", False), (1, "bbb", True)]
    assert generate([(0, 36)], 3) == expected
    assert generate([(0, 18), (18, 36)], 3) == expected
    assert generate([(0, 18), (18, 36)], 1) == [(1, "b", True)]
    # Exercise the actual probe against the synthetic Qwen tensor fixture.
    # This is not a trained GGUF or a device-to-device benchmark.
    monkeypatch.setattr(compute_shard_probe, "PROMPT", "aaaaaa")
    report = compute_shard_probe.compare_layouts(model, "sha256:" + "a" * 64, 18, 3)
    assert report["status"] == "match"
    assert report["full"]["generated_tokens"] == report["split"]["generated_tokens"] == 3
    assert report["split"]["relayed_activation_bytes"] > 0
    # Large finite embeddings must not collapse to zero at RMSNorm. The
    # runtime still selects the same positive head in full and split layouts.
    original_embed = tensors["token_embd.weight"].copy()
    tensors["token_embd.weight"] *= np.float32(1e29)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        assert generate([(0, 36)], 3) == expected
        assert generate([(0, 18), (18, 36)], 3) == expected
    tensors["token_embd.weight"] = original_embed
    tensors["output.weight"][[1, 2]] = tensors["output.weight"][[2, 1]]
    assert generate([(0, 36)], 3) == [(2, "", True)]
    assert generate([(0, 18), (18, 36)], 3) == [(2, "", True)]


    # An invalid terminal score must not become an apparently valid token,
    # even when an earlier valid generation step has populated the KV state.
    terminal = {**first, "run": "nonfinite-qwen", "layer_end": 36}
    monkeypatch.setattr(shard, "RUNS", {})
    tensors["output.weight"][[1, 2]] = tensors["output.weight"][[2, 1]]
    original_head = tensors["output.weight"].copy()
    previous = shard.run_job(terminal)
    tensors["output.weight"][0, 0] = np.nan
    with pytest.raises(ValueError, match="nonfinite shard computation"):
        shard.run_job({**terminal, "phase": "decode", "step": 1, "token": previous["token"]})
    assert shard.RUNS == {}
    tensors["output.weight"] = original_head
    tensors["token_embd.weight"][0, 0] = np.nan
    with pytest.raises(ValueError, match="nonfinite shard computation"):
        shard.run_job(terminal)
    assert shard.RUNS == {}
    tensors["token_embd.weight"][0, 0] = 1
    down = tensors["blk.0.ffn_down.weight"]
    original = down[0, 0]
    down[0, 0] = np.nan
    with pytest.raises(ValueError, match="nonfinite shard computation"):
        shard.run_job(terminal)
    assert shard.RUNS == {}
    down[0, 0] = original

    # Finite projections can overflow the raw attention dot product.
    # A failed prefill must discard its partial KV/weight state.
    q_key, k_key = "blk.0.attn_q.weight", "blk.0.attn_k.weight"
    original_q, original_k = tensors[q_key], tensors[k_key]
    tensors[q_key] = np.full_like(original_q, 1e20)
    tensors[k_key] = np.full_like(original_k, 1e20)
    with np.errstate(over="ignore", invalid="ignore"):
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard.run_job(terminal)
    assert shard.RUNS == {}
    tensors[q_key], tensors[k_key] = original_q, original_k

    # Force byte pieces of a multibyte character through the actual terminal
    # path. The weights/attention are still synthetic; only token IDs are fixed.
    meta["tokenizer.ggml.tokens"] = [
        shard.BYTE_ENCODER[0xD0], shard.BYTE_ENCODER[0x96], "<|im_end|>",
    ]
    for ranges in ([(0, 36)], [(0, 18), (18, 36)]):
        generated = iter([0, 1, 2])
        monkeypatch.setattr(shard, "_next_token", lambda *_args: next(generated))
        assert generate(ranges, 3, prompt="Ж") == [(0, "", False), (1, "Ж", False), (2, "Ж", True)]

    # GGUF may use either Qwen EOG as the configured EOS. Force the other
    # through the real terminal path before the output limit; never render it.
    meta["tokenizer.ggml.tokens"] = ["a", "<|endoftext|>", "<|im_end|>"]
    for eos, alternate in ((1, 2), (2, 1)):
        meta["tokenizer.ggml.eos_token_id"] = eos
        for ranges in ([(0, 36)], [(0, 18), (18, 36)]):
            generated = iter([0, alternate, 0, 0])
            monkeypatch.setattr(shard, "_next_token", lambda *_args: next(generated))
            assert generate(ranges, 4, prompt="a") == [(0, "a", False), (alternate, "a", True)]


def test_qwen_both_eog_ids_stop_and_are_not_rendered():
    # Compact vocabulary with the official Qwen EOG spellings; IDs are
    # intentionally different from the production vocabulary.
    tokens = ["a", "<|endoftext|>", "<|im_end|>", "<|", "endoftext|>", "<|im_start|>",
              shard.BYTE_ENCODER[0xD0], "custom-eos"]
    for eos in (1, 2, 7):
        meta = {"tokenizer.ggml.tokens": tokens, "tokenizer.ggml.eos_token_id": eos}
        state = {"next_step": 0, "limit": 8}
        for token in {1, 2, eos}:
            assert shard._qwen_generation_done(state, token, meta)
            output = {}
            assert shard._detokenize(meta, 0, output, done=False) == "a"
            assert shard._detokenize(meta, token, output, done=True) == "a"
            incomplete = {}
            assert shard._detokenize(meta, 6, incomplete, done=False) == ""
            assert shard._detokenize(meta, token, incomplete, done=True) == "�"
            assert incomplete["pending_utf8"] == b""
        # Text assembled from ordinary vocabulary pieces is not a stop ID.
        output = {}
        for token in (3, 4, 5):
            assert not shard._qwen_generation_done(state, token, meta)
            shard._detokenize(meta, token, output, done=False)
        assert output["text"] == "<|endoftext|><|im_start|>"
        for invalid in (-1, True, 1.5, "1", len(tokens)):
            with pytest.raises(ValueError, match="invalid generated token"):
                shard._qwen_generation_done(state, invalid, meta)
            with pytest.raises(ValueError, match="invalid generated token"):
                shard._detokenize(meta, invalid, {}, done=True)


def test_qwen_detokenize_keeps_utf8_across_token_boundaries_and_omits_eos():
    expected = "Привет 世界 🙂"
    encoded = expected.encode("utf-8")
    # Independent byte values from the expected Unicode string, one per token.
    meta = {"tokenizer.ggml.tokens": [shard.BYTE_ENCODER[b] for b in encoded] + ["<|im_end|>"],
            "tokenizer.ggml.eos_token_id": len(encoded)}
    state = {}
    for i in range(len(encoded)):
        result = shard._detokenize(meta, i, state, done=False)
        assert result == encoded[:i + 1].decode("utf-8", errors="ignore")
        assert len(state["pending_utf8"]) <= 3
    assert shard._detokenize(meta, len(encoded), state, done=True) == expected
    assert state["pending_utf8"] == b""


def test_qwen_detokenize_flushes_only_at_boundaries_and_isolates_runs():
    # 0xD0, 0x96 are the two UTF-8 bytes of Cyrillic Ж.
    meta = {"tokenizer.ggml.tokens": [shard.BYTE_ENCODER[0xD0], shard.BYTE_ENCODER[0x96],
                                     "A", "界", "<|endoftext|>"],
            "tokenizer.ggml.eos_token_id": 4}
    first, second = {}, {}
    assert shard._detokenize(meta, 0, first, done=False) == ""
    assert first["pending_utf8"] == b"\xd0"
    assert shard._detokenize(meta, 2, second, done=False) == "A"
    assert shard._detokenize(meta, 1, first, done=True) == "Ж"
    assert shard._detokenize(meta, 4, second, done=True) == "A"
    assert shard._detokenize(meta, 4, {}, done=True) == ""
    # A true incomplete sequence at EOS or the generation limit is replaced once.
    state = {}
    assert shard._detokenize(meta, 0, state, done=False) == ""
    assert shard._detokenize(meta, 4, state, done=True) == "�"
    assert shard._detokenize(meta, 0, {}, done=True) == "�"
    state = {}
    assert shard._detokenize(meta, 0, state, done=False) == ""
    assert shard._detokenize(meta, 2, state, done=True) == "�A"
    state = {}
    assert shard._detokenize(meta, 0, state, done=False) == ""
    assert shard._detokenize(meta, 3, state, done=False) == "�界"
    assert state["pending_utf8"] == b""
    with pytest.raises(ValueError, match="invalid generated token"):
        shard._detokenize(meta, 5, {}, done=True)


def test_decode_token_ids_are_strict_and_invalid_run_is_released(monkeypatch):
    monkeypatch.setattr(shard, "RUNS", {})
    shard.run_job(_tiny_job("other"))
    for invalid in (-1, True, False, 1.0, "1", None, shard.TINY_VOCAB, 2**40):
        shard.run_job(_tiny_job())
        with pytest.raises(ValueError, match="invalid shard token ID"):
            shard.run_job(_tiny_job(phase="decode", step=1, token=invalid))
        assert set(shard.RUNS) == {"other"}
    shard.run_job(_tiny_job())
    result = shard.run_job(_tiny_job(phase="decode", step=1, token=shard.TINY_VOCAB - 1))
    assert shard.decode_activation(result["activation"])
    shard.run_job(_tiny_job(phase="finish"))
    shard.run_job(_tiny_job("other", phase="finish"))
    assert shard.RUNS == {}


def test_only_first_decode_shard_can_receive_nonnull_token(monkeypatch):
    monkeypatch.setattr(shard, "RUNS", {})
    with pytest.raises(ValueError, match="unexpected shard token ID"):
        shard.run_job(_tiny_job(token=1))
    assert shard.RUNS == {}
    # A later range receives activations only, including during decode.
    job = _tiny_job(layer_start=1, activation=shard.encode_activation([[0.1] * shard.TINY_WIDTH]))
    shard.run_job(job)
    with pytest.raises(ValueError, match="unexpected shard token ID"):
        shard.run_job({**job, "phase": "decode", "step": 1, "token": 1})
    assert shard.RUNS == {}
    shard.run_job(job)
    result = shard.run_job({**job, "phase": "decode", "step": 1, "token": None})
    assert shard.decode_activation(result["activation"])
    shard.run_job({**job, "phase": "finish"})
    assert shard.RUNS == {}


def test_packed_token_selection_checks_every_tile_without_numpy(monkeypatch):
    # Exercise the actual tiled selection loop in the mandatory CI job.
    import math

    class Tile:
        def __init__(self, scores):
            self.scores = scores

        def __matmul__(self, _vector):
            return self.scores

    def finite(values):
        return SimpleNamespace(all=lambda: all(
            math.isfinite(number) for row in values
            for number in (row if isinstance(row, list) else [row])
        ))

    np = SimpleNamespace(isfinite=finite, argmax=lambda scores: max(range(len(scores)), key=scores.__getitem__))
    head = shard.PackedTensor(b"", [32, 4], 2)
    monkeypatch.setattr(shard, "PACKED_TILE_BYTES", 32 * 4 * 2)
    scores = [[1.0, 3.0], [3.0, 2.0]]
    monkeypatch.setattr(shard.PackedTensor, "rows", lambda self, start, end: Tile(scores[start // 2]))
    hidden = [[1.0] * 32]
    assert shard._next_token(np, hidden, head, 32) == 1
    for invalid in (float("nan"), float("inf"), -float("inf")):
        scores[1] = [2.0, invalid]
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._next_token(np, hidden, head, 32)


def test_dense_and_quantized_terminal_scores_reject_nonfinite_values(monkeypatch):
    np = _numpy()
    width = 32
    hidden = np.ones((1, width), dtype=np.float32)
    finite = np.ones((4, width), dtype=np.float32)
    finite[0] = 0
    assert shard._next_token(np, hidden, finite, width) == 1
    monkeypatch.setattr(shard, "PACKED_TILE_BYTES", width * 4 * 2)
    packed_row = struct.pack("<e", 1.0) + bytes([0x99] * 16)
    packed = shard.PackedTensor(packed_row * 4, [width, 4], 2)
    assert shard._next_token(np, hidden, packed, width) == 0
    for invalid in (float("nan"), float("inf"), -float("inf")):
        bad_dense = finite.copy()
        bad_dense[-1, 0] = invalid
        bad_row = struct.pack("<e", invalid) + bytes([0x99] * 16)
        bad_packed = shard.PackedTensor(packed_row * 3 + bad_row, [width, 4], 2)
        for head in (bad_dense, bad_packed):
            with pytest.raises(ValueError, match="nonfinite shard computation"):
                shard._next_token(np, hidden, head, width)
        bad_hidden = hidden.copy()
        bad_hidden[0, 0] = invalid
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._next_token(np, bad_hidden, finite, width)


def test_qwen_rmsnorm_preserves_large_finite_rows_and_tiny_epsilon():
    np = _numpy()
    largest = np.finfo(np.float32).max
    rows = np.array([[largest, -largest, 0, largest / 2],
                     [1e19, -1e19, 1e19, 1e19],
                     [1, -2, 3, -4],
                     [0, 0, 0, 0],
                     [1e-30, -1e-30, 0, 0]], dtype=np.float32)
    weight = np.array([1, 0.5, -2, 3], dtype=np.float32)
    for eps in (1e-6, 1e-100):
        expected = np.array([
            [float(v) / math.sqrt(math.fsum(float(x) ** 2 for x in row) / len(row) + eps)
             * float(w) for v, w in zip(row, weight)]
            for row in rows
        ], dtype=np.float32)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            actual = shard._np_rmsnorm(np, rows, weight, eps)
        assert actual.dtype == np.float32
        np.testing.assert_allclose(actual, expected, rtol=2e-6, atol=0)
        assert np.isfinite(actual).all()
        assert np.any(actual[0] != 0)


def test_qwen_rmsnorm_rejects_nonfinite_input_or_weight():
    np = _numpy()
    rows = np.array([[1, 2]], dtype=np.float32)
    weight = np.ones(2, dtype=np.float32)
    for bad in (np.nan, np.inf, -np.inf):
        damaged = rows.copy()
        damaged[0, 0] = bad
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._np_rmsnorm(np, damaged, weight, 1e-6)
        damaged_weight = weight.copy()
        damaged_weight[0] = bad
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._np_rmsnorm(np, rows, damaged_weight, 1e-6)
    # Finite weights can still overflow the final weighted result.
    oversized = np.array([np.finfo(np.float32).max, 1], dtype=np.float32)
    with np.errstate(over="ignore"):
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._np_rmsnorm(np, np.array([[1, 0]], dtype=np.float32), oversized, 1e-6)


def test_qwen_attention_never_attends_to_future_tokens_below_mask_sentinel():
    np = _numpy()
    spec = {"width": 4, "heads": 2, "kv_heads": 1, "eps": 1e-6, "theta": 10000.0}
    # A finite, large negative first-token attention score (< -1e9)
    # used to lose to the finite causal-mask sentinel for the future token.
    tensors = {
        "blk.0.attn_norm.weight": np.ones(4, dtype=np.float32),
        "blk.0.attn_q.weight": np.array([[1e5, 0, 0, 0], [0, 0, 0, 0],
                                         [1e5, 0, 0, 0], [0, 0, 0, 0]], dtype=np.float32),
        "blk.0.attn_k.weight": np.array([[-1e5, 0, 0, 0], [0, 0, 0, 0]], dtype=np.float32),
        "blk.0.attn_v.weight": np.eye(4, dtype=np.float32)[:2],
        "blk.0.attn_output.weight": np.eye(4, dtype=np.float32),
        "blk.0.ffn_norm.weight": np.ones(4, dtype=np.float32),
        "blk.0.ffn_gate.weight": np.zeros((4, 4), dtype=np.float32),
        "blk.0.ffn_up.weight": np.zeros((4, 4), dtype=np.float32),
        "blk.0.ffn_down.weight": np.zeros((4, 4), dtype=np.float32),
    }
    rows = np.eye(4, dtype=np.float32)[:2]
    batch_cache = {}
    batch = shard._qwen_block(np, rows, tensors, 0, spec, batch_cache)
    # Independent first-token reference: its only visible value has weight 1.
    first_value = float(rows[0, 0]) / math.sqrt(0.25 + spec["eps"])
    np.testing.assert_allclose(batch[0], [1 + first_value, 0, first_value, 0], rtol=2e-6)
    sequential_cache = {}
    sequential = np.concatenate([
        shard._qwen_block(np, row[None, :], tensors, 0, spec, sequential_cache)
        for row in rows
    ], axis=0)
    np.testing.assert_allclose(batch, sequential, rtol=2e-6, atol=1e-6)
    assert batch_cache["pos"] == sequential_cache["pos"] == 2

    # A nonfinite raw score in a masked column must not become a finite
    # apparently valid answer just because the mask overwrites it.
    tensors["blk.0.attn_q.weight"] *= np.float32(1e15)
    tensors["blk.0.attn_k.weight"][:] = [[0, 1e20, 0, 0], [0, 0, 0, 0]]
    with np.errstate(over="ignore", invalid="ignore"):
        with pytest.raises(ValueError, match="nonfinite shard computation"):
            shard._qwen_block(np, rows, tensors, 0, spec, {})
