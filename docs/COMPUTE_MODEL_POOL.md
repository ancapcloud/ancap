# Shared node model pool

ANCAP chat and model runs use joined consented nodes as one system.

If one node can host the model, the coordinator still spreads later work by
even load. Ping is not a preference. Latency between nodes is acceptable.

If no single node has enough measured resources, the coordinator pools
consented nodes that report the same model. Combined capacity is the sum of
measured spare RAM after each owner's RAM ceiling. Missing measurements count
as zero. The pool is used only when that measured sum meets the model RAM
need. Capacity is not invented.

The prompt is split into even shares. Each pool node runs its share. The
coordinator joins one answer. Nodes talk only to ANCAP.

Consent, pause, ceiling, and the health reserve stay in place. Public chat
stays free. `1 EUR = 100 ACP`.

A node that did not consent, is paused, silent, or missing measurements does
not join the pool.
