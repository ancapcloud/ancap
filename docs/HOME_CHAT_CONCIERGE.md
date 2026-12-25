# Homepage concierge — 2026-11-01

## Marketplace answers — 2026-12-23

- Ask ANCAP prefers a published marketplace listing. Production catalog currently lists local `qwen2.5:3b` and `qwen2.5:1.5b`; the chat prefers `qwen2.5:3b` when that listing is eligible.
- Questions about free computer help or connect-earn are answered from the on-site guide immediately. Computer help is free at `/computer-help`. Connect and earn is `/connect-earn`. Public chat stays free. `1 EUR = 100 ACP`. Compute payout stays 95/5.
- The visitor is never charged. After a marketplace model actually answers, ancap.cloud pays the seller the marketplace provider share: listing EUR price × 100 ACP, then the existing 10% AI allocation. At the current `0.01` EUR listing that reward is `0.90` ACP. The transfer is a recorded platform ledger expense, the same way other promotional payouts debit the system account. `1 EUR = 100 ACP` is unchanged.
- The platform reward is paid only for a successful marketplace reply. If no marketplace listing can answer, the previous OpenRouter free path is used and no marketplace reward is paid.
- Guests get 1000 answers per UTC day without signing in. The cap is counted by visitor IP and by an HttpOnly guest cookie, so the 1001st answer asks the visitor to sign in even if the client IP changes during the session. Signed-in accounts get 1000 answers per UTC day. The same caps apply to marketplace and fallback answers. A per-IP request cap of 1000 per day matches the guest quota, so one guest is not stopped earlier by the IP window. The site-wide daily request cap is off.
- Marketplace models use the same read-only lookup loop as the OpenRouter path. Tool JSON such as `{"tool":"platform_guide"}` is not returned to the visitor. If the marketplace model still cannot produce a normal answer, chat falls back to OpenRouter and no marketplace reward is paid.
- Local marketplace prompts already include the read-only catalog notes and ask for a normal visitor answer. They do not tell `qwen2.5:3b` to reply only with tool JSON. Packed marketplace prompts stay within the 2000-character local worker limit, including the free computer-help and `/connect-earn` facts. Each marketplace invoke is capped so a leftover tool lookup plus fallback still fits the browser timeout. A previous local-guide reply may pin `session_model` to `ancap/guide`; the next turn accepts that pin and continues.
- Per-IP chat requests stay limited. The site-wide daily cap applies to the OpenRouter fallback only. After that cap, a published marketplace listing can still answer. If no marketplace listing can answer either, the API returns the local on-site guide instead of HTTP 429.
- Marketplace answers use the paid-call flag only when it is already on. `FF_EMBODIED_ADAPTER` stays off.
- Marketplace attempts are capped so a slow or failed listing falls through before the browser wait looks hung.
- A local listing answers when its consented node can host the model, or when consented nodes together have enough measured spare RAM to run that same model as layer shards. Eligible listings still prefer lower latency. A sharded run returns one short answer from the last shard. If a shard drops, chat does not invent a result and uses the free OpenRouter path. The free fallback keeps enough time for a slow valid reply; the old 22s / 8s caps returned the busy on-site guide instead.

Local implementation inspired by Starli's bounded evidence/action/result pattern.

- Existing modes, five languages, free-only model routing and response fields stay intact.
- A model can request one validated read-only `search_workflows` or `platform_guide` lookup, then must answer. No shell, arbitrary URLs, account access or side effects.
- Workflow search reads active local templates, ranks search terms, and returns at most five entries with catalog-converted prices, outputs and existing run links. Checkout remains authoritative.
- Lookup actions stay allowlisted. JSON answers that are not tool calls are shown as normal replies. Repeated lookups return the local on-site guide instead of an empty failure.
- One wall-clock deadline covers model selection, catalog loading, fallback and the optional follow-up. Each OpenRouter attempt is capped so fallbacks can run. At most five fallback candidates plus one successful lookup continuation. If every free model is busy or the deadline hits, the API returns a local guide reply instead of 502/429.
- Successful concrete fallback candidates are reported accurately. Missing concrete router identity stays `openrouter/free`, without inventing a model.
- Prompt includes EUR pricing, ACP accounting and rACP equivalent policy. History remains limited to eight supplied messages, with no new anonymous chat storage.

Validation: 20 tests passed across `tests/api/test_home_chat.py` and
`tests/unit/test_text_security_regressions.py` using Python 3.11 with repository runtime dependencies.
Includes tool allowlist, catalog output, repeated lookup bound, total deadline,
malformed provider payloads, model fallback identity and existing API regressions.

Limitations: no live-provider evaluation or deployment performed. Free models may
ignore lookup instructions; grounding instructions reduce hallucinations but do
not constitute semantic verification of every answer. Search is lexical, so a
visitor may need to clarify terms. No persistent memory beyond submitted history.
