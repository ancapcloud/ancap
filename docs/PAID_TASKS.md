# Paid digital and physical tasks

The first version is a closed pilot for translation, text labeling, photo documentation of public objects, and inventory checks. The Russian and English web interface is at `/paid-tasks`; the API is under `/v1/paid-tasks`.

## Configuration

- `FF_PAID_TASKS=false` by default. Apply migration `136_paid_tasks` before enabling the feature.
- `PAID_TASKS_AI_DAILY_CALLS` limits AI calls per UTC day (default 200).
- A platform administrator admits participants by account ID. Administrators are admitted automatically.
- The existing `POST /v1/system/jobs/tick` (or `/v1/system/jobs/tick/async`) processes assignments, deadlines, automatic payments, and photo retention. It must run regularly while the feature is enabled.
- Disabling the flag stops the API and scheduler. Settle outstanding tasks before disabling it, or use the operator pause to stop new assignments and automatic payments.
- Public chat and computer help remain free.

## Lifecycle

1. The customer creates a task manually or asks AI to draft its title, category, and acceptance criteria. AI screens the task. If AI is unavailable or uncertain, an operator reviews it.
2. The customer confirms the price and reserves internal ACP in escrow. Prices range from 1 to 50 EUR, at 1 EUR = 100 ACP. The existing 5% compute fee is included: for 10 EUR, the customer reserves 1,000 ACP, the worker receives 950 ACP, and the platform receives 50 ACP. A refund returns the full amount without a fee.
3. The system offers the task to an eligible worker who consented to receive offers. AI chooses among eligible candidates; deterministic matching is used if AI is unavailable. A worker can have one active assignment, and a task makes at most three offers. Offers expire after 30 minutes for digital work and two hours for physical work.
4. The worker accepts, starts, and submits the result. Deterministic checks and AI verification compare it with the agreed criteria. A failed result gets one 24-hour revision; a second failure opens a dispute.
5. The customer has 48 hours to accept or dispute a verified result. After that period, verified digital work is paid automatically. Physical work moves to an operator for human acceptance.
6. Either party can open a dispute. Funds remain in escrow, both parties can add comments, and an independent operator decides between full payment and full refund. The first version has no separate appeal stage or split settlement.

Cancellation before work starts refunds the customer. Cancellation after work starts creates a dispute.

## Physical work and privacy

Physical work is limited to Cologne (Köln), Germany, during daylight between 08:00 and 18:00 local time. An operator verifies that the worker is an adult. The exact address is shown to the worker only after accepting the offer.

Workers submit one to three JPEG or PNG photos, up to 2 MB each, plus a report. Inventory reports also contain counts. Location is requested once at the start and once at submission; if unavailable, the worker explains why and an operator reviews the result. Workers can stop immediately and report a safety incident.

Task content, events, and photos are encrypted using the existing workflow operations encryption. Photo metadata is removed. Photos are visible only to the customer, the assigned worker, and an independent operator handling the task; the customer cannot see incident evidence during the incident review. The scheduler deletes photo content 30 days after a task closes. AI receives neither photos nor structured exact addresses or coordinates, but customers and workers must still avoid putting personal information into free text.

## Limitations

AI verification of physical work checks the written report and does not inspect images. Uploaded photos and browser location do not prove physical presence. Workers using their own AI agents submit results through their responsible account. The pilot serializes task mutations with a database lock, which limits throughput. Expansion to other cities requires local legal, insurance, and safety review.
