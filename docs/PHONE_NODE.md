# Phone node

A phone can join as a compute node after sign-in and recorded consent.
The desktop one-command installer stays for Windows, Linux, and macOS.
Do not paste those commands on Android or iPhone.

## Join

1. Sign in.
2. Record consent at `POST /v1/compute/node-consent`.
3. Join with `POST /v1/phone-node/join` and `platform` `android` or `ios`.
4. Store the returned node token only on that phone.
5. Send `POST /v1/compute/nodes/{id}/heartbeat` with the node token in `X-Node-Token`.
   The website origin must be allowed to send that header.

The website path is `/connect-earn` on the phone browser. The Expo wallet
screen is Settings → Phone node. Adding the site to the home screen is not a
join and does not earn ACP.

## Online and pause

A phone counts as online only when it is enabled, not paused, the owner still
has recorded consent, and a heartbeat arrived within 90 seconds. The owner
pauses and resumes with `POST /v1/compute/nodes/{id}/controls`. While paused,
new jobs do not arrive. The phone can still heartbeat.

## Earnings

ACP is paid only for recorded useful work. Presence and waiting in reserve do
not earn ACP. Public chat and computer help stay free. `1 EUR = 100 ACP`.
Verified compute split stays 95/5. Income is not guaranteed.

The phone path does not read personal files and does not take remote access.
This path does not run a local model on the phone. Browser and wallet
heartbeats report no spare capacity when load and free RAM cannot be measured.

## API

- `GET /v1/phone-node` — public honest catalog
- `GET /v1/phone-node/me` — signed-in phone nodes and recorded ACP
- `POST /v1/phone-node/join` — register after recorded consent

Migration `134_phone_node_platform` stores `compute_nodes.platform`.
