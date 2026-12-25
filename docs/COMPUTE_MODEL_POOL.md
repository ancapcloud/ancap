# Shared node model pool

ANCAP chat and model runs use joined consented nodes as one system.

If one node can host the model, the coordinator picks the host with the
lower ping. Routing, marketplace match, and listing order keep that ping
preference.

If no single node has enough measured resources, the coordinator pools
consented nodes that report the same model, preferring lower ping when
choosing which nodes join. Combined capacity is the sum of measured spare
RAM after each owner's RAM ceiling. Missing measurements count as zero. The
pool is used only when that measured sum meets the model RAM need. Capacity
is not invented.

The prompt is split into even shares. Each pool node runs its share. The
coordinator joins one answer. Nodes talk only to ANCAP.

Consent, pause, ceiling, and the health reserve stay in place. Public chat
stays free. `1 EUR = 100 ACP`.

A node that did not consent, is paused, silent, or missing measurements does
not join the pool.
