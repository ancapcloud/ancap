"""Stage 1: recorded node consent before registration."""

from uuid import uuid4

from tests.compute_consent import NODE_CONSENT, grant_node_consent


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"consent-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Owner",
        },
    )
    assert response.status_code in (200, 201), response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_registration_fails_without_recorded_consent(client):
    headers = _user(client)
    status = client.get("/v1/compute/node-consent", headers=headers)
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["accepted"] is False
    assert body["silence_is_not_consent"] is True
    assert body["install_is_not_consent"] is True
    assert body["terms_url"] == "/legal/terms"

    refused = client.post(
        "/v1/compute/nodes", json={"name": "silent-pc"}, headers=headers
    )
    assert refused.status_code == 403, refused.text
    assert "consent" in refused.json()["detail"].lower()
    listed = client.get("/v1/compute/nodes", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_partial_or_silent_payload_is_not_consent(client):
    headers = _user(client)
    missing = client.post(
        "/v1/compute/node-consent",
        json={"terms_version": "2026-12-24"},
        headers=headers,
    )
    assert missing.status_code == 422, missing.text
    refused = client.post(
        "/v1/compute/nodes", json={"name": "partial-pc"}, headers=headers
    )
    assert refused.status_code == 403

    incomplete = dict(NODE_CONSENT)
    incomplete["spare_capacity"] = False
    denied = client.post(
        "/v1/compute/node-consent", json=incomplete, headers=headers
    )
    assert denied.status_code == 422, denied.text
    still = client.get("/v1/compute/node-consent", headers=headers).json()
    assert still["accepted"] is False


def test_recorded_consent_allows_registration_and_withdraw_blocks_new_join(client):
    headers = _user(client)
    grant_node_consent(client, headers)
    created = client.post(
        "/v1/compute/nodes", json={"name": "consented-pc"}, headers=headers
    )
    assert created.status_code == 201, created.text
    assert created.json()["id"]
    assert created.json()["token"]

    withdrawn = client.post(
        "/v1/compute/node-consent/withdraw", headers=headers
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["accepted"] is False
    assert withdrawn.json()["withdrawn_at"]

    blocked = client.post(
        "/v1/compute/nodes", json={"name": "after-withdraw"}, headers=headers
    )
    assert blocked.status_code == 403, blocked.text

    grant_node_consent(client, headers)
    again = client.post(
        "/v1/compute/nodes", json={"name": "rejoined-pc"}, headers=headers
    )
    assert again.status_code == 201, again.text


def test_consent_routes_require_auth(client):
    unauth = {"Authorization": ""}
    assert client.get("/v1/compute/node-consent", headers=unauth).status_code in (
        401,
        403,
    )
    assert (
        client.post(
            "/v1/compute/node-consent", json=NODE_CONSENT, headers=unauth
        ).status_code
        in (401, 403)
    )
    assert (
        client.post("/v1/compute/node-consent/withdraw", headers=unauth).status_code
        in (401, 403)
    )
