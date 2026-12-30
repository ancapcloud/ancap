[~] [Quest Launch](docs/QUEST_LAUNCH_RU.md) · миграция 140, /quests, /v1/quests/ranking. Проверить приглашение, списание и суточный отчёт на рабочем домене.

[~] [ANCAP Business · продажи](docs/BUSINESS_SALES_RU.md) — миграция 139. Формы выключены по умолчанию. Проверить на стенде отправку с внешнего сайта, отзыв кода, изоляцию студии и ручную отметку оплаты.

[~] BUSINESS-02 · миграция 138. Проверить на стенде открытие ранее утверждённого ответа без даты, повторное согласование и каскадное удаление истории.

[~] [Пилот Business](docs/BUSINESS_AUTOMATION_RU.md) — миграция 137, интеграции отключены без конфигурации. До подключения первой организации проверить почту, права чата, паузу, отмену и возврат на тестовом балансе.

[ ] ANCAP Business · проверить диктовку de-DE на телефоне и компьютере, согласовать обработку звука браузером до ввода клиентских данных.

[~] [ANCAP Business](docs/ANCAP_BUSINESS_RU.md) — перед пилотом проверить миграцию 136, доступ двух организаций, частный сервер Ollama, удаление и сроки хранения. Отправка и оплата отключены.

## [ANCAP Earn](docs/ANCAP_EARN_RU.md) — план запуска

