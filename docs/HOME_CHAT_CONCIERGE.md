# Homepage concierge — 2026-11-01

## Search chat — 2026-12-23

- When `OPENROUTER_API_KEY` is set, homepage chat prefers the newer free model `z-ai/glm-5.3:free`. The key stays on the server.
- Live facts come from a self-hosted SearXNG instance. Production compose runs that instance on the internal Docker network at `http://searxng:8080`. The API accepts only a controlled host (`searxng`, loopback, or `host.docker.internal`). Public SearXNG instances are rejected. Search needs no API key.
- Search is bounded: one lookup per reply, at most three results, safe search on, and a short timeout. If SearXNG is down or unset, the same newer model answers without search.
- If the search path cannot answer, chat falls back to a published marketplace listing (`qwen2.5:3b` / `qwen2.5:1.5b`) and then to the previous free OpenRouter path. Marketplace answers can also receive the same SearXNG notes.
- Ordinary lawful questions should be answered directly. Safety refusals remain for illegal activity, sexual content involving minors, weapons, and other harmful requests. No jailbreak or uncensored system prompt is used.
- Visitors are still not charged. Guest and signed-in caps stay 1000 answers per UTC day. `1 EUR = 100 ACP`. `FF_EMBODIED_ADAPTER` stays off.

## Marketplace answers — 2026-12-23

- Marketplace listings remain available as fallback. Production catalog currently lists local `qwen2.5:3b` and `qwen2.5:1.5b`.
- The visitor is never charged. After a marketplace model actually answers, ancap.cloud pays the seller the marketplace provider share: listing EUR price × 100 ACP, then the existing 10% AI allocation. At the current `0.01` EUR listing that reward is `0.90` ACP. The transfer is a recorded platform ledger expense, the same way other promotional payouts debit the system account. `1 EUR = 100 ACP` is unchanged.
- The platform reward is paid only for a successful marketplace reply. If no marketplace listing can answer, the previous OpenRouter free path is used and no marketplace reward is paid.
- Guests get 1000 answers per UTC day without signing in. The cap is counted by visitor IP and by an HttpOnly guest cookie, so the 1001st answer asks the visitor to sign in even if the client IP changes during the session. Signed-in accounts get 1000 answers per UTC day. The same caps apply to marketplace and fallback answers. A per-IP request cap of 1000 per day matches the guest quota, so one guest is not stopped earlier by the IP window. The site-wide daily request cap is off.
- Marketplace models use the same read-only lookup loop as the OpenRouter path. Tool JSON such as `{"tool":"platform_guide"}` is not returned to the visitor. If the marketplace model still cannot produce a normal answer, chat falls back to OpenRouter and no marketplace reward is paid.
- Local marketplace prompts already include the read-only catalog notes and ask for a normal visitor answer. They do not tell `qwen2.5:3b` to reply only with tool JSON. Each marketplace invoke is capped so a leftover tool lookup plus fallback still fits the browser timeout. A previous local-guide reply may pin `session_model` to `ancap/guide`; the next turn accepts that pin and continues.
- Per-IP chat requests stay limited. The site-wide daily cap applies to the OpenRouter fallback only. After that cap, a published marketplace listing can still answer. If no marketplace listing can answer either, the API returns the local on-site guide instead of HTTP 429.
- `FF_AI_PAID_CALLS`, `FF_COMPUTE_ORDERS` and `FF_EMBODIED_ADAPTER` are not enabled by this change. Marketplace answers use the paid-call flag only when it is already on.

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
