# Model download consent and splicing task compute grant

Migration `135_splice_compute_grant` adds `compute_node_consents.model_download`, default false, and records the ANCAP compute grant.

## Model download consent

The six existing node consent clauses remain required. A separate, initially unchecked `model_download` checkbox controls downloads. The owner can join without allowing downloads and use models already installed. Downloads also still require the existing source, license, safety, and per-model checks. Existing consent records do not grant download permission. Withdrawing node consent clears the download permission.

## Grant

ANCAP records a budget of 100,000 ACP (1,000 EUR at 1 EUR = 100 ACP) for solving and checking «Загадка укороченного белка». The initial record is unfunded and creates no ledger balance. A platform administrator can fund it only from existing ACP in the ANCAP platform account. An administrator can settle an individual verified answer once, within the funded budget, using the existing 95% node owner / 5% platform split. No payment is automatic. Public chat remains free.

## Task run

Platform administrator endpoints:

- `GET /v1/compute/splice-task`: grant, reference solution, and recent runs.
- `POST /v1/compute/splice-task/runs`: assign the questions to consented, online, idle, benchmarked computer nodes with a suitable installed model. One such node is sufficient. Nodes with an active customer order, job, trial, chat, or shard request are skipped.
- `POST /v1/compute/splice-task/fund`: transfer existing platform funds to the grant.
- `POST /v1/compute/splice-task/attempts/{attempt_id}/settle`: pay one verified answer.

The same run can be started with `python -m scripts.compute_splice start`; read it with `python -m scripts.compute_splice status`.

The task prefers nodes outside the health reserve. If none of those can run it, it uses reserved nodes for preemptible background work. Those nodes retain their reserve assignment and remain available to customers. The reserve target and the existing restrictions on optional customer work are unchanged.

The node must have active participation consent covering all six required clauses and a current benchmark. Downloading a model additionally requires model-download consent; already installed models can be used without it. The owner can refuse a model class.

Customer requests cancel the splicing attempt. The updated agent checks `GET /v1/compute/nodes/{node_id}/work/{key}/splice-status` every second and stops background inference when the attempt is cancelled or a chat or shard request arrives. Cancelled attempts store no answer and receive no payment. An administrator can start a new run after the node becomes idle. Customer routing prefers nodes that are not running the splicing task. A queued customer job from the last five minutes prevents the task from starting or continuing when no other idle node can take it; older queued jobs still cancel the splicing task when a node claims them.

While background inference runs, customer admission and the health reserve use the load measured before that inference started. This keeps the node available to customers even when the background model raises CPU or memory use. Pausing the node, working hours, and owner limits still apply. A fresh heartbeat after background inference restores the current measurements.

Deploy the API before updating compute agents. Only agents that advertise support for interrupting background inference receive this task.

Nodes receive the questions through the existing local-model work channel. The prompt does not include the reference answer. Each submitted answer and its field-by-field comparison are stored. If no suitable node is online, the run is stored as `no_suitable_node` with no attempts. Expired attempts store no answer.

## Reference solution

- Pre-mRNA: 5'-AUG GCU GUG AGU CCU UAG CAG UUA UGA-3'.
The stated GU…AG rule allows two complete, in-frame splicing patterns. Positions are 1-based and inclusive. Both use the donor GU at positions 7–8.

| Intron | Intron RNA | Mature mRNA (5'→3') | Protein |
| --- | --- | --- | --- |
| 7–18 | GUGAGUCCUUAG | AUG GCU CAG UUA UGA | Met-Ala-Gln-Leu, stop UGA |
| 7–21 | GUGAGUCCUUAGCAG | AUG GCU UUA UGA | Met-Ala-Leu, stop UGA |

The other GU…AG pairs (7–11, 11–18, and 11–21) shift the reading frame and do not produce a stop codon. The sequence alone does not identify which of the two complete patterns would be used biologically.

Nodes must report both patterns in the `splicing` array, in either order. The checker verifies each intron together with its own mature mRNA and protein. It rejects an answer that omits a pattern, duplicates one, mixes fields from different patterns, or contains duplicate JSON keys, and it stores the reason for rejection.

The two mutations are evaluated separately:

- **Stated mutation, 4th triplet AGT→AAT:** position 11 changes from G to A. This base is inside both introns. The donor remains GU, and both splicing patterns produce the same mature mRNAs and proteins as the unmutated sequence.
- **Separate alternate mutation, 3rd triplet GTG→ATG:** position 7 changes from G to A, breaking the donor GU by changing it to AU. If the intron is retained, translation gives Met-Ala-Met-Ser-Pro and stops at UAG. The remaining GU…AG pairs after this mutation are out of frame.
