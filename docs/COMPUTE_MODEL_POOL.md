# Shared node model pool

ANCAP chat and model runs use joined consented nodes as one system.

If one node can host the model, the coordinator picks the host with the
lower ping. Routing, marketplace match, and listing order keep that ping
preference. A full CPU host must have the model's estimated RAM need
available after deducting the owner's configured spare-RAM reserve (or
the existing default). A raw free-memory reading alone is insufficient.
The existing GPU admission rule is unchanged; it is not a VRAM sizing
guarantee. Before publishing a listing's direct prompt, the invocation
path checks the exact registered owner/node, current heartbeat, owner
limits, model capability, active node consent and optional reserve
policy. If unavailable, it skips the direct broker wait and uses the
existing consented-pool path; a valid direct response and the existing
failure fallback are unchanged. This preflight is not a reservation and
the worker claim still checks the current state. Optional admission now
requires the target node to be online and consented in the same reserve
snapshot, not merely a sufficient reserve elsewhere. A provider need
not itself have a reserve benchmark; inactive consent (including old
terms), stale or paused nodes cannot claim optional work. Existing
reserve sizing and completed-job settlement are unchanged.

If no single node has enough measured resources, the coordinator assigns
contiguous layer shards of that same model to consented nodes that report
the model, a shard runtime, and the same valid per-model GGUF manifest digest.
Membership prefers lower ping within a compatible group. Nodes with old
agents or missing digest reports cannot join a distributed plan. Both
single-node and sharded plans count only the reported Qwen model whose
slot the current claim API polls (CPU takes precedence when both flags
are reported). A custom model listing alone does not establish a runnable
slot in this Qwen-only pool. Planning and shard dispatch use the same
capability predicate; this does not add multi-model polling or confirm a
live inference. Combined
capacity is the sum of measured spare RAM after each owner's RAM ceiling.
Missing measurements count as zero. The pool is used only when that
measured sum meets the model RAM need and the assigned layers fit each
node. With at most eight candidates, planning checks endpoint pairs
and their embedding allowance separately from interior layers. It keeps an
available ping-ordered plan first; if that ordering cannot fit, a smaller
node can hold interior layers while an endpoint-capable node holds the
terminal layers. Both endpoints must fit, and each contiguous range is
checked against that node's measured spare RAM. Capacity is not invented.
If no compatible digest group has a feasible plan within its first eight
ping-ranked nodes, the coordinator also tries the eight largest measured
spares within each group (then orders those candidates by ping). This does
not increase the eight-shard cap, mix identities, or bypass eligibility.
An existing feasible ping-first plan still takes priority. This improves
estimated placement, not measured inference throughput.

