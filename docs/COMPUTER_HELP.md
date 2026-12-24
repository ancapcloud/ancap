# Computer and server help

`/computer-help` is free. A signed-in person can run a setup check, preview cleanup,
save a short status report, and receive a unique Windows, Linux, or macOS install
command and installer file. There is no 1 EUR / 100 ACP charge and no paid order
gate before the installer.

Each account still gets a unique `command_code` and token so usage can be
attributed. The installer is started by the owner, verifies SHA-256 checksums,
and does not harvest credentials, hide itself, or enable remote control.

## Earn from unused capacity

After install, the owner reads `/legal/terms`, records consent at
`POST /v1/compute/node-consent`, and only then connects the computer through
the existing ANCAP node flow at `/ai/models` (`POST /v1/compute/nodes`).
Registration fails without that recorded consent. Silence, installing the
agent alone, and a machine merely being online are not consent. The owner
pastes `ANCAP_NODE_ID` and `ANCAP_NODE_TOKEN`, then starts the agent. Node
registration does not require `FF_COMPUTE_ORDERS`. After join, the owner can
pause the node, set a spare-capacity ceiling, or leave. While paused, the node
gets no new jobs. A busy owner machine is not taken. The agent talks only to
ANCAP and does not copy itself, scan the local network, or change the owner
system.

Offering paid marketplace work requires `FF_COMPUTE_ORDERS`. Paid AI workflow
calls require `FF_AI_PAID_CALLS`. Both flags default to false. Computer help
reports the live flag state and the blocker; it does not turn those flags on
and does not invent payouts.

`1 EUR = 100 ACP` remains the platform accounting rate. `FF_EMBODIED_ADAPTER`
stays off.

## Cabinet

Signed-in users can open `/dashboard` or `/dashboard/devices` to see stored
devices and AI. `GET /v1/cabinet/connections` lists compute nodes, computer-help
install reports, installer downloads without a report, mobile app registrations,
hosted AI connections, marketplace listings, and local models reported by a node.

An installer report with a hostname is listed as an installed computer that is
not a registered node. A node is listed only after `POST /v1/compute/nodes`.
Installer file downloads without a report have no hostname.

Each computer card shows hostname, OS, status, last seen, latency, disk, memory,
models, and earnings when those values are stored. Missing ping or earnings are
shown as unknown. The owner can open details, copy a start command without the
node token, register an unregistered computer at `/ai/models`, and revoke a
registered node with the existing owner-only `DELETE /v1/compute/nodes/{id}`.

## API

- `GET /v1/computer-help/catalog` — free catalog plus live earn flags
- `GET /v1/computer-help/me` — issues unique commands for a signed-in user
- `POST /v1/computer-help/orders` — free enrollment, no ledger debit
- `GET /v1/computer-help/installer/{os}` — refused without a session or personal token
- `GET /v1/cabinet/connections` — signed-in list of stored devices and AI

Migration `121_computer_help` created the tables. `122_computer_help_free`
allows a zero charge and `active` access.
