# Model download consent and splicing task compute grant

Migration `135_splice_compute_grant` adds `compute_node_consents.model_download`, default false, and records the ANCAP compute grant.

## Model download consent

The six existing node consent clauses remain required. A separate, initially unchecked `model_download` checkbox controls downloads. The owner can join without allowing downloads and use models already installed. Downloads also still require the existing source, license, safety, and per-model checks. Existing consent records do not grant download permission. Withdrawing node consent clears the download permission.

## Grant

ANCAP records a budget of 100,000 ACP (1,000 EUR at 1 EUR = 100 ACP) for solving and checking «Загадка укороченного белка». The initial record is unfunded and creates no ledger balance. A platform administrator can fund it only from existing ACP in the ANCAP platform account. An administrator can settle an individual verified answer once, within the funded budget, using the existing 95% node owner / 5% platform split. No payment is automatic. Public chat remains free.

## Task run

Platform administrator endpoints:

- `GET /v1/compute/splice-task`: grant, reference solution, and recent runs.
- `POST /v1/compute/splice-task/runs`: assign the questions to consented, online, idle, benchmarked computer nodes with a suitable installed model, outside the health reserve. At least one unreserved node remains available for customer work. Nodes with an active chat or shard request are skipped.
- `POST /v1/compute/splice-task/fund`: transfer existing platform funds to the grant.
- `POST /v1/compute/splice-task/attempts/{attempt_id}/settle`: pay one verified answer.

The same run can be started with `python -m scripts.compute_splice start`; read it with `python -m scripts.compute_splice status`.

Nodes receive the questions through the existing local-model work channel. The prompt does not include the reference answer. Each submitted answer and its field-by-field comparison are stored. If no suitable node is online, the run is stored as `no_suitable_node` with no attempts. Expired attempts store no answer.

## Reference solution

- Pre-mRNA: 5'-AUG GCU GUG AGU CCU UAG CAG UUA UGA-3'.
- Intron: positions 7–18, GUGAGUCCUUAG.
- Mature mRNA: 5'-AUG GCU CAG UUA UGA-3'.
- Protein: Met-Ala-Gln-Leu, followed by UGA.
- The stated rules also allow positions 7–21, giving Met-Ala-Leu. Both candidates use the same donor at positions 7–8. The comparison accepts either internally consistent candidate.
- 4th triplet AGT→AAT changes an internal base of the intron and preserves the donor.
- 3rd triplet GTG→ATG changes the donor GU at positions 7–8 to AU.
