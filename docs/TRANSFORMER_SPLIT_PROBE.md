# P4 — offline attention-block partition probe

Run from the repository root using Python 3.11+:

```sh
python -m scripts.transformer_split_probe --trials 3
python -m unittest discover -s tests/unit -p test_transformer_split_probe.py -v
```

This experiment adds a stage boundary after the first of two tiny synthetic
transformer-style blocks (single-head causal attention, normalization,
residual connections and feed-forward layers). All weights and the eight input
positions are deterministic synthetic values; there is no trained language
model, tokenizer or autoregressive generation. Each stage constructs only its
own block weights. The coordinator transfers an encoded intermediate tensor
to a second **local subprocess on the same host**, validates its shape and
finite values, and compares all output logits with an in-process reference.
The implemented second worker requires a supplied, well-formed activation;
the deterministic fixture is not a proof of remote computation. A worker exit or timeout returns failure, not a local fallback
labeled as a successful split. Any differing output above 1e-10 is a mismatch.

The probe measures end-to-end cold local execution vs two-process execution,
including process startup and JSON serialization. The numerical output, packet
size, wall-clock time and processed input positions per second are comparable
within this experiment only. Input positions per second is **not** generated
LLM tokens/s. It does not measure GPU memory, network throughput or model
accuracy. The reference is computed separately with the same block functions;
agreement establishes consistency, not independent correctness or remote
attestation. The tests additionally check causal masking, activation dependency,
malformed data, wrong numeric output, and a real second worker exit.

Example cloud CPU run (three trials, 24 Dec 2026): all outputs exactly matched
the in-process reference; activation payload 1,966 bytes; median local ~2.6 ms
versus split ~93 ms including worker startup. Failure injection was rejected.
These results are hardware/process-dependent and are not estimates of remote
LLM performance. This deliberately tiny experiment demonstrates an overhead
rather than a speed-up.

## Next experimental gate

Before claiming any larger-model capability, use the same compatible trained
checkpoint and tokenizer in a controlled single-host reference and a real
two-device partition. Record checkpoint hash, precision, context/batch size,
per-device peak memory, warm and cold latency, prefill/decode throughput,
transfer bytes and fault outcomes. Compare the logits within a documented
tolerance and generated output; validate each stage's memory budget. Use
synthetic/public inputs only and confirm device permissions. No model or
hardware purchase, commercial deployment, user-node registration or billing
is included in this probe. Never send private prompts or activation tensors
to an untrusted peer. A split activation can reveal input information.
