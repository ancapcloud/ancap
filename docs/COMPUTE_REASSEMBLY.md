# Reassembly checks

Stage 9 of the shared ANCAP system.

A failed, silent, offline, or paused node leaves the working graph. Its
unfinished job is assigned again. The graph is rebuilt only from remaining
nodes whose owners still have active consent. The health reserve is filled
first, then Dijkstra chooses paths on the new graph.

When a node returns and consent is active again, its spare capacity can be
used again. If the coordinator host is unavailable, no new work is assigned
until the coordinator is restored. Reassembly does not copy the agent, hide,
infect, or scan other computers, and it does not search other machines.

The owner dashboard shows that a node dropped or is paused, and that the
system continues on the remaining nodes.

## API

- `GET /v1/compute/reassembly` — owner view of drop, pause, remaining nodes
- `GET /v1/compute/nodes` — `dropped`, `drop_reason`, `in_working_graph`
- `GET /v1/cabinet/connections` — cabinet status `dropped` or `paused`

Rate stays `1 EUR = 100 ACP`. Compute payout stays 95/5. Presence is not paid.
Public chat and computer help stay free. No new migration. Alembic head stays
`133_compute_learning_models`.
