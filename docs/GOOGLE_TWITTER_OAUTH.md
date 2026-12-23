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

`docker-compose.prod.yml` passes these through to the API container. After adding them, run `alembic upgrade head` (revision `118_oauth_identities`) and restart the API.

## Provider console redirect URIs

Google authorized redirect URI:

- `https://api.ancap.cloud/v1/auth/oauth/google/callback`

X / Twitter callback URL:

- `https://api.ancap.cloud/v1/auth/oauth/twitter/callback`

Local development uses the API origin that served `/start`, unless `OAUTH_CALLBACK_BASE_URL` is set.

## Account mapping

- A returning Google or Twitter/X subject signs into the already linked ANCAP user.
- A verified provider email that matches an existing ANCAP account links that identity to the existing user. Unverified emails are not used for linking.
- A new identity creates a normal `users` row, an ACP wallet, anti-sybil evaluation, and the welcome grant when allowed.
- If the provider does not return a verified email, ANCAP stores a local placeholder `*@oauth.ancap.local`. Those addresses cannot receive system mail.

Twitter/X email requires the `users.email` scope and confirmed-email access on the X app. Without it, X login still works with a placeholder mailbox.
