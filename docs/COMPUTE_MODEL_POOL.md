# Shared node model pool

ANCAP chat and model runs use joined consented nodes as one system.

If one node can host the model, the coordinator picks the host with the
lower ping. Routing, marketplace match, and listing order keep that ping
preference.

If no single node has enough measured resources, the coordinator assigns
contiguous layer shards of that same model to consented nodes that report
the model and a shard runtime. Membership prefers lower ping. Combined
capacity is the sum of measured spare RAM after each owner's RAM ceiling.
Missing measurements count as zero. The pool is used only when that
measured sum meets the model RAM need and the assigned layers fit each
node. Capacity is not invented.

Each shard node runs only its layers and keeps a run-local KV cache. The
coordinator relays activations. The last shard returns the next token.
Nodes talk only to ANCAP. A missing hop or a bad activation fails closed.
Chat can still fall back to the free path.

This is layer distribution of one model. It is not a prompt split and not
a claim that every GPU already holds a tensor slice.

Consent, pause, ceiling, and the health reserve stay in place. Public chat
stays free. `1 EUR = 100 ACP`.

A node that did not consent, is paused, silent, missing measurements, or
missing the shard runtime does not join the pool.
