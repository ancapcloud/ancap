# Google sign-in

ANCAP login and registration keep the existing email/password and EVM wallet flows. Google is the additional identity provider offered on `/login` and `/register`. It uses the same `users` table, the same `ancap_token` session cookie, and the same ACP wallet creation path used at password signup.

Twitter/X is not part of the login or register user flow. Unused Twitter start/callback routes, if still present, stay fail-closed when Twitter credentials are missing and are not linked from the UI.

## Fail-closed behaviour

If the Google client id or secret is missing, `GET /v1/auth/oauth/google/start` redirects back to `/login?oauth_error=not_configured`. The API does not start a half-configured OAuth dance. The Google button on the login and register pages shows that Google sign-in is not configured.

`GET /v1/auth/oauth/providers` reports `{ "google": { "configured": false } }` until both Google values are present. The UI reads only the Google status.

## Operator secrets (never commit)

Set these on the API host / production `.env`. Do not paste values into chat or the repository.

| Variable | Purpose |
| --- | --- |
| `GOOGLE_OAUTH_CLIENT_ID` | Google OAuth web client id |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google OAuth web client secret |
| `OAUTH_CALLBACK_BASE_URL` | Public API origin. Production: `https://api.ancap.cloud` |
| `PUBLIC_APP_URL` | Frontend origin used after callback. Production: `https://ancap.cloud` |

`docker-compose.prod.yml` passes these through to the API container. After adding them, run `alembic upgrade head` (revisions `118_oauth_identities` and `119_oauth_encrypt_at_rest`) and restart the API.

OAuth storage encryption uses the existing `SECRET_KEY` through `resolve_secret_material` / `resolve_pepper`. Production fails closed if `SECRET_KEY` is missing. Do not invent a separate production key in the repository.

## Stored OAuth fields

| Field | Storage |
| --- | --- |
| Provider name (`google`) | plaintext label |
| Provider subject | HMAC lookup hash + AES-GCM ciphertext |
| Provider email on the identity row | AES-GCM ciphertext |
| OAuth `state` | SHA-256 hash only |
| PKCE `code_verifier` | AES-GCM ciphertext |
| Wallet-reveal ticket | SHA-256 hash only |
| Wallet-reveal mnemonic | AES-GCM ciphertext |
| Session | signed JWT in the HttpOnly `ancap_token` cookie; not stored as an OAuth table row |

The account email on `users.email` stays in the existing account table, same as password signup. Placeholder mailboxes no longer embed the provider subject.

## Provider console redirect URI

Google authorized redirect URI:

- `https://api.ancap.cloud/v1/auth/oauth/google/callback`

## What the operator must still create

This Google Cloud app does not exist until the operator creates it. Do not paste the resulting client values into chat or git.

Google Cloud:

1. Create or select a Google Cloud project.
2. Configure the OAuth consent screen.
3. Create an OAuth 2.0 Client ID of type Web application.
4. Add authorized JavaScript origin `https://ancap.cloud`.
5. Add authorized redirect URI `https://api.ancap.cloud/v1/auth/oauth/google/callback`.
6. Put the client id and client secret on the API host as `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`.

Local development uses the API origin that served `/start`, unless `OAUTH_CALLBACK_BASE_URL` is set.

## Account mapping

- A returning Google subject signs into the already linked ANCAP user.
- A verified Google email that matches an existing ANCAP account links that identity to the existing user. Unverified emails are not used for linking.
- A new identity creates a normal `users` row, an ACP wallet, anti-sybil evaluation, and the welcome grant when allowed.
- If Google does not return a verified email, ANCAP stores a local placeholder `*@oauth.ancap.local`. Those addresses cannot receive system mail.
