# Computer and server help

`/computer-help` is free. A signed-in person receives one unique Windows, Linux,
or macOS install command. A phone does not use that command; phone join is on
`/connect-earn` after the same recorded consent. Pasting that command once installs Python, Docker,
and Ollama when they are missing, downloads the ANCAP client, creates the
Python environment, installs compute-agent packages, and pulls
`python:3.12-slim`. The window can be closed after the agent starts. There is
no 1 EUR / 100 ACP charge and no paid order gate before the installer.

Each account still gets a unique `command_code` and token so usage can be
attributed. The installer is started by the owner, verifies SHA-256 checksums,
and does not harvest credentials or enable remote control.
The compute-node token is written only to the local ANCAP folder. It is not
shown on `/computer-help` and is not placed in the pasteable command.

The command cannot finish Python or Docker installation if the operating system
refuses admin or sudo rights. Docker Desktop may still need a first start or
reboot. A local model is downloaded later, when the owner requests it.

On Windows, the installer uses a real Python 3 runtime. The `py` launcher with
no registered interpreter, and the Microsoft Store `python` alias, are not
treated as Python. If Python 3 is missing, the installer tries to install
Python 3.12 and otherwise stops with a clear message.

On Windows, a missing previous scheduled task is not treated as an error.
Autostart uses a current-user logon task, or the per-user Startup folder when
Task Scheduler refuses that create. The installer reports the agent as running
only after the start script or `scripts.compute_agent` process is present. A
failed start stops the install instead of printing success.

A reinstall stops the running agent before replacing files or recreating
`.venv`. If `.venv\Scripts\python.exe` is locked or returns a permission
error, the installer stops instead of continuing after pip reports that
packages are already satisfied.

The updated client includes the layer-shard runtime. After a reinstall the
agent starts with local model sharing enabled, so a consented computer can
hold part of one model when no single node has enough measured spare RAM.
The owner re-runs the same personal install command. The installer keeps
the existing node token, writes the sharing flags into the local node env,
and restarts the agent. The node token stays only on that computer.

## Earn from unused capacity

After install, the owner reads `/legal/terms`, records consent at
`POST /v1/compute/node-consent`, and only then connects the computer.
Registration fails without that recorded consent. Silence, installing the
agent alone, and a machine merely being online are not consent.
`POST /v1/computer-help/nodes` uses the personal install command and the
existing compute-node service. If consent is missing, the command installs the
client and does not register the node or start the agent. After consent, the
same command registers the computer and stores `ANCAP_NODE_TOKEN` only on that
machine. Node registration does not require `FF_COMPUTE_ORDERS`. After join,
the owner can pause the node, set a spare-capacity ceiling, or leave from
`/computer-help`, `/ai/models`, `/dashboard/devices`, or `/connect-earn`.
While paused, the node gets no new jobs. A busy owner machine is not taken.
The agent talks only to ANCAP and does not copy itself, scan the local
network, or change the owner system.

`/connect-earn` already offers a later one-command setup after recorded
consent. `/computer-help` keeps the join, pause, and connect-earn controls.
The catalog `connect_path` is `/computer-help`. Guest `/ai/models` points to
that one-command path and `/connect-earn`. The older archive path is a
fallback, not the only way to connect.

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
not a registered node until consent is recorded and the command registers it.
A node is listed only after registration. Installer file downloads without a
report have no hostname.

Each computer card shows hostname, OS, status, last seen, latency, disk, memory,
models, and earnings when those values are stored. Missing ping or earnings are
shown as unknown. The owner can open details, copy a start command without the
node token, register an unregistered computer after consent, and revoke a
registered node with the existing owner-only `DELETE /v1/compute/nodes/{id}`.

## API

- `GET /v1/computer-help/catalog` — free catalog plus live earn flags
- `GET /v1/computer-help/me` — issues unique commands for a signed-in user
- `POST /v1/computer-help/orders` — free enrollment, no ledger debit
- `POST /v1/computer-help/nodes` — installer registers a compute node after
  recorded consent; the token is returned only to that installer request
- `GET /v1/computer-help/installer/{os}` — refused without a session or personal token
- `GET /v1/cabinet/connections` — signed-in list of stored devices and AI

Migration `121_computer_help` created the tables. `122_computer_help_free`
allows a zero charge and `active` access.