Each shard node runs only its layers and keeps a run-local KV cache. The
node maps the local GGUF and keeps assigned weights packed, so a shard
does not load the full model into RAM. The first and last shards also
keep the packed embeddings. The coordinator relays activations. The last
shard returns the next token. Nodes talk only to ANCAP. A missing hop or
a bad activation fails closed. Before forwarding, the coordinator validates
the bounded base64 float packet, finite values and consistent dimensions
across layers (one row during decoding). A malformed final token reply is
not accepted as generated text, and a failed hop discards partial text.
Updated agents require ordered prefill/decode step numbers and stable run
bindings, allow at most two active local shard runs and 48 generation steps
per run. Qwen stops at EOS or the agreed number of generated tokens,
including the token emitted during prefill; prompt length and the position
of the terminal shard do not change this output budget. The coordinator
requires the terminal node to acknowledge completion on the final
permitted step, even for the older text-only terminal transport. A
nonempty partial answer with `done=false` at that boundary is rejected:
the coordinator cannot assume that the worker finalized its byte suffix.
Intermediate nodes may omit `done` or send null/false, but cannot claim
completion or return exact terminal text alongside activations. The
terminal Qwen shard keeps incomplete UTF-8 bytes across byte-BPE tokens and omits
EOS from cumulative answer text. An actually incomplete suffix at the
end is replaced once, rather than corrupting each partial token. This
does not establish full tokenizer compatibility. Updated agents send a
separate exact terminal-text field: the API and coordinator preserve spaces
and literal answers such as "shard" or "done" without interpreting them as
legacy control markers. Empty or whitespace-only final output remains no
answer; older agents retain the legacy ambiguous text path. Once an exact
prefix arrives (even an empty one), later terminal replies must carry an
exact string starting with that prefix. An unchanged prefix is valid for
pending UTF-8 bytes or a stop token, but rewritten, shortened or missing
exact text fails the run rather than returning a different answer. A run
that starts with legacy replies may establish its first exact prefix later;
legacy text was not an exact prefix. This checks stream consistency, not
truthfulness or completeness beyond the existing transport size limit.
The exact field requires an updated agent and coordinator/API. Updated agents
bound incoming prefill to 128 rows (decode to one). Only the first
decode shard accepts a non-null token ID; it must be an integer within the
supported range before weight access and within the actual Qwen vocabulary
before embedding. Invalid IDs cannot wrap to negative NumPy indices or
silently convert strings, booleans or floats. Qwen rejects nonfinite
embedding/layer outputs, terminal hidden values and every output-logit
tile before selecting a token; invalid scores cannot be turned into an
apparently valid token by argmax. This is a finite-value check, not a
model-accuracy guarantee. Failed
computation discards its KV state; finish releases it and idle provider
polls expire abandoned state after ten minutes without a successful step.
The coordinator sends best-effort finish only to nodes it attempted to
contact for that run, including a hop whose reply timed out. It sends
these requests concurrently and uses a five-second broker exchange
window for finish instead of the normal 50-second inference window
(with bounded Redis cleanup afterward). A lost finish acknowledgement
does not replace a successful answer, and an abandoned node still relies
on the existing idle expiry; this is not a guarantee of prompt cancellation
of computation already running on a node. The provider broker checks the
current request ID and consumes a pending request, or stores its first
answer with the existing expiry, in one Redis operation. A slot reassigned
between the initial lookup and claim cannot expose the old request; a
reply after reassignment or expiry cannot create an orphaned answer. The
reader retains the first answer until atomic cleanup removes its own
payload and answer and releases only its matching slot. Duplicate replies
therefore cannot replace the consumed answer during cleanup. Publishing a
request now creates the slot and its encrypted payload in one Redis
operation, preserving their separate expiry windows and rejecting an
occupied slot. If publication was applied but its response was lost,
the caller attempts matching-job cleanup even without acquisition
confirmation. If cleanup cannot be performed, the existing expiry is
still the fallback. A reply is matched to the original request lease
across the authenticated node's two model slots, even if a later
heartbeat changes its preferred model. Only a lease mismatch permits
checking the other slot; a duplicate reply never does. This
is not an exactly-once execution guarantee, nor does it interrupt a worker
that claimed a request before expiry. The server now authenticates the
request kind together with its encrypted job context. A customer prompt
that resembles shard-control JSON remains an ordinary prompt, and changing
the type label cannot turn it into a control job. Old untyped ordinary
requests can still be claimed, but ambiguous pre-upgrade shard-looking
requests are discarded rather than executed; their existing short-lived
leases expire or are released by the caller. The node-facing API is unchanged.
Before publishing an inference hop and again before dispatching it to a
claiming node, the broker checks the selected model slot and the node's
reported shard capability and exact pinned GGUF digest. A changed or
missing digest or unsupported model is rejected; no prompt or activation
is delivered by that claim. When an authenticated shard is consumed but
rejected at dispatch, the broker attempts to record an encrypted failure
on that exact lease with the existing first-answer and expiry rules. The
waiting coordinator can stop waiting for the rejected hop on its next
poll, instead of waiting for the full exchange timeout. A stale lease
or an existing answer is not overwritten; if the failure cannot be
recorded, the original timeout remains the fallback. Requests that were
never claimed or could not be authenticated retain their existing handling.
Data-free finish can still target the old run
identity after a digest change while the matching shard slot is reported;
the worker checks its existing run binding. This is a check of reported
capability, not attestation or proof of a real model on the device. It
does not enable multi-model polling or guarantee successful cleanup.
The serialized worker retains at most one packed model/range cache,
evicts it before loading a different assignment, and releases it when no
active run needs another step with those exact weights. Interleaved
assignments or fresh runs may therefore reload weights. These are cache
lifetime/count limits, not a byte-accurate bound on peak process memory.
Quantized linear projections and output-token scoring decode contiguous
row tiles of at most 8 MiB of float32 weights instead of unpacking the
entire matrix. Other tensors, activations, BLAS workspace and KV-cache
allocations are not included in this tile limit; latency and total RAM
have not been measured on a trained model. All four supported quantized formats decode in bounded NumPy batches:
Q4_K/Q6_K up to 256 superblocks, Q4_0/Q8_0 up to 2048 blocks (256 KiB
of decoded values per batch). The requested packed span is validated
before allocating output. Synthetic CPU-only comparisons against prior
decoders matched exactly; these are not end-to-end inference benchmarks.
Each trained shard job pins the reported digest. An updated node checks its
local Ollama manifest, hashes the selected GGUF before loading (cached by
stable file identity), and rejects a changed model within a run. Before
loading layer tensors it also checks the actual Qwen2 GGUF architecture,
layer count against the coordinator plan, bounded attention geometry and
required numerical/tokenizer metadata; missing values are not invented.
The loaded assigned layer tensors must have the declared matrix/vector
shapes (including feed-forward width and vocabulary size), without unpacking
quantized matrices for this check. Output normalization is required; the
output head may use the tied embedding weights if absent. The GGUF reader
rejects duplicate metadata/tensor names and invalid tensor offsets; all
selected byte spans must fit between declared boundaries before any weight
bytes are copied. Unassigned tensor payloads are not decoded or fully
validated. Assigned [Q6_K (GGML type 14)](https://github.com/ggml-org/llama.cpp/blob/9835ebd03ce75497e8c6ab04397d1ef4a5c47ebe/ggml/src/ggml-common.h) tensors also retain packed weights
and decode in 256-value blocks or matrix rows. This permits mixed Q4_K/Q6_K
weight files if all other architecture and tensor checks pass; no particular
installed model or multi-device output has been verified. A
matching digest and these structural checks still do not establish numerical
accuracy or real multi-device performance. A local
arbitrary GGUF override is not a distributed identity. These checks are
not remote attestation or proof of a truthful node, model accuracy, or
physical multi-device performance. The first hash of a large file can be
slow; timeout still fails closed. Chat can still fall back to the free path.

This is layer distribution of one model. It is not a prompt split and not
a claim that every GPU already holds a tensor slice.

Consent, pause, ceiling, and the health reserve stay in place. Public chat
stays free. `1 EUR = 100 ACP`.

A node that did not consent, is paused, silent, missing measurements, or
missing the shard runtime does not join the pool.

## Install the updated agent

An already connected computer keeps the previous agent until the owner
re-runs the personal install command from `/computer-help` or
`/connect-earn`. The command replaces the client files, installs numpy,
turns on local model sharing in the existing node env, and restarts the
agent. The node token stays only on that computer.

Each shard node must already have the same Ollama model on disk. The node
loads only the layers it was assigned. If one shard drops, the coordinator
does not invent an answer. It may retry once on the remaining consented
nodes. If that retry cannot finish, chat uses the free path.

Public chat stays free. `1 EUR = 100 ACP`.


## Offline comparison of the actual shard runtime

Run from the repository root using the existing node Python environment:

```sh
python -m scripts.compute_shard_probe
python -m scripts.compute_shard_probe --model qwen2.5:1.5b --allow-trained --max-tokens 4
```

The first command is a tiny synthetic smoke test. The second explicitly
loads an **already installed** matching Ollama GGUF on the local machine;
it never starts Ollama or ANCAP Node, downloads anything, contacts a
provider, or submits an order. It requires NumPy and psutil, and rejects
missing model files or measured available RAM below twice the blob size
plus 1 GiB. This is a conservative preflight screen, not a guarantee of
peak memory. Only run the trained option on a machine that can safely
hold the whole model. The same manifest digest and file identity must
remain valid throughout the comparison.

The probe uses a fixed public test prompt, runs the actual shard worker
first with the full layer range and then with two contiguous ranges and
separate KV/weight caches in the same process, and compares every emitted
token, cumulative text and stop flag exactly. It reports hashes instead
of answer text, the number of generated tokens, local first-token time,
elapsed time (including local weight loading, excluding the initial
digest check), relayed activation bytes and first mismatch step.
Exit codes: 0 = identical trace; 1 = mismatch; 2 = unavailable/failed.
The full run precedes the split run, so OS file-cache warmth may differ.

This is a **one-host CPU/NumPy runtime comparison**, not an independent
device test, GPU/VRAM pooling benchmark, proof of model quality or a
comparison against Ollama's implementation. Trained-model results,
separate-device latency, and measured peak memory remain unverified
until those experiments are actually performed.

The Qwen worker accumulates RMS normalization squares in float64, then
returns normalized activations in their original float32 precision. This
prevents overflow of finite float32 squares or sums from silently making
a row zero. Nonfinite normalization input, weights, scale or output fail
the run. Synthetic extreme-value and full/split tests exercise this path;
trained-model precision and performance still require measurement.

Backend CI's database-free `test-unit` job installs the separately
hash-pinned Linux/Python 3.11 NumPy wheel before running unit tests.
Numerical shard tests must import NumPy in this job rather than silently
skip. Other environments may still run structural tests without NumPy.
The test lock is not an API image or node-agent dependency. These are
CPU synthetic regression tests, not evidence of trained-model accuracy,
multiple physical devices or GPU performance.

The Qwen worker rejects nonfinite projected queries, keys and values
and raw attention scores before causal masking. Future prefill positions
use negative infinity, not a finite sentinel that could outrank a valid
very negative score. Synthetic grouped-head tests compare the first
token with an independent visible-value reference and batched prefill
with incremental attention; invalid runs discard partial KV state.
This does not establish trained-model numerical parity.

The Qwen prefill rejects input pieces that its byte-BPE vocabulary cannot
represent instead of substituting an unknown token or ID zero. It also
rejects prompts exceeding the existing 128-token prefill row bound
(including the existing BOS insertion), rather than quietly truncating
the input. The run is discarded on these failures; callers can still use
the existing failure/retry/fallback policy. This is not a new context
window, full Qwen tokenizer compatibility, or a chat-template change.

For Qwen2.5, the BOS token ID alone no longer triggers prefix insertion.
The GGUF `tokenizer.ggml.add_bos_token` boolean enables it explicitly;
absent/false means no prefix, matching the official [1.5B tokenizer
configuration](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/blob/main/tokenizer_config.json)
and [3B tokenizer configuration](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/tokenizer_config.json).
An enabled flag requires a valid ID. The GGUF reader rejects invalid
boolean encodings instead of treating arbitrary nonzero bytes as true
([GGUF format](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md)).
This fixes BOS handling only; it is not full tokenizer or chat-template
compatibility.

Ordinary-text pre-tokenization now uses the Unicode letter, number and
whitespace boundaries published in Qwen2.5's [1.5B tokenizer
metadata](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/blob/main/tokenizer.json)
and [3B tokenizer metadata](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/tokenizer.json).
In particular numbers occupy individual pieces, apostrophe contractions
are case-insensitive, and whitespace/newline and punctuation boundaries
are preserved before byte-BPE. The dependency-free scanner was compared
against an independent Unicode-property regular-expression implementation
on 27,764 representative generated text cases. The Python Unicode data
version may differ from other tokenizer libraries. This does not implement
the upstream NFC normalizer, special-token parsing or chat template, or
establish actual trained-model tokenizer parity.

