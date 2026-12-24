# Governed learning and checked models

Stage 8 of the shared ANCAP system.

## Learning

The coordinator collects outcomes of completed opted-in work, measures quality,
compares a candidate, rolls out only after checks, and rolls back if quality
drops. `POST /v1/system/jobs/tick` runs this cycle. Nodes do not rewrite
themselves, do not scan owner files or the local network, and talk only to ANCAP.

## Internet models

1. Check source, publisher, and checksum when a checksum is declared.
2. Check that the license is allowed for ANCAP.
3. Check safety: no remote access, personal files, local-network scan, or owner
   system change.
4. Record the check result.
5. Ask the node owner to opt in for that model class. The owner can refuse.
6. Only then may the node download or run the new model.

A failed check is stored and does not become the live model. Silent download is
forbidden. Already installed local models can still be discovered on the node.

## API

- `POST /v1/compute/nodes/{id}/models` — check and record; download waits
- `GET /v1/compute/nodes/{id}/model-intake` — pending consent and recorded checks
- `POST /v1/compute/nodes/{id}/model-class-consent` — owner accept or refuse
- `GET /v1/compute/learning` — live model, quality, governance flags

Migration `133_compute_learning_models` follows `132_connect_earn_setup`.
Stage 9 reassembly checks are in `docs/COMPUTE_REASSEMBLY.md`.
