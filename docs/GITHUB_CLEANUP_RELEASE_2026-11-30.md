# GitHub cleanup release — 2026-11-30

## Scope and acceptance

The release integrates the reviewed November 21 controller changes, dependency
updates from PRs #163/#165 and the safe fixes from the stopped agent branches.
OpenClaw and Hermes remain stopped; runtime/STOP and disabled startup tasks are
operator controls, not deployment blockers or permission to restart agents.

- [x] Local controller tests: 62 passed.
- [x] Webhook URL, portable-source provenance and release-gate tests: 19 passed.
- [x] Frontend: 142 tests, TypeScript and five security checks passed; npm audit
  reports zero vulnerabilities.
- [x] Mobile: 352 application/SDK tests, 18 security checks and TypeScript passed;
  Expo dependencies aligned to 58.1, doctor 19/19; npm audit reports zero vulnerabilities.
- [x] Rust crypto default/PQC and classical-only tests passed, including RFC 8032
  seed/public-key/signature compatibility. Enabling AVX2 fails closed.
- [x] Cargo audit reports zero vulnerabilities without advisory ignores.
- [x] All 21 exact-head pull-request checks passed; no unresolved review threads.
- [x] PR #166 merged as 81eaf919; dependency PRs #163/#165 superseded and closed.
- [x] Rechecked GitHub after merge: zero open Dependabot alerts and open PRs.

Pull-request acceptance: <https://github.com/ancapcloud/ancap/pull/166>.
Production acceptance is recorded separately by the latest full deployment in
<https://github.com/ancapcloud/ancap/actions/workflows/deploy-ancap-cloud.yml>.
It requires matching-master CI, successful image builds and migrations, service
readiness and matching `/internal/frontend-build` provenance. The live workflow
result is the authority for deployment status, rather than a pre-deploy checkbox.

## Security changes

Next.js 15.5.29 and i18next 26.3.4 address the four open dependency alerts.
curve25519-dalek is unified at 5.1.0 with ed25519-dalek 3; url is 2.5.9.
Existing public RNG and key-seed behavior are preserved.

RUSTSEC-2026-0593 has no upstream pqcrypto-dilithium fix. The private, documented
portable fork compiles only the unaffected PQClean CLEAN implementations; AVX2
and NEON implementations are absent and enabling their features is rejected.
Published-archive checksum, upstream revision and per-file source hashes are
retained and tested. Cargo audit cannot evaluate local fork code, so its clean
result is supplemented by source provenance checks and algorithm tests. This
does not claim a migration from legacy Dilithium to standardized ML-DSA.

Six existing maintenance warnings remain: basic-toml, bincode, chrono, paste,
pqcrypto-internals and pqcrypto-traits. They are not ignored. Replacement needs
separate compatibility work; a green vulnerability audit is not a claim that
all dependencies are actively maintained.

## Agent commit disposition

Reviewed heads: Hermes 8125ad32; OpenClaw 0b76cc16. Original branches and rejected
commits are preserved for inspection; they are not blanket-merged.

Accepted Hermes 6370ad60: reject webhook port zero. Rejected a31defbb (existing
JSON-object validation already rejects invalid input; changed byte decoding),
c3725a38 (existing negative-reserve rejection), 18d09364 (existing negative
amount rejection), and 8125ad32 (unsupported WebID parser exception change).

Accepted OpenClaw 347446a5/f3fd0a44: malformed MetaMask chain inputs.
Accepted 7f5f6330/429848be explorer slash/whitespace handling, then replaced
repeated slash matching with a linear trim. Reimplemented 0de70357 as complete
hex chain-ID validation rather than a numeric-string-only exception.

Rejected 6dbebdd5 (changes Robinhood chain 4663 to Ethereum), be779e13 (permits
zero-value transfers), 3714a516/2bd17bdc/0b76cc16 (reject legitimate same-origin
paths containing HTTP text), 0ae0a8b2 (rejects valid zero representations), and
dcdf25bd (masks invalid monetary values as zero). Deferred 8f2d0c52/52fb11be:
unsubstantiated case/trailing-slash route behavior changes.

Regression tests preserve the chain identifier, positive-transfer requirement,
legitimate auth return paths and complete malformed-chain rejection.

Historical failed runs and archived branches are retained. Release acceptance
means current checks and deployment pass, alerts are rechecked and superseded
open PRs are reconciled; it does not erase the audit trail.
