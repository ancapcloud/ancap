# Security CI repair — 2026-12-07

## Diagnosed failures

Scheduled Crypto CI run 47852856031 failed after new security advisories were
published; its contract and crypto tests still passed.

- Rust audit: serde_json 1.0.150 is affected by RUSTSEC-2026-0649 and
  RUSTSEC-2026-0650. All four workspace consumers now require 1.0.157 or newer,
  and the lock resolves 1.0.157. The yanked pin-project-lite 0.2.17 lock entry
  is replaced with 0.2.19.
- rACP operator audit: ws 8.22.1 is affected by GHSA-37g9-w4hg-h9qr. The override
  now requires ^8.23.1. ethers remains on version 6; no forced downgrade,
  ignored advisory or lowered audit threshold is used.
- Dependency PRs #170/#171 fail Expo doctor because current SDK compatibility
  expects Expo ~58.1.1, file-system ~58.0.16, location ~58.0.24 and router
  ~58.0.34. Both root and app Expo dependencies are aligned accordingly.

## Related security updates

Integrates reviewed dependency updates from #168/#170/#171: minimatch 11.0.10
for frontend/mobile and ws 7.5.14 for the mobile dependency tree. Applies the
filelock 4.3.0 update from #169 using PyPI-verified wheel/source hashes while
preserving the existing colorama pin needed by Windows development tooling.
The upstream PR's unrelated removal of colorama is intentionally excluded.

Fresh npm audits also identify cross-spawn command-injection advisories,
the frontend ws dependency, mobile terser sourcemap disclosure and the obsolete
ESLint 8 cache/glob chain. Overrides resolve cross-spawn 7.1.2, ws 8.23.1 and
terser 5.51.4; ESLint 9.39.5 removes the vulnerable cache dependency while
remaining compatible with Next.js 15 and the existing rules. Next.js 16/ESLint
10 migration is separate; upstream lint-tool deprecation notices remain visible.

## Acceptance evidence

Rust default/PQC and classical-only tests, including identity/keystore and JSON
transport compatibility, pass locally. Cargo audit reports no vulnerabilities
and no yanked packages; six existing unmaintained-package warnings remain
visible, as documented in the November 30 release. Operator tests and contract
compilation pass without broadcasting transactions; npm audit reports zero
operator vulnerabilities. The Windows symlink test skips when the OS privilege
is unavailable; Linux CI runs that test normally.

Frontend lint, 142 tests plus five security checks, and TypeScript pass locally.
Mobile TypeScript, 352 application/SDK tests plus 18 security checks and Expo
doctor 19/19 pass. Frontend and mobile npm audits report zero vulnerabilities.
Five dependency-management/portable-provenance tests pass. Linux CI additionally
validates production Rust 1.88, the full node/FFI/wallet suites, Android export,
backend tests, container builds and browser E2E.

Current exact-head acceptance is recorded by the pull-request checks and the
latest master runs under <https://github.com/ancapcloud/ancap/actions>.
Deployment acceptance is tracked separately by the deployment workflow there.
Local OpenClaw/Hermes remain stopped under the November 24 operator instruction.
