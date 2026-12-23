# Google and Twitter/X sign-in

ANCAP login and registration keep the existing email/password and EVM wallet flows. Google and Twitter/X are additional identity providers on the same `users` table, the same `ancap_token` session cookie, and the same ACP wallet creation path used at password signup.

## Fail-closed behaviour

If a provider client id or secret is missing, `GET /v1/auth/oauth/{provider}/start` redirects back to `/login?oauth_error=not_configured`. The API does not start a half-configured OAuth dance.

`GET /v1/auth/oauth/providers` reports `{ "google": { "configured": false }, "twitter": { "configured": false } }` until both values for that provider are present.

## Operator secrets (never commit)

Set these on the API host / production `.env`. Do not paste values into chat or the repository.

| Variable | Purpose |
| --- | --- |
| `GOOGLE_OAUTH_CLIENT_ID` | Google OAuth web client id |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google OAuth web client secret |
| `TWITTER_OAUTH_CLIENT_ID` | X / Twitter OAuth 2.0 client id |
| `TWITTER_OAUTH_CLIENT_SECRET` | X / Twitter OAuth 2.0 client secret |
| `OAUTH_CALLBACK_BASE_URL` | Public API origin. Production: `https://api.ancap.cloud` |
| `PUBLIC_APP_URL` | Frontend origin used after callback. Production: `https://ancap.cloud` |

`docker-compose.prod.yml` passes these through to the API container. After adding them, run `alembic upgrade head` (revisions `118_oauth_identities` and `119_oauth_encrypt_at_rest`) and restart the API.

OAuth storage encryption uses the existing `SECRET_KEY` through `resolve_secret_material` / `resolve_pepper`. Production fails closed if `SECRET_KEY` is missing. Do not invent a separate production key in the repository.

## Stored OAuth fields

| Field | Storage |
| --- | --- |
| Provider name (`google` / `twitter`) | plaintext label |
| Provider subject | HMAC lookup hash + AES-GCM ciphertext |
| Provider email on the identity row | AES-GCM ciphertext |
| OAuth `state` | SHA-256 hash only |
| PKCE `code_verifier` | AES-GCM ciphertext |
| Wallet-reveal ticket | SHA-256 hash only |
| Wallet-reveal mnemonic | AES-GCM ciphertext |
| Session | signed JWT in the HttpOnly `ancap_token` cookie; not stored as an OAuth table row |

The account email on `users.email` stays in the existing account table, same as password signup. Placeholder mailboxes no longer embed the provider subject.

## Provider console redirect URIs

Google authorized redirect URI:

- `https://api.ancap.cloud/v1/auth/oauth/google/callback`

X / Twitter callback URL:

- `https://api.ancap.cloud/v1/auth/oauth/twitter/callback`

## What the operator must still create

These apps do not exist until the operator creates them. Do not paste the resulting client values into chat or git.

Google Cloud:

1. Create or select a Google Cloud project.
2. Configure the OAuth consent screen.
3. Create an OAuth 2.0 Client ID of type Web application.
4. Add authorized JavaScript origin `https://ancap.cloud`.
5. Add authorized redirect URI `https://api.ancap.cloud/v1/auth/oauth/google/callback`.
6. Put the client id and client secret on the API host as `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`.

X developer portal:

1. Create a Project and App with OAuth 2.0 enabled.
2. Set the app type to Web App / automated app or bot, confidential client.
3. Add callback URL `https://api.ancap.cloud/v1/auth/oauth/twitter/callback`.
4. Enable Tweet Read, Users Read, and request confirmed email if linking by email is required.
5. Put the client id and client secret on the API host as `TWITTER_OAUTH_CLIENT_ID` and `TWITTER_OAUTH_CLIENT_SECRET`.

Local development uses the API origin that served `/start`, unless `OAUTH_CALLBACK_BASE_URL` is set.

## Account mapping

- A returning Google or Twitter/X subject signs into the already linked ANCAP user.
- A verified provider email that matches an existing ANCAP account links that identity to the existing user. Unverified emails are not used for linking.
- A new identity creates a normal `users` row, an ACP wallet, anti-sybil evaluation, and the welcome grant when allowed.
- If the provider does not return a verified email, ANCAP stores a local placeholder `*@oauth.ancap.local`. Those addresses cannot receive system mail.

Twitter/X email requires the `users.email` scope and confirmed-email access on the X app. Without it, X login still works with a placeholder mailbox.