[~] [Разовые отчёты для бизнеса](https://ancap.cloud/ai/reports) — €4,90 за анализ предоставленных данных. Резерв 490 ACP после подтверждения. Проверены локальные выдача и возврат. Открыты сверка первой внешней оплаты и фактических затрат, проверка качества и повторной покупки. Это отдельная услуга от проверки стенда исполнителями.

[~] E3. [Пилот AI Quality Manager и AI Sales](docs/AGENCY_PILOT_RU.md) — проверка корзины на стенде в трёх размерах Chromium и два сценария анализа открытых данных в Workflow. Открыты физические устройства, 30 контрольных прогонов, проверка платного заказа и повторные продажи.

[ ] E4. Новые категории выключены по умолчанию. До первой оплаты проверить разрешение на стенд, изоляцию, отзыв согласия, лимит, паузу, отмену, очистку доказательств и запрет повторного списания и выплаты. Проверить отказ узла и спор. Сверить миграции и резервную копию до выпуска.

[ ] Начать с одного согласованного заказа. При утечке, дубле или расхождении остановить выдачу и продления категории, сохранить журнал, сверить открытые обязательства, провести возвраты и уведомить участников. Вернуть предыдущую версию без удаления истории. Возобновить после повторной приёмки.

## Dashboard live network capacity charts — 2026-12-30

[ ] After merge, deploy API and frontend together. No new migration. Confirm `/dashboard` charts match live `GET /v1/compute/network-public` for online nodes, idle capacity, CPU, GPU, and memory, missing GPU readings stay unavailable, and public chat and computer help stay free. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Splicing task on a single idle node — 2026-12-26

[~] Prepared for review: one idle, consented, benchmarked node with an updated agent can run the splicing task. Reserved nodes remain available to customers, and the task yields to customer requests. Not deployed. See `docs/SPLICE_TASK_COMPUTE_GRANT.md`.

## Model download consent and splicing compute grant — 2026-12-26

[ ] Apply migration `135_splice_compute_grant` after `134_phone_node_platform` before deploying the API, frontend, and updated compute agent. Model downloads require the separate recorded download consent checkbox; the six existing required consent clauses remain. The 100,000 ACP ANCAP splicing grant is an initially unfunded budget. See `docs/SPLICE_TASK_COMPUTE_GRANT.md`. Public chat stays free. `1 EUR = 100 ACP`. Do not merge or deploy until asked.

## Connect-earn agent API base — 2026-12-25

[ ] After merge, deploy the API and the updated compute-agent bundle. No new migration. Confirm a new connect-earn install writes `ANCAP_API` without `/v1`, a machine that still has `ANCAP_API` ending in `/v1` heartbeats `POST /v1/compute/nodes/{id}/heartbeat` after the updated agent starts, and the doubled `/v1/v1/` path is not used. Do not merge or deploy until asked. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Distributed one-model shards — 2026-12-25

[ ] After merge, deploy the API and the updated compute-agent bundle. No new migration. Confirm a reinstalled consented computer starts local model sharing, a local listing whose node lacks RAM can still answer when other consented shard-ready nodes together have enough measured spare RAM, the same model is split by layers, a dropped shard does not invent an answer, routing prefers lower ping, public chat stays free, and missing measurements do not invent capacity. Do not merge or deploy until asked. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Shared node model pool — 2026-12-25

[~] Shared node pooling is live on build `11cfa89`. Combined measured spare RAM and lower-ping selection shipped. Real layer distribution of one model is the follow-up above. Public chat stays free. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Windows installer agent start — 2026-12-25

[ ] After merge, deploy the API so `/v1/computer-help/files/install_client.ps1` and the generated Windows installer serve the agent-start check. No new migration. Confirm a Windows PowerShell 5.1 rerun stops a running agent before recreating `.venv`, does not continue after a permission error on `python.exe`, does not print `ERROR: The system cannot find the file specified` or `ERROR: Access is denied` when the previous task is absent, and that a failed agent start is not reported as running or as a successful install. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`.

## Windows installer Python discovery — 2026-12-25

[ ] After merge, deploy the API so `/v1/computer-help/files/install_client.ps1` and the generated Windows installer serve the Python 3 runtime check. No new migration. Confirm a Windows PowerShell 5.1 machine with only the Store `py`/`python` stubs does not fail with `The term 'p' is not recognized`, a real Python 3 is used when present, and a missing runtime stops with a clear message. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`.

## Phone node install — 2026-12-25

[ ] After merge, apply migration `134_phone_node_platform` after `133_compute_learning_models`, then deploy API and frontend together. Confirm a signed-in owner with recorded consent can join an Android or iPhone node, the token stays on the phone, browser heartbeat with `X-Node-Token` is allowed by CORS and can mark the phone online within 90 seconds, pause and resume work, presence does not pay ACP, Windows/Linux/macOS install still works, and `/connect-earn` still has no public rate block. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`.

## Marketplace chat prompt limit — 2026-12-25

[~] After merge, deploy the API. No new migration. Confirm a non-fact homepage chat prompt packed for a local listing is at most 2000 characters, computer help stays free, and `GET /v1/compute/network-public` still reports measured capacity only after a joined opted-in node heartbeats. Do not merge or deploy until asked. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Computer-help one command — 2026-12-25

[x] One-command computer-help is live on the current production frontend (`757dd86`). Signed-in `/computer-help` shows one pasteable command. Missing Python/Docker/Ollama install when needed. Registration without recorded consent fails. The node token stays only on the computer. Join, pause, connect-earn, and consent copy remain on the page. Public chat and computer help stay free. Keep `1 EUR = 100 ACP`. Do not turn on `FF_EMBODIED_ADAPTER`.

## Reassembly checks — 2026-12-24

[~] After merge, deploy API and frontend together. No new migration. Alembic head stays `133_compute_learning_models`. Confirm a silent or paused node leaves the working graph, its unfinished job is assigned to a remaining consented node, a returned node with active consent can take spare capacity again, `/dashboard/devices` shows drop or pause and that the system continues on remaining nodes, and an unavailable coordinator assigns no new work. Public chat and computer help stay free. Keep `1 EUR = 100 ACP`. Compute payout stays 95/5. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`.

## Governed learning and checked models — 2026-12-24

[~] After merge, apply migration `133_compute_learning_models` after `132_connect_earn_setup`, then deploy API and frontend together. Confirm an internet model is not claimed until source, license, and safety checks pass and the owner opts in, a failed check is recorded and does not become the live model, the owner can refuse, and `/v1/system/jobs/tick` runs the coordinator learning cycle. Public chat and computer help stay free. Keep `1 EUR = 100 ACP`. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Stage 9 stays unimplemented.

## Connect and earn page — 2026-12-24

[~] After merge, apply migration `132_connect_earn_setup` after `131_compute_job_result`, then deploy API and frontend together. Confirm `/connect-earn` shows honest rates, a signed-in owner with recorded consent receives one setup command, the page shows only recorded ACP, pause and ceiling work on that page, and join without consent fails. Public chat and computer help stay free. Keep `1 EUR = 100 ACP`. Compute payout stays 95/5. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Stages 8-9 stay unimplemented.

## Measured homepage power — 2026-12-24

[~] After merge, deploy API and frontend together. No new migration. Confirm `GET /v1/compute/network-public` is public and reports only measured joined opted-in nodes, the homepage shows unknown or zero when nothing is measured, private node addresses are absent, and authenticated `GET /v1/compute/network` still requires sign-in. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 7-9 stay unimplemented.

## Result and ACP settlement — 2026-12-24

[~] After merge, apply migration `131_compute_job_result` after `130_compute_dijkstra_load`, then deploy API and frontend together. Confirm a failed or timed-out job reroutes to another joined node, the coordinator keeps one result, ACP is paid only after completed useful work, presence and reserve wait stay unpaid, and `/dashboard/seller/earnings` plus the node card show already recorded earnings. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 6-9 stay unimplemented.

## Dijkstra job routing — 2026-12-24

[~] After merge, apply migration `130_compute_dijkstra_load` after `129_compute_health_reserve`, then deploy the API. Confirm a free joined node inside the owner ceiling receives the Dijkstra path, a paused or over-ceiling node does not, two queued jobs go to different free nodes after load updates, and a thin health reserve still blocks new optional jobs. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 5-9 stay unimplemented.

## Health reserve — 2026-12-24

[~] After merge, apply migration `129_compute_health_reserve` after `128_compute_node_owner_controls`, then deploy the API. Confirm `GET /v1/compute/health-reserve` reports thin until five joined spare nodes are held, new paid matches and provider answers wait while the reserve is thin, a reserved node can still take a queue job, a busy or paused node is not reserved, and waiting in reserve does not pay ACP. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 4-9 stay unimplemented.

## Node join, pause, and capacity ceiling — 2026-12-24

[~] After merge, apply migration `128_compute_node_owner_controls` after `127_merge_node_consent_fk`, then deploy API and frontend together. Confirm a consented owner can register a node, `POST /v1/compute/nodes/{id}/controls` pauses the node so claim returns no new job, a CPU load above the owner ceiling is not taken, and leave still revokes the node. `/ai/models`, `/dashboard/devices`, and `/computer-help` show join, pause, ceiling, and leave. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 3-9 stay unimplemented.

## Node terms and recorded consent — 2026-12-24

[~] After merge, apply migrations through `127_merge_node_consent_fk`. That head joins `124_compute_node_consent` and master `126_missing_model_foreign_keys`, both of which revise `123_home_chat_guest_cookie`. Then deploy API and frontend together. Confirm `/legal/terms` shows node rules and reward terms, a signed-in owner must record consent before `POST /v1/compute/nodes`, and `/ai/models`, `/dashboard/devices`, and `/computer-help` show the terms before join. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`. Stages 2-9 stay unimplemented.

## Cabinet devices and AI — 2026-12-23

[~] After merge, deploy API and frontend together. Confirm a signed-in cabinet shows stored devices and AI, including unknown ping or earnings when no signal exists. Do not change `FF_COMPUTE_ORDERS`, `FF_AI_PAID_CALLS`, or `FF_EMBODIED_ADAPTER`. Keep 1 EUR = 100 ACP.

## Ask ANCAP guest chat without registration — 2026-12-23

[ ] After merge, deploy API and frontend so guests get 1000 answers per UTC day without signing in, and the site-wide daily request lock no longer 429s every visitor. Per-IP requests stay capped at 1000 per day. Signed-in accounts get 1000 answers per UTC day. Do not merge or deploy until asked. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`.

## Ask ANCAP marketplace model replies — 2026-12-23

[x] Production build `1d0f964` includes PR 216. Marketplace prompts ask local `qwen2.5:3b` for a normal visitor answer, leftover tool JSON still resolves or falls back, and a follow-up turn after `ancap/guide` is accepted. Live chat is currently blocked earlier by the site-wide daily 429. Do not turn on `FF_EMBODIED_ADAPTER`. Keep `1 EUR = 100 ACP`.

## Ask ANCAP marketplace chat — 2026-12-23

[~] After merge, apply migration `123_home_chat_guest_cookie` after `122_computer_help_free`, then deploy API, nginx, and frontend together. Confirm a guest gets 1000 answers per UTC day without signing in, a signed-in account can continue, marketplace replies are visitor answers rather than tool JSON, marketplace answers credit the seller from the platform ledger, and fallback replies do not. Do not turn on `FF_AI_PAID_CALLS` as part of this rollout if it is still off; without that flag the chat stays on the previous free path.

## Ask ANCAP chat reliability — 2026-12-23

[x] Production guest chat reproduced intermittent send failures (OpenRouter 429/timeouts shown as CORS errors) and a cookie banner covering the launcher. Code now retries, falls back to a local guide, and keeps the dock clickable. Deploy API, frontend and nginx together. Live site stays on the previous behaviour until that deploy.

## Marketplace P1 server failover and sales reporting - 2026-12-21

[x] Two-step catalog with pinned local Qwen pair, explicit backup display, equal prices, input templates, offline promotion and post-claim fallback. Seller earnings include an independent sales breakdown. The flagged commissioning order remains in the ledger. Repeat counts use buyer and recipe per recipient, based on paid orders only.

Deploy the API before updating the standalone Home agent. Run Qwen 2.5 1.5B on a restricted CPU container via the private socket at /opt/ancap-compute-home/socket/llama.sock. Keep the model directory read-only and the network disabled. Confirm Home health, synthetic probe, budget and matching prices before publishing. To roll back, suspend paired recipes and drain active orders first. Restore the prior agent before reverting the API.

## Marketplace P1 daily seller limits - 2026-12-21

[x] Explicit owner opt-in for daily Qwen requests and fixed-price statistics jobs. UTC reset, no carryover. Revocation in AI Marketplace. A new manual grant replaces the old grant. Daily provider probe and hourly node benchmarks. Home runs as an independent systemd service. Keep the Windows Server relay disabled while the service is active. The GPU profile requires the signed-in PC, Docker and Ollama. Before rollback revoke recurring offers.

## Marketplace P1 - 2026-12-21

[x] Owner-bound local Qwen 2.5 3B provider via outbound Compute agent and encrypted Redis jobs. Both physical nodes passed production benchmarks. Operator pairing is required. First production one-time Workflow settlement verified (29 ACP, 26.15 paid to seller, 2.85 platform fee, zero escrow). The two accounts were funded by the same operator. Exclude this run from independent demand analysis. Initial two calls consumed. Daily renewal is opt-in. Server did not participate in this order.

## Marketplace P0 and P1 - 2026-12-19

[~] P1 migration 117_subscription_compute adds optional Compute terms to schedules. Before rollback cancel active Compute schedules and drain orders. Activate commercial flags only with verified owner registrations and funded buyer consent.

[~] P1 migration 116_workflow_subscriptions. Back up schedules and recipe visibility before rollback. Upgrade before API and scheduler, deploy UI together, check protected jobs tick and settle outstanding orders. The Windows pilot queue has no production ledger access. Commercial node credentials and production deployment are separate.

[~] P1 deploy API, scheduler and UI together. No schema change after 115. Drain parallel orders and dynamic offers before rollback. Enable the two Windows profiles only with dedicated owner credentials. Validate login, network recovery and revocation before unattended use.

[~] P1 bundle pilot. Apply migration 115 before deploying API and scheduler. Update node agents. Require explicit allow_bundle on node offers. Keep commercial flags off pending external provider validation. The ANCAP SSH relay is an opt-in CPU pilot. Do not assign it GPU work. Drain active orders, reviews and disputes and export recipes before rollback. Downgrade drops recipe data.

[~] P1 local Qwen pilot only. Upgrade API, scheduler and agents together. Keep commercial flags off pending independent hosts and end-to-end live validation. Before rollback drain qwen queues and 48-hour reviews including refunds. See docs/COMPUTE_PILOT_RU.md.

[~] Apply migration 114 before starting the API and scheduler. Upgrade agents for stats and lengths. Keep ANCAP_AI_TRIAL opt-in only. Drain non-count orders before rollback. The fixed ReLU test does not qualify a host for commercial AI inference.

[~] P1 multi-step orders and node registry require migration 112. Funded compute orders require 113. Drain older API and scheduler instances first. Do not mix worker versions. Keep FF_AI_PAID_CALLS and FF_COMPUTE_ORDERS disabled until authorized live verification. Both jobs/tick endpoints schedule workflow recovery and expired compute refunds. Keep the workflow encryption key stable and monitor overdue ready_at rows. Drain queues before downgrade and export order, node and routing history. Local Docker and isolated ledger tests completed. Separate-host verification and hardware attestation remain open.

[~] P1 AI orders require migrations 108–110 before API and scheduler rollout. FF_AI_PAID_CALLS defaults to false. Verify the encryption key is stable across instances, jobs/tick is running and ai_orders.failed stays zero. Before general release run an authorized, capped Anthropic pilot with separate seller and buyer accounts. Check notification delivery, acceptance, dispute and refund. Disable new calls via the flag while continuing to process existing orders. Reconcile open orders and back up results before rollback. Downgrading 110 drops answers and seller consent, downgrading 109 drops order history.

[x] [Marketplace roadmap](docs/MARKETPLACE_ROADMAP_RU.md) tracks rollout boundaries. External estimates never reserve or transfer funds.

[~] Local step routing requires a current owned verification. Test publication, expiry and scheduled runs with a real provider before rollout.

[~] /ai/models passed local Chromium tests with mocked APIs. Verify the deployed API and provider billing consent before commercial rollout.

[~] P1 AI catalog needs migration 107 and live operator verification. No paid third-party routing or provider transfers enabled.

[x] Read-only ACP baseline and repeat purchase regression on isolated PostgreSQL.
[x] Shadow fee allocation with 50/50 savings. Live settlement unchanged.
[x] P1 opt-in model-required ACP orders tested locally. Production rollout pending.
[~] Pilot evidence and limits in docs/MARKETPLACE_BASELINE.md. Replica measurements,
provider acceptance, two-node tests and payment integration remain open.

## Bridge reserve history - 2026-12-13

[x] Preserve zero coverage and block numbers in operator snapshots.
GET /v1/bridge/admin/snapshots supports offset and limit (1-500, default 24)
with a stable ID tie-breaker for equal timestamps.

[x] Aligned nine mobile dependencies with Expo SDK 58. Expo Doctor passed 19/19 locally.

## Security CI repair — 2026-12-07

[x] Diagnosed new serde_json/ws advisories behind the scheduled Crypto CI failure;
updated the Rust and operator locks without audit ignores. Integrated reviewed
minimatch/ws/filelock security patches, preserved Windows colorama, and aligned
Expo SDK patch requirements behind failing mobile checks. Source changes and
acceptance evidence: `docs/SECURITY_CI_REPAIR_2026-12-07.md`; exact-head CI and
deployment status are recorded in the linked GitHub workflows.

## GitHub cleanup release — 2026-11-30

[x] Reviewed stopped-agent commits; integrated safe wallet/webhook fixes and prior
controller repairs. Patched Next.js/i18next and Rust advisories; portable-only
Dilithium provenance and fail-closed acceleration gates are tested. Expo doctor
passes 19/19. Local validation and rejected changes are recorded in
`docs/GITHUB_CLEANUP_RELEASE_2026-11-30.md`.

[x] All 21 PR checks passed; #166 merged, #163/#165 superseded. GitHub has zero
open dependency alerts. Full deployment acceptance is tracked by the deploy
workflow linked in the release evidence above.
OpenClaw/Hermes remain stopped under the November 24 operator instruction.

## Agent acceptance and workspace recovery — 2026-11-21

[x] Runtime follow-up: structured planner/reviewer replies, concrete behavioral
witnesses, persistent planning diagnostics and structural frontend test-preservation
checks implemented and locally verified (62 controller tests). Live controller-assigned tasks
passed both real runtimes; explicit standard-Qwen model pins and original-ticket
repair review are active. Results are tracked separately
from autonomous task selection in `docs/AGENT_RUNTIME_REPAIR_2026-11-21.md`.

[x] Reviewed new Hermes commit 8b5147ff and both agents' pending drafts;
rejected unsupported division/timeout diagnoses and source-spelling regressions.
Added controller gates, reciprocal Git-pointer recovery and a deterministic
prompt-context test. Preserved original commits, drafts and index backups;
restored both worker branches to reviewed master. Local coordination tests pass.
CI/deployment acceptance is tracked separately in `docs/AGENT_REVIEW_2026-11-21.md`.

## Homepage animation and agent review — 2026-11-18

[x] Restored the original network animation above the homepage surface and below
content, preserving reduced motion and theme readability. Desktop/mobile browser
regressions cover actual visible pixels. Reviewed unchanged agent heads, recovered
missing local worktree files and the model service; rejected drafts stay excluded.
Patched QUIC, zlib and rustix advisories behind the failed Crypto CI audit;
aligned Expo patch versions and added a tested local picomatch ReDoS mitigation.
Fixed identity registration committing after its success response; ownership guards remain enforced.
Evidence and remaining maintenance warnings: `docs/AGENT_HOME_RELEASE_2026-11-18.md`.
Release activation is verified separately by matching GitHub CI/deployment and build ID.

## Agent integration — 2026-11-15

[x] Reviewed integration merged in PR #160 (`403606af`): preserve current safeguards, retain verified
agent fixes, patch dnspython alert #317 and align Expo SDK 58 dependencies.
Local checks and all PR/master CI passed. Production activation is tracked in
GitHub Actions deployment run `43684595369`; its result is separate from code acceptance.
Disposition: `docs/AGENT_INTEGRATION_2026-11-15.md`.

## Developer social-engineering protection — 2026-11-04

[~] Defense-in-depth implementation: private-stdin walletd transport, scrubbed
child environment, static helper errors, absolute production executable path,
credential-free CI checkout and a bounded no-network external-code runner.
Native parser and real Docker/stdlib isolation probes passed locally.
Theodore/OpenClaw tools were changed from full/off to per-session Docker,
no host workspace/network/elevated access; installed-schema validation passed.
A restricted ACP-only signer worker provides expiring independent approvals,
atomic durable daily caps and replay/uncertain-outcome handling. It is not
connected to production: the operator confirmed that a separate signer host and
clean operator device still need preparation. Raw production keys were not moved.
The legacy API secret mount and non-ACP adapters remain explicit cutover gates.
Implementation, validation and remaining host gates:
`docs/DEVELOPER_SOCIAL_ENGINEERING_DEFENSE.md`. CI/release acceptance pending.

## GitHub Actions documentation regression — 2026-11-03

[x] Push CI for c8bd9142 exposed two documentation-wrapper tests that contacted
live GitHub despite RUN_ANCAP_DOCS_LIVE_VERIFY=0. A cross-repository branch
protection request failed under the Actions token, blocking Backend CI and the
release gate. Both ordinary wrapper CLI tests now use a deterministic child helper;
exit code 2 on drift, artifact persistence and alias controls remain tested.
Explicitly opted-in live tests are retained. PR #147 merged as eef562a0.
Push CI then exposed one remaining UTF-8 output test calling live Discussions.
It now checks the real UTF-8 writer/stdout directly with multilingual text.
All valid live CLI invocations in these two test modules were audited.
PR #148 merged as a9395368. CI and deployment for a9395368 succeeded:

- Backend CI Actions 41645358246 — success
- Deploy ancap.cloud Actions 41645358135 — success
- Docs CI 41645358235 — success
- CodeQL 41645358248 — success
- Secret Hygiene 41645358179 — success

Commercial/user acceptance (interviews, paid pilots, renewals) remains open.


## GitHub PR and security cleanup — 2026-11-03

[x] Fixes merged through PR #146 (c8bd9142), including PRs #142–145: source/packet deletion outside assertions,
receipt ROP allowlist across all supported fields, and packet slug conflicts
returned as HTTP 409 with a savepoint rollback. Local targeted checks passed
(2 source API, 4 queue guard, 12 packet/onboarding checks). PR #142 already had
green CI. All four PR heads (#142–145) reached master through #146.

[x] Security cleanup merged into master: fixture loading is restricted to JSON files under the
repository `scripts/` directory, including resolved symlink containment.
Supply a filename such as `quality_fixtures_initial.json` or an absolute path
inside that directory; arbitrary server paths are rejected. Unused imports and
onboarding test checks are corrected. Local checks: 28 passed, one symlink test
skipped because Windows does not grant symlink creation. Linux CI must cover it.
Packet/listing Alembic heads are merged at revision 104 and upgrade head
passed on disposable PostgreSQL. Duplicate packet index metadata and the
receipt --forbid-task bypass are corrected. Alembic metadata and API-key
rate-limit fingerprints were triaged as documented
false positives. Combined integration checks: 53 passed, 1 Windows symlink-permission skip.
Master CodeQL passed with zero open alerts after merging #146. Production
activation was blocked by an unrelated documentation test calling live GitHub
without explicit opt-in; deployment is not claimed complete.

2026-11-01 LLM provider continuity: the live Teneta credential returns HTTP 401.
An explicit operator opt-in adds Claude Sonnet reserve execution through the
already configured OpenRouter account, with no data collection / zero-retention
routing, actual provider/model receipts, and no rerouting of customer BYOK or
pinned models. Retry backoff now yields the event loop and records actual retries.
The Teneta credential still requires operator rotation to restore the primary.

2026-11-01 referral catalogue repair: the new earnings playbook now has
matching explicit EUR 10.79 / historical USD 12 entries across backend and
frontend. This restores catalogue, checkout and concierge lookups. Deployment
now waits for applicable push CI on the exact release SHA before SSH activation.
- Release gate reads the checked-out workflow push filters; every applicable security/docs check must exist and succeed. YAML parser installation uses the audited lock hashes.
- Tagged-release SAST uses the same fail-closed medium/high severity policy as backend CI; Dockerfile changes require both runtime check sets.

2026-11-01 published security/usability release: PR #138 merged, runtime
b45d5bd deployed successfully (Actions 41285512445). Full backend/native/browser
CI passed; production readiness, 12 HTTP probes, 10 desktop/mobile pages and
official MCP SDK remote/stdio checks passed. Known dependency vulnerabilities
and open CodeQL security findings are cleared. Evidence and retained acceptance
limits: `docs/SECURITY_RELEASE_2026-11-01.md`.

2026-11-01 Ask ANCAP now has a site-wide Messenger-style dock sharing the homepage
conversation across navigation. Lazy panel/status loading, minimize/reopen, mobile
fit and fullscreen passed browser checks. In-memory history clears on refresh.
See `docs/FRONTEND_DESIGN_SYSTEM_2026-11-01.md`.

2026-11-01 homepage concierge: local read-only workflow catalog and onboarding
lookups, one bounded follow-up inference, current pricing-policy prompt, honest
fallback model reporting and a shared request deadline implemented. Existing
public API and wallet/job restrictions retained. 20 targeted tests passed.
See `docs/HOME_CHAT_CONCIERGE.md`.

2026-11-01 shared frontend design pass: central dark/light surface tokens, public
presentation primitives, navigation/brand, form states and wider layouts revised.
AI-connect and Ask ANCAP are directly below the hero; offline chat keeps
browsing available. Marketing priorities and AI runtime map:
`docs/FRONTEND_DESIGN_SYSTEM_2026-11-01.md`. 122 unit tests, 24 browser scenarios,
TypeScript, lint and production build passed.

2026-11-01 homepage activation redesign: guided Token Risk Report, visible quote
and result/receipt journey in five languages. Redesigned AI onboarding sits
directly under the hero; ecosystem sections follow discovery. Auth preserves the
selected workflow. See `docs/HOMEPAGE_FIRST_RUN_2026-11-01.md`.

2026-11-01 security/usability release preparation: Theodore fixture/cost APIs,
MCP, invoice validation, indexer responsiveness and dependency patches verified
locally. CI/deployment acceptance pending; evidence and limits are tracked in
`docs/SECURITY_RELEASE_2026-11-01.md`.

2026-11-01 MCP release candidate: schema/dispatch, Smart Pay arguments,
legacy SSE delivery and stdio catalogue fixes passed 61 targeted tests.
Fresh PostgreSQL migration and frontend TypeScript checks also passed.
Target final scoped web/API/MCP release: 30 November 2026; production completion
is not claimed. Evidence and acceptance gates: `docs/RELEASE_NOVEMBER_2026.md`.

2026-10-31: local/published histories reconciled; original homepage and AI/API onboarding retained. Incomplete ROP-03 fixture work preserved and deferred after isolation/model/migration audit. PR #137 merged and release c777417 deployed successfully via Actions 41203678588. Public build, health/readiness, five-language home and connect.md verified; see docs/RELEASE_INTEGRATION_2026-10-31.md.

> **2026-10-30 status:** wACP was an ANCAP test release on BSC and is retired from public promotion. This document contains historical test material or technical identifiers. Current policy: rACP is the primary external token; ACP remains internal; display 1 ACP = 10 rACP equivalents; service prices use EUR (1 EUR = 100 ACP). Historical balances and obligations are not erased. See `docs/RACP_CURRENT_POLICY.md` in the repository root.

# ANCAP Production Roadmap

## Account API key — 2026-10-31

One key per account, rotation/revocation and request statistics replace agent
selection in `/developers/connect`. Build 902779a deployed with migration 096 applied before activation.
Local verification/release evidence: `docs/ACCOUNT_API_KEY.md` and MASTER_ROADMAP.

## Expo SDK 58 CI maintenance — 2026-10-28

[~] Align the 11 newly required Expo SDK 58 patch versions in the mobile workspace and lockfile. The previous Frontend CI failure was dependency compatibility; frontend tests, browser tests, backend and security checks passed. Local expo-doctor (19/19), workspace type checks, 352 workspace tests, 13 security regression tests and Android export passed. A green replacement GitHub run is pending. Native device acceptance remains separate.

## ANCAP Card — 2026-10-28

[Card roadmap](docs/ANCAP_CARD_ROADMAP.md) preserves the complete supplied brief, partner gates, rewards, cost assumptions and pilot budget. Home/projects information is implemented in five languages. Issuing and rewards remain unavailable; partners and Apple Pay are unconfirmed. Full card-page localisation remains open. Card release 86fb055 deployed successfully via PR #132; public build and all five home/projects locales verified. The mobile CI dependency patch alignment is tracked below.


2026-10-28 local ROP-02: existing Studio reports can now bind immutable research
packets to exact result/source hashes, human review and the durable outbox.
Only one consented full-JSON webhook is eligible; source/result/role changes
block approval and dispatch. Recipient export omits internal provenance notes.
Release 00c1e04 deployed successfully via PR #130; production build, CI,
migrations 092/093 and public health/readiness checks passed. Live recipient
delivery, customer-source quality and paid validation remain open.
See [pilot scope](docs/RESEARCH_OPERATIONS_PILOT_ROADMAP.md).

## Active priorities — 2026-10-28

2026-10-28 local implementation: [Research Operations pilot](docs/RESEARCH_OPERATIONS_PILOT_ROADMAP.md),
migration 093, adds bounded manual source checks/evidence and a private Studio
draft packet. It creates no paid workflow, payment or external delivery.
Production rollout and live approved-release delivery remain acceptance gates.

2026-10-28 local implementation: migration 092 adds admin-only operator-attested
workflow cost evidence and per-run totals. Deployment requires `alembic upgrade
head`; provider reconciliation and independent verification remain open.
See [cost evidence scope](docs/WORKFLOW_VALUE_ROADMAP.md).

[Workflow value and Research Operations](docs/WORKFLOW_VALUE_ROADMAP.md) adds version-bound acceptance, private reviewed-result history and `/ai/value` (migration 091). This release implements the quality/estimate baseline; actual cost attribution, external-payment provenance and paid renewal validation remain P0/P1 gates. Primary commercial hypothesis is now one recurring Research Operations process for agencies; existing reports are entry offers, not proof of recurring demand.

The [12-month capital/commercial plan](docs/investors/CAPITAL_EXECUTION_PLAN_2026-10-27.md) adds P0 monetary semantics, order snapshots, provider-confirmed refunds/reconciliation and corporate/IP gates; lean budgeting and two paid offers precede scale. Bank balances, round size and customer traction are unverified. New top-up snapshots and explicit USD prices are implemented in this change; external acceptance gates remain open.

The active order is [revenue validation and reliable paid workflows](docs/REVENUE_EXECUTION_PLAN.md). Subscriptions, creator earnings and API billing are implemented foundations to verify and improve. Currency-isolated analytics is the first implemented slice; durable cohort measurement and customer validation remain open. Financial targets are hypotheses. Speculative expansion is deferred behind this queue.

Previous repair was merged in PR #125; the pre-change production baseline is `e2e88ed`. Historical pending notes below describe earlier snapshots. GPU OCR quality, funded-payment verification and physical/iOS sign-off remain open.

## Historical implementation notes

> Verified 2026-10-27: web/API release e2e88ed is deployed and verified; PR #125 and all triggered master workflows passed. See docs/RELEASE_VERIFICATION_2026-10-27.md. Mobile physical/iOS acceptance and OCR quality remain open.

> 2026-10-27 review: pricing parity, locale regeneration and Android release binding/ABI corrections are being verified together with PRs #123/#124. Deployment is authorized and pending final CI; see PROGRESS.md.

> 2026-10-26 mobile security: Expo 58 / RN 0.88 migration verified: JS/types/security tests, native Android APK, 31 aligned libraries, and encrypted-backup JNI test on 16 KB emulator pass. Forge advisory mitigated by a verified source backport until upstream release. See docs/mobile/MOBILE_SECURITY_MIGRATION_2026-10-26.md.

> 2026-10-26 repair: subscription catalog regression and frontend type errors corrected locally; Rust security dependencies updated. GitHub CI verification pending; not deployed. See PROGRESS.md.

Release recovery: bound wallet compilation to two jobs and build API/frontend sequentially after VPS resource exhaustion. Production activation remains unverified until health, build provenance and real GPU OCR pass.

## Smart Pay WeVisOne-VL — 2026-10-25 (PR #119 merged; production verification pending)

Local GPU Docker stack and five-language UI implemented. Real 2B inference on
RTX 5050 verified through Smart Pay: EN/RU/UK/DE sample fields pass; zh-Hant
address recognition fails and is blocked by ACP checksum validation. Quality
acceptance remains open. Private SSH/TLS production relay and per-provider CA
validation are prepared for the operator-authorized release; no funded payment was sent.
[Setup](docs/mobile/SMART_PAY_WEVISONE.md) ·
[Evidence](docs/mobile/SMART_PAY_WEVISONE_LOCAL_EVIDENCE_2026-10-25.md).

## Product retail pricing — 2026-10-25 (review branch)

Explicit per-product USD faces replace the discontinuous legacy magnitude rule.
Catalogue and checkout share the schedule; bundle discounts and subscription
faces match it, and credit-package ACP balances are not treated as USD services.
Implementation and verification: [pricing review](docs/PRODUCT_RETAIL_PRICING_2026-10-25.md).
Not merged or deployed; database-backed purchase tests remain unverified locally.

## Street QR attribution — 2026-10-25

[x] Dedicated `/q/street` link, persistent daily counters and five-language admin statistics implemented. Publication authorized by the operator; release requires migration 090, green CI and live redirect verification. Release evidence is recorded in [PR #117](https://github.com/ancapcloud/ancap/pull/117); see [campaign release gate](docs/QR_STREET_CAMPAIGN.md).

## Published baseline — 2026-10-21

`origin/master` `ab32ea0` is deployed. Live `https://ancap.cloud/internal/frontend-build` reports that build id, and `https://ancap.cloud/api/v1/system/health` returned ok. CI for that push passed Docs, Secret Hygiene, CodeQL, Frontend, Backend, Crypto and Deploy. See `MASTER_ROADMAP.md` for the job links. This is live-build evidence, not a funded payment, OCR-provider acceptance or a device/store sign-off.

## Smart Pay documents — published with ab32ea0

Document intake and the reviewed ACP wallet handoff are in the deployed tree. Scanner API tests cover the parser with a stubbed vision provider. A production OCR document and a confirmed ACP transaction are still open. EUR, USD and USDT are not ACP, and fiat conversion is not implemented.

## Stabilization — 2026-10-16

See [verification and the next development plan](docs/PROJECT_STABILIZATION_2026-10-16.md)
for homepage checks, three-peer acceptance, payment-preview and explorer-hostname
fixes, deployment gates and remaining security/mobile release work. The final CI
and deployed build for `ab32ea0` are recorded in `MASTER_ROADMAP.md`. Open
security alerts and the Android API 36 release gate remain.

## Contributor navigation fix — 2026-10-15

PR #93 merged with nested-route section highlighting, including desktop menus and mobile navigation. Current-master frontend tests/build and PR CI passed. Build `5ac4676` is deployed and verified on desktop/mobile. GitHub private vulnerability reporting is enabled; see `SECURITY.md` and [release evidence](docs/NAVIGATION_CONTRIBUTION_RELEASE_2026-10-15.md).

## GitHub product presentation — 2026-10-15

Repository landing refreshed with a product overview, workflow journey, release evidence and contributor navigation. Documentation and GitHub presentation only; deployed application behavior is unchanged. See `MASTER_ROADMAP.md`.

## ACP wallet usability — 2026-10-15

Web wallet hierarchy, balance clarity, reviewed transfers and on-demand services are implemented. Full CI passed; build `f4588a7` is deployed and verified, including five-language/mobile guest checks. [Scope and verification](docs/WALLET_UX_RELEASE_2026-10-15.md). Existing native/consensus/bridge/SACP work is not included.

## Workflow Studio release — 2026-10-15

Implementation and limits: [workflow operations](docs/WORKFLOW_OPERATIONS_RELEASE_2026-10-15.md). Durable schedules, review, delivery, context, versions, bounded trials/batches, API examples and BYOK are implemented. Full CI passed; build `e53f949` is deployed and verified. Release evidence records test counts and remaining dependency findings. External account credentials and private infrastructure are customer supplied; wallet/bridge/consensus/SACP WIP is excluded.

> Status: supporting snapshot | Updated: 2026-05-25
> Last verified: 2026-05-28
> Source of truth: `MASTER_ROADMAP.md`
> Purpose: product/deploy status snapshot. This file is useful for historical and operational context, but execution priority and final truth now live in `MASTER_ROADMAP.md`.
> Fast status index: `docs/STATUS_MATRIX.md`

## Summary

ANCAP moves from a broad AI-native capital allocation platform into a production product where users, crypto teams, creators, and AI agents buy, create, and sell paid AI-workflows for ACP. The product priority is still real LLM execution, ACP-first monetization, proof receipts, realtime statuses, creator publishing, developer/API monetization, and B2B operational controls.

Fixed decisions:

- Primary LLM: Teneta/Claude-compatible Anthropic API.
- Payments: ACP-first. Stripe/fiat stays a later adapter after ACP checkout is stable.
- Roadmap style: production roadmap, not a "build everything" backlog.
- Fallback policy: template output is allowed only as explicitly degraded fallback, never as a hidden premium LLM result.
- AI governance: AI/ISO readiness guidance is tracked in `docs/AI_ISO_GOVERNANCE_NOTES.md`.
- Public trust layer: whitepapers, terms, privacy, and cookie consent are published on the site before broader paid acquisition.

## Snapshot Status

Reality note: this section is a capability snapshot, not a claim that the whole project is release-complete. The main remaining tails are security / CI / prod-hardening, finishing the mobile wallet to a real device-ready release, and monetization depth beyond the first ACP-first loop.

### ACP 210M hard-cap recovery (2026-10-02)
- Pre-recovery chain supply was **832,187,477.05255227 ACP** (three accepted double-spends + synthetic validator outputs). Wallet headlines above 210M mixed that inflation with a stale Redis UTXO index.
- Node now resolves referenced UTXOs, rejects double-spends, and refuses empty-input minting. Miner packs fees only.
- API fail-closes withdrawals unless `gettxoutsetinfo` reports issued = 210M. Bridge proof uses live BSC `totalSupply()` + 999 ACP fee buffer.
- Recovery procedure: `scripts/regenesis-v3-hard-cap.sh`. Incident: `docs/ACP_SUPPLY_INCIDENT_2026-10-02.md`.

### ACP web wallet launch recovery (2026-09-29)
- Balance API/UI partitioned into on-chain / platform ledger / staked / withdrawable / operator live (never design-as-live).
- Address binding history + mobile indexer watchlist + DB-backed tx history + admin rescan.
- ACP RPC admin surface fail-closed without token; prod requires `ACP_RPC_TOKEN`; `/rpc` rate-limited.
- Public `acp1.ancap.cloud` host routing: Hestia IP-bound vhosts rewrite exact `/rpc` (was dead `:18080`) → compose `:8080` via `scripts/ensure-acp1-host-proxy.sh` on every deploy; docker nginx serves `/rpc` + `/healthz` with `X-Ancap-Upstream: acp-rpc`.
- Deposit address `acp1qpj54…` live probe: 0 UTXO / empty txs — no hot→user coin mint without proven reconcile gap.

| Phase | Component | Status |
| --- | --- | --- |
| P0 | Auth rate limiting | DONE |
| P0 | Paid API idempotency/export/totals | DONE |
| P0 | Revenue margin/referral totals | DONE |
| P0 | Admin billing UI | DONE: resilient partial-failure loading + refresh + empty states verified |
| P1 | LLM abstraction and `llm_usage_events` | DONE |
| P1 | Real LLM in paid workflow execution | DONE |
| P2 | Redis-backed rate limits/cache/pubsub | DONE |
| P2 | `/system/health/full` and `/metrics` | DONE |
| P2 | Structured JSON logging | DONE |
| P3 | Workflow run SSE live status | DONE |
| P3 | Notification fanout and SMTP email service | DONE |
| P4 | ACP checkout, creator listing flow, revenue dashboard | DONE |
| P4 | Paid API spend caps, idempotency, CSV export | DONE |
| P5 | PostgreSQL FTS search and analytics dashboard | DONE |
| P5 | Product docs/help center | DONE |
| P5 | AI/ISO governance notes and premium readiness SKU | DONE |
| P5 | Project/ACP whitepapers, legal pages, cookie consent | DONE |
| P6 | Strategy Builder MVP | DONE for current lightweight builder: Suspense-safe, backend-derived strategy metadata, validation hardened; React Flow remains later |
| P6 | Social profiles/follows | PARTIAL: backend and profile pages exist; feed polish remains |
| P6 | Theme toggle and PWA shell | DONE |
| P7 | Audit log viewer | DONE |
| P7 | Organizations/teams | DONE for current stabilization slice: frontend wrappers + detail/member-role flows + tests/build green |
| P7 | Webhooks | DONE for current stabilization slice: frontend wrappers + create/test/rotate/delete + delivery view + tests/build green |
| Deploy | GitHub and production sync | DONE: `origin/master` matches local HEAD, working tree is clean, gitignore updated, push verified |
| Launch | Bridge 1:10 math + fiction trim | DONE 2026-10-11: exchange/catalog/Smart Pay wACP ×10; teleport/Barsuk/dark-matter/time-machine off public surface |

## Immediate Finish Plan

1. ~~Deploy truth + docs sync~~ — **DONE**: git state verified clean, docs audited, stale notes corrected.
2. ~~Fix the remaining deploy-truth blockers~~ — **DONE**: .gitignore updated, `start-claude.bat` added, working tree clean, push verified.
3. Production deploy (run on host):
   - Pull latest on the target server / host clone.
   - Ensure a real absolute `DATABASE_URL` (not insecure local bundled-db default credentials; if it targets the bundled compose `postgres` service — whether via authority host `@postgres:...` or socket/query host `?host=postgres` — it must include the real DB password, not a placeholder-like password), a real non-default `POSTGRES_PASSWORD` for that bundled compose postgres service, plus real random `SECRET_KEY`, `CURSOR_SECRET`, and `CRON_SECRET` values (not placeholder-like strings) are set in the host shell or repo-root `.env` before starting `docker-compose.prod.yml`; when using the bundled compose postgres service, `DATABASE_URL` and `POSTGRES_PASSWORD` must stay in sync, and the compose file now passes `POSTGRES_PASSWORD` through to the API container so the app can enforce that parity at runtime instead of only in helper-script preflight.
   - Use `docs/PRODUCTION_SECRET_BASELINE.md` as the operator-side checklist/evidence format for keeping that state true on future staging/production deploys; on the current host/runtime, the required secret set is already provisioned outside the repo and the prod-like health checks are passing.
   - `docker compose -f docker-compose.prod.yml config --quiet` should now fail immediately if any of those required secrets are unset, without printing resolved secrets.
   - Run `alembic upgrade head`.
   - Run `./scripts/deploy-ancap-cloud.ps1` (or `.sh` on Linux); both helpers now run `docker compose -f docker-compose.prod.yml config --quiet` before build/start, then verify the live proxy path end-to-end via `/api/v1/system/health`, `/api/v1/system/ready`, and `/internal/frontend-build` before declaring success. The `-SkipPostDeployChecks` / `--skip-post-deploy-checks` bypass exists only for controlled staged-test contexts and must stay off for the real host deploy path.
   - Verify `https://ancap.cloud/internal/frontend-build` shows real `NEXT_PUBLIC_APP_BUILD_ID` matching `git rev-parse --short HEAD`.
   - Smoke test `ancap.cloud` routes and API health endpoints.

## Verified runtime truth snapshot (2026-05-23)

Local prod-like stack:
- `http://localhost:8080/` -> `200`
- `http://localhost:8080/api/v1/system/health` -> `200 {"status":"ok"}`
- `http://localhost:8080/openapi.json` -> `200`
- `http://localhost:8080/api/docs` -> `200`
- `http://localhost:8080/api/v1/users/me` -> `401`
- `http://localhost:9080` -> `200`
- Docker containers up: `ancap-proxy-1`, `ancap-frontend-1`, `ancap-api-1 (healthy)`, `ancap-postgres-1 (healthy)`, `ancap-redis-1 (healthy)`, `ancap-acp-node-1`, `searxng`

Production smoke:
- `https://ancap.cloud/` -> `200`
- `https://ancap.cloud/api/v1/system/health` -> `200 {"status":"ok"}`
- `https://ancap.cloud/api/v1/system/health/full` -> `200` with healthy `database`, `redis`, `llm`, and `bridge` checks
- `https://ancap.cloud/internal/frontend-build` -> `200`, route is implemented; **to show real build id** run deploy script on host so `APP_BUILD_ID` is injected as `--build-arg`, and only treat the deploy as successful once that route reports the same build id through the live proxy

Security/truth notes from the same check:
- Local proxy currently returns the desired hardening posture: `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: geolocation=(), microphone=(), camera=()`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
- `infra/nginx/default.conf` now also hides upstream `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` on every proxied location before re-adding the canonical proxy header set, preventing duplicate FastAPI+nginx security headers in the prod-like stack.
- Local live re-check after `nginx -s reload` confirms `/` and `/api/v1/system/health` now return a single canonical header set instead of duplicate upstream+proxy copies.
- Production currently still differs: `https://ancap.cloud/api/v1/system/health` returns stale headers (`X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin`), so ancap.cloud still needs a real deploy/reload of the updated nginx config.
- Static sensitive paths (`/.env`, `/.env.example`, `/.git/config`, `/docker-compose.yml`, `/admin`) returned `404` locally and on production.
- `TRACE /` returned `405` locally and on production.

## Bridge truth snapshot

As of the latest verified runtime check:
- `GET /api/v1/bridge/status` locally and on production shows bridge rail enabled and not paused.
- Reverse public status is no longer `pending-rollout` in runtime; current API behavior exposes:
  - `redeem_available=true` when reserve health is not critical
  - `redeem_mode="live"`
- Runtime code in `app/api/routers/bridge_rail.py` explicitly states that the `BSC -> ACP` redeem path is live with funded reserve and automated payout processing.
- Therefore any docs still saying public reverse status must remain `pending-rollout` are stale and must be corrected.

## LLM Provider Reliability (DONE ✅)

All Phase 3 items complete:
- Failure taxonomy: unavailable / invalid_model / auth_error / balance_error / timeout / unknown
- Provider health in `/system/health/full` (probe_status, probe_error)
- LLM usage events with provider_status, failure_reason, retry_count, fallback_mode
- Retry with exponential backoff (max_retries=2)
- Degraded receipts when template fallback used
- Owner dashboards surface degraded runs

## AI / ISO Governance Track (DONE ✅)

All Phase 4 items complete:
- AI system cards for premium governance workflows (`ai_system_card` in WorkflowTemplatePublic)
- Degraded-output filters in owner dashboards (`degraded_run`, `degraded_reason`)
- Evidence export per paid workflow run (`GET /workflow-store/runs/{id}/evidence-export`)
- Full ISO/AI governance notes in `docs/AI_ISO_GOVERNANCE_NOTES.md`

## Public APIs And Interfaces

Available or in progress:

- `GET /system/health/full`
- `GET /metrics`
- `GET /workflow-store/runs/{id}/events`
- `GET /search`
- `GET/POST /webhooks`
- `GET /webhooks/{id}/deliveries`
- `GET /webhooks/{id}/deliveries/{delivery_id}`
- `POST /webhooks/{id}/deliveries/{delivery_id}/replay`
- `POST /webhooks/{id}/test`
- `GET/POST /organizations`
- `GET/PATCH /organizations/{id}`
- `GET/POST /organizations/{id}/members`
- `GET /organizations/{id}/audit`
- `GET /organizations/{id}/audit/export`
- `POST/GET/DELETE /organizations/{id}/api-keys`
- `GET /admin/audit-log`
- `GET /bridge/admin/snapshots`
- `GET /bridge/admin/alerts`

Frontend routes currently verified locally/build-safe:

- `/ai/workflows`
- `/billing`
- `/developers`
- `/developers/webhooks`
- `/organizations`
- `/organizations/[id]`
- `/strategy-builder`
- `/dashboard/analytics`
- `/proof-center`

## Test Plan

Current test status (2026-05-24):
- `pytest -q` -> **258 passed, 3 skipped** ✅
- `npm test --workspaces --if-present` (mobile SDK) -> **56 tests across 5 packages** ✅ (added `wallet-service` unit tests)
- `npx tsc -p apps/acp-wallet-expo/tsconfig.json --noEmit` -> ✅

All backend phases green. Mobile SDK TypeScript clean.

Production smoke targets to keep using:

- `https://ancap.cloud/`
- `https://ancap.cloud/ai/workflows`
- `https://ancap.cloud/billing`
- `https://ancap.cloud/developers`
- `https://ancap.cloud/developers/webhooks`
- `https://ancap.cloud/organizations`
- `https://ancap.cloud/strategy-builder`
- `https://ancap.cloud/proof-center`
- `https://ancap.cloud/aeterna`
- `/api/v1/system/health`
- `/api/v1/system/health/full`
- `/api/v1/metrics`
- `/internal/frontend-build`

## Later Expansion

- Replace the lightweight Strategy Builder with a React Flow canvas once the current builder and version API are stable.
- Add Playwright smoke to CI for buyer, creator, developer, webhooks, organizations, and receipt flows (Phase 7).
- Organizations-owned API keys [DONE: POST/GET/DELETE /organizations/{id}/api-keys].
- Signed webhook retry dashboard with replay controls [DONE: GET /webhooks/{id}/deliveries/{id}, POST /webhooks/{id}/deliveries/{id}/replay].
- Consider fiat/Stripe only after ACP checkout, receipts, and creator payouts are stable.
- **Securities intake** (securities / promissory notes / shares) — org treasury register, review, custody stub, haircut pledge to ACP escrow. Track: docs/SECURITIES_INTAKE_ROADMAP.md · Master priority **R9** · Phases S0–S5. Start after org identity + ACP checkout are stable; MVP = S1+S2.
- **Apple Watch employee fleet** — 3 watches per worker (different bands), heart-rate sync via HealthKit/watchOS, mandatory charge/rotation windows. Track: docs/mobile/APPLE_WATCH_EMPLOYEE_FLEET.md · Master **R10** · Mobile Phase **5.6**. Consent-gated; feature flag pple_watch_vitals.
- **Orbital ANCAP datacenters / SpaceX encrypted sats** — sealed edge nodes via SpaceX rideshare/manifest, then future **ANCAP datacenters in space** (X6–X7 constellation). Track: docs/SPACEX_SATELLITE_ENCRYPTED_SERVERS_ROADMAP.md · Master **R11** · Phases X0–X7. Long-horizon; does not block Phase 6.
- **Full decentralization** — multi-operator ACP mesh, federated API/read plane, attested edge (ground → orbital), operator exit. Track: docs/FULL_DECENTRALIZATION_ROADMAP.md · Master **R14** · Phases D0–D5. Complements R11; does not block Phase 6.
- **AETERNA longevity marketplace** — DNA vault + Sequencing.com-style import + ACP-paid genomic/longevity consult workflows (1,000,000 ACP) + **15-axis molecular aging profile** (blood-RNA / PCR panel metadata; configuration of aging, not one bio-age number) + **partial mRNA-reprogramming consult** (Daewoong eTurna USPTO notice-of-allowance literacy as of 11 Sep 2026; not an approved drug) + stem-cell organ print (250,000 ACP / organ, wisdom-tooth DPSC fallback, licensed bioreactor partner only) + **veterinary organ rails** (feline tissue cryoconservator-restorer 75,000 ACP; canine VET REGEN POD 180,000 ACP; conceptual partner architecture, licensed veterinarian only; `/legal/vet-regen`) + **Vinci light chamber** (48,000 ACP photobiomodulation / LED session protocol; Leonardo sunlight-health literacy; licensed phototherapy partner only; no safe-tanning or CE/FDA device claim; `/legal/light-chamber`) + **microwave body contouring** (52,000 ACP contact-cooled 2.45 / 5.8 GHz ISM applicator; licensed aesthetic/dermatology partner only; not liposuction; no CE/FDA or guaranteed fat-loss claim; `/legal/body-contouring`) + **BioFusion micromanipulation chamber** (88,000 ACP IVF/ICSI / plant pollination / BSL-lab partner brief; not a fertility clinic; `/legal/biofusion`) + **wisdom-tooth DPSC biomaterial** (65,000 ACP licensed bioreactor construct, not a full organ; `/legal/dpsc`) + **Vascular Care+** (54,000 ACP anhydrous N2+O2 + light-wave; licensed phlebology/aesthetic partner only; `/legal/vascular-care-plus`) + **Vascular Care** (58,000 ACP ultrasound/RF/thermal; `/legal/vascular-care`) + **needle-free transdermal pistol** (46,000 ACP aerosol + carrier gas; licensed clinic partner only; `/legal/transdermal`) + **M-receptor delivery subscription** (12,000 ACP / month; patch / iontophoresis / inhaler / vagus-adjacent neuromodulation; licensed clinic retainer only; `/legal/m-receptor`) + **artificial oxygen carrier** (92,000 ACP hemoglobin-vesicle / PFC-emulsion architecture literacy; licensed bioreactor / transfusion-medicine partner only; not a blood product; `/, synthetic blood / Black Mamba architecture (98,000 ACP multi-layer HBOC/PFC + modified peptide literacy; licensed bioreactor partner only; /legal/synthetic-blood-mamba)legal/oxygen-carrier`). Track: docs/AETERNA_LONGEVITY_MARKETPLACE_ROADMAP.md · Master **R12** · Phases A0–A5. No DIY CRISPR / LNP recipes; no institute affiliation claims; does not block Phase 6.
- **Lunar land trading** — ACP-settled selenographic parcel registry + interest desk with NASA–IBM Lunar Foundation Model science themes (ice / volcanism / crater). Track: docs/LUNAR_LAND_TRADING_ROADMAP.md · Master **R13** · Phases L0–L4. Speculative registry claims only (Outer Space Treaty disclaimer); does not block Phase 6.
- **Embodied AI security** — open humanoid / VLA models (e.g. UnifoLM-WLA-1.0) stay off settlement hosts; `FF_EMBODIED_ADAPTER` default false; public status `GET /v1/embodied-ai/security`; controls in `docs/EMBODIED_AI_SECURITY_CONTROLS.md`.
- **Crypto Benchmark Library (QOBLIB-style)** — public scorecard for ACP/wACP/sACP rails vs published baselines; `GET /v1/crypto/benchmark` · `/reserves` · `docs/CRYPTO_BENCHMARK_LIBRARY.md`. Snapshot-backed reserve proof + stale/mismatch transparency on public surfaces.

2026-11-09 [x] Local OpenClaw/Hermes commit audit and acceptance repair: reject
unsupported generated changes, preserve current production behavior, require
failing-baseline regression proof and add Windows coordination CI. Exact amount
precision fixed. See docs/AGENT_INTEGRATION_2026-11-09.md. No deployment.

2026-11-09 [x] deployment 7f0e085 recovered via Actions retry after transient host
nginx 404 immediately after reload; live health/readiness and build verified.
Host RPC smoke hardening and regression evidence: docs/DEPLOY_RECOVERY_2026-11-09.md.

- [~] SEO 29.12 — главная, FAQ, Schema.org и sitemap проверены локально. После публикации проверить Cloudflare Managed robots.txt, Search Console, мобильный LCP и повторный аудит PromoPilot.
- [~] PromoPilot 1441 — карта отправлена в Search Console. Проверить 21 образец из API и почтовые ссылки после выпуска.
- [x] PromoPilot 1441 — после выпуска f7c9947 проверены 21 пример отчёта, главная и цены. Все вернули 200. Bot Preference Sync отключён, карта отправлена. Аудит 1442 — 44/100.
- [~] PromoPilot 1442 — проверить после выпуска метаданные проектов и пакетов, мобильную скорость и замечания роботов. Сохранить noindex для закрытых разделов.
