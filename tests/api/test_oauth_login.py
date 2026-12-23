"""Google and Twitter/X OAuth against the existing user/session system."""
import uuid
from urllib.parse import parse_qs, urlparse

from app.api.routers import auth as auth_router
from app.config import get_settings
from app.services.oauth_login import OAuthProfile
from tests.conftest import unique_email


def _configure_google(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_oauth_client_id", "test-google-id")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "test-google-placeholder")
    monkeypatch.setattr(settings, "oauth_callback_base_url", "https://api.ancap.cloud")
    monkeypatch.setattr(settings, "public_app_url", "https://ancap.cloud")


def _configure_twitter(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "twitter_oauth_client_id", "test-twitter-id")
    monkeypatch.setattr(settings, "twitter_oauth_client_secret", "test-twitter-placeholder")
    monkeypatch.setattr(settings, "oauth_callback_base_url", "https://api.ancap.cloud")
    monkeypatch.setattr(settings, "public_app_url", "https://ancap.cloud")


def _session_headers(response) -> dict[str, str]:
    token = response.cookies.get("ancap_token")
    if not token:
        cookie = response.headers.get("set-cookie", "")
        marker = "ancap_token="
        start = cookie.find(marker)
        assert start >= 0, cookie
        token = cookie[start + len(marker) :].split(";", 1)[0]
    return {"Authorization": f"Bearer {token}"}


def test_oauth_providers_fail_closed_when_unconfigured(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_oauth_client_id", "")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "")
    monkeypatch.setattr(settings, "twitter_oauth_client_id", "")
    monkeypatch.setattr(settings, "twitter_oauth_client_secret", "")
    r = client.get("/v1/auth/oauth/providers", headers={"Authorization": ""})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["google"]["configured"] is False
    assert data["twitter"]["configured"] is False


def test_oauth_start_redirects_when_google_is_not_configured(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_oauth_client_id", "")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "")
    monkeypatch.setattr(settings, "public_app_url", "https://ancap.cloud")
    r = client.get(
        "/v1/auth/oauth/google/start?next=/dashboard",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert r.status_code == 302, r.text
    location = r.headers["location"]
    assert location.startswith("https://ancap.cloud/login?")
    assert "oauth_error=not_configured" in location
    assert "provider=google" in location


def test_oauth_start_requires_both_google_client_values(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_oauth_client_id", "test-google-id")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "")
    monkeypatch.setattr(settings, "public_app_url", "https://ancap.cloud")
    r = client.get("/v1/auth/oauth/google/start", headers={"Authorization": ""}, follow_redirects=False)
    assert r.status_code == 302
    assert "oauth_error=not_configured" in r.headers["location"]


def test_google_oauth_creates_user_and_session(client, monkeypatch):
    _configure_google(monkeypatch)
    email = unique_email()
    subject = f"google-sub-{uuid.uuid4().hex}"

    async def _profile(**kwargs):
        return OAuthProfile("google", subject, email, True, "Google User")

    monkeypatch.setattr(auth_router, "fetch_oauth_profile", _profile)

    start = client.get(
        "/v1/auth/oauth/google/start?next=/wallet/acp",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert start.status_code == 302, start.text
    parsed = urlparse(start.headers["location"])
    assert parsed.netloc == "accounts.google.com"
    state = parse_qs(parsed.query)["state"][0]
    assert parse_qs(parsed.query)["redirect_uri"][0] == "https://api.ancap.cloud/v1/auth/oauth/google/callback"

    callback = client.get(
        f"/v1/auth/oauth/google/callback?code=test-code&state={state}",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert callback.status_code == 302, callback.text
    complete = urlparse(callback.headers["location"])
    assert complete.path == "/auth/oauth/complete"
    ticket = parse_qs(complete.query)["ticket"][0]
    assert parse_qs(complete.query)["next"][0] == "/wallet/acp"
    set_cookie = callback.headers.get("set-cookie", "")
    assert "ancap_token=" in set_cookie

    session_headers = _session_headers(callback)
    me = client.get("/v1/users/me", headers=session_headers)
    assert me.status_code == 200, me.text
    assert me.json()["email"] == email

    reveal = client.post("/v1/auth/oauth/wallet-reveal", json={"ticket": ticket}, headers=session_headers)
    assert reveal.status_code == 200, reveal.text
    mnemonic = reveal.json()["wallet_backup_mnemonic"]
    assert mnemonic and len(mnemonic.split()) >= 12

    reused = client.post("/v1/auth/oauth/wallet-reveal", json={"ticket": ticket}, headers=session_headers)
    assert reused.status_code == 400


def test_google_oauth_links_verified_email_to_existing_account(client, monkeypatch):
    _configure_google(monkeypatch)
    email = unique_email()
    created = client.post(
        "/v1/auth/users",
        json={"email": email, "password": "password123", "display_name": "Existing"},
        headers={"Authorization": ""},
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    subject = f"google-sub-{uuid.uuid4().hex}"

    async def _profile(**kwargs):
        return OAuthProfile("google", subject, email, True, "Existing")

    monkeypatch.setattr(auth_router, "fetch_oauth_profile", _profile)
    start = client.get("/v1/auth/oauth/google/start", headers={"Authorization": ""}, follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    callback = client.get(
        f"/v1/auth/oauth/google/callback?code=link-code&state={state}",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert callback.status_code == 302, callback.text
    assert "ticket=" not in callback.headers["location"]
    me = client.get("/v1/users/me", headers=_session_headers(callback))
    assert me.status_code == 200
    assert me.json()["id"] == user_id


def test_twitter_oauth_without_email_uses_placeholder_mailbox(client, monkeypatch):
    _configure_twitter(monkeypatch)

    subject = f"tw-{uuid.uuid4().hex}"

    async def _profile(**kwargs):
        return OAuthProfile("twitter", subject, None, False, "X User")

    monkeypatch.setattr(auth_router, "fetch_oauth_profile", _profile)
    start = client.get("/v1/auth/oauth/twitter/start", headers={"Authorization": ""}, follow_redirects=False)
    assert start.status_code == 302
    parsed = urlparse(start.headers["location"])
    assert parsed.netloc == "twitter.com"
    state = parse_qs(parsed.query)["state"][0]
    callback = client.get(
        f"/v1/auth/oauth/x/callback?code=x-code&state={state}",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert callback.status_code == 302, callback.text
    me = client.get("/v1/users/me", headers=_session_headers(callback))
    assert me.status_code == 200, me.text
    assert me.json()["email"].endswith("@oauth.ancap.local")


def test_oauth_callback_rejects_replayed_state(client, monkeypatch):
    _configure_google(monkeypatch)
    email = unique_email()
    subject = f"google-sub-{uuid.uuid4().hex}"

    async def _profile(**kwargs):
        return OAuthProfile("google", subject, email, True, "Replay")

    monkeypatch.setattr(auth_router, "fetch_oauth_profile", _profile)
    start = client.get("/v1/auth/oauth/google/start", headers={"Authorization": ""}, follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    first = client.get(
        f"/v1/auth/oauth/google/callback?code=one&state={state}",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert first.status_code == 302
    replay = client.get(
        f"/v1/auth/oauth/google/callback?code=two&state={state}",
        headers={"Authorization": ""},
        follow_redirects=False,
    )
    assert replay.status_code == 302
    assert "oauth_error=invalid_state" in replay.headers["location"]
