# Connect and earn

`/connect-earn` is the public page for joining a computer, server, or phone
and seeing ACP already recorded for completed work.

The page does not promise income. `1 EUR = 100 ACP`. A verified compute order
pays the node owner 95% and keeps a 5% platform fee. Public chat and computer
help stay free. Presence online and waiting in reserve do not pay ACP.

## Join

A node joins only after the owner records consent at `POST /v1/compute/node-consent`.
Silence and installing the agent alone are not consent. Terms:
`/legal/terms`.

After consent, `GET /v1/connect-earn/me` returns one setup command for Windows,
Linux, or macOS. The command installs the needed parts, registers the node, and
stores `ANCAP_NODE_TOKEN` only on that computer. The page does not show the
node token. Download and join URLs keep `/v1`. The installer writes `ANCAP_API`
as the origin without a trailing `/v1`. The agent adds `/v1` once, and it does
not add `/v1` again when an already installed `ANCAP_API` still ends in `/v1`.
A phone does not use that command. After the same recorded
consent, `POST /v1/phone-node/join` registers an Android or iPhone node and
returns the token only to that phone. See `docs/PHONE_NODE.md`.

## Owner controls

The owner can pause the node and set the spare-capacity ceiling on
`/connect-earn` with `POST /v1/compute/nodes/{id}/controls`. While paused, new
jobs do not arrive.

## Checked models

A new internet model is not downloaded or run on the node until source, license,
and safety checks pass and the owner opts in for that model class. The owner can
refuse. Check results are recorded. A failed check does not become the live
model. Learning stays under coordinator control.

## Earnings

The page reads `earned_acp` and recorded marketplace payouts. If nothing is
recorded, it shows `0.00` ACP or “No payouts yet”. Estimated amounts are not
shown.

## API

- `GET /v1/connect-earn` — public honest rates
- `GET /v1/connect-earn/me` — signed-in recorded earnings, node state, setup command
- `GET /v1/connect-earn/install/{os}` — one-command installer, setup token required
- `POST /v1/connect-earn/join` — register the node after recorded consent
- `POST /v1/phone-node/join` — register a phone node after recorded consent

Migration `132_connect_earn_setup` stores the setup ticket.