The word-local byte-BPE merge loop now keeps ranked adjacent candidates
in a heap, invalidating stale entries after a merge. It preserves the
existing lowest-rank, leftmost-tie order; only the two neighboring pairs
need new lookups. The unit test bounds pair lookups to three per input
symbol on an 8,000-symbol repeated-space piece and compares short cases
with an independent scan. A local comparison using published Qwen2.5
1.5B tokenizer ranks also matched the previous loop on 2,500 generated
pieces. This is a tokenizer-stage optimization, not a trained-model
inference benchmark or a change to the 128-token prefill limit.

Qwen2.5 end-of-generation detection now honors the configured GGUF EOS
and the exact vocabulary entries `<|im_end|>` and `<|endoftext|>`.
Both supported Instruct sizes publish these two stop IDs in their
[1.5B generation configuration](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/blob/main/generation_config.json)
and [3B generation configuration](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/generation_config.json).
[llama.cpp](https://github.com/ggml-org/llama.cpp/blob/9835ebd03ce75497e8c6ab04397d1ef4a5c47ebe/src/llama-vocab.cpp)
recognizes those exact vocabulary entries as EOG as well. A generated
stop ID terminates without rendering the control token, including when
a pending UTF-8 suffix must be flushed. Literal marker text assembled
from ordinary tokens does not trigger termination. This is not a general
special-token parser, chat template or proof of trained inference.

The Qwen byte-BPE table is checked before loading assigned weight tensors:
the vocabulary must contain unique nonempty strings, and the explicit
ordered merge table must contain unique pairs of nonempty vocabulary
entries with a vocabulary entry for each concatenated result. Both tables
are bounded by the existing Qwen vocabulary-size limit. The same check
is used when encoding a prompt. Malformed or missing metadata cannot
silently overwrite a token ID or merge rank. Synthetic fixtures may use
an explicit empty merge table. Both official Qwen2.5 tokenizer JSONs were
checked with vocabulary padding reconstructed following the
[llama.cpp converter](https://github.com/ggml-org/llama.cpp/blob/9835ebd03ce75497e8c6ab04397d1ef4a5c47ebe/conversion/base.py):
151,936 entries including 271 padding entries, and 151,387 merges apiece.
This is validation of reconstructed metadata, not of a downloaded GGUF,
a trained checkpoint or comprehensive tokenizer compatibility.

The local GGUF reader rejects impossible header counts, truncated scalar
or string fields, and array counts that cannot fit even their minimum
encoded size before iterating or slicing. Array element types must be
known even for zero elements. The reader permits nested arrays up to
32 levels as a local recursion safeguard; the
[GGUF format](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md)
permits nesting, so this is a runtime limit, not a format requirement.
Tests cover malformed lengths and valid GGUF v2/v3 scalar fields and a
synthetic 151,936-entry string array. This does not impose a total RAM
budget on large otherwise valid files or validate all unassigned tensor
payloads.
