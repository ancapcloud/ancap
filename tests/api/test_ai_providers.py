from datetime import timedelta
from uuid import uuid4

import pytest

from app.services import ai_providers as providers

ROOT = "/v1/ai-providers"
CONNECTIONS = "/v1/workflow-ops/connections"
SECRET = "test-only-provider-credential"


def register(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"provider-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Provider",
        },
    )
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def offer(client):
    headers = register(client)
    response = client.post(
        CONNECTIONS,
        headers=headers,
        json={
            "name": "Private account label",
            "kind": "anthropic",
            "secret": SECRET,
            "config": {"model": "test-model"},
        },
    )
    assert response.status_code == 201
    body = {"connection_id": response.json()["id"], "price_eur": "0.13"}
    response = client.post(ROOT, headers=headers, json=body)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    assert SECRET not in response.text
    return headers, body, response.json()["id"]


def catalog(client):
    response = client.get("/v1/ai-models", headers={"Authorization": ""})
    assert response.status_code == 200
    assert SECRET not in response.text and "Private account label" not in response.text
    return {row["id"]: row for row in response.json()}


def test_saved_quote(client, offer, monkeypatch):
    owner, connection, key = offer
    buyer = register(client)

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    published = client.post(
        f"{ROOT}/{key}/checks",
        headers=owner,
        json={"confirm_provider_call": True, "publish_on_success": True},
    )
    assert published.status_code == 200
    url = "/v1/ai-models/quotes"
    body = {"request_id": str(uuid4()), "offer_ids": [key, key], "rows": 2}
    response = client.post(url, headers=buyer, json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    path = url + "/" + saved["id"]
    assert saved["status"] == "current"
    assert saved["estimate"]["charge_acp"] == "52.00"
    assert (
        SECRET not in response.text and connection["connection_id"] not in response.text
    )
    assert client.get(path, headers=owner).status_code == 404
    replay = client.post(url, headers=buyer, json=body)
    assert replay.json() == saved
    conflict = client.post(url, headers=buyer, json={**body, "rows": 1})
    assert conflict.status_code == 409
    with monkeypatch.context() as patch:
        patch.setattr(providers, "RACP_PER_ACP", 11)
        changed = client.get(path, headers=buyer).json()
        assert changed == {**saved, "status": "changed"}
    removed = client.delete(f"{ROOT}/{key}", headers=owner)
    assert removed.status_code == 204
    assert client.get(path, headers=buyer).json() == {**saved, "status": "unavailable"}
    future = providers.now() + timedelta(minutes=16)
    monkeypatch.setattr(providers, "now", lambda: future)
    expired = client.post(url, headers=buyer, json=body)
    assert expired.json() == {**saved, "status": "expired"}


def test_listing_access(client, offer):
    owner, body, key = offer
    other = register(client)
    assert key not in catalog(client)
    assert client.get(ROOT, headers=other).json() == []
    assert client.get(ROOT, headers=owner).json()[0]["id"] == key
    assert client.post(ROOT, headers=other, json=body).status_code == 404
    assert client.post(ROOT, headers=owner, json=body).status_code == 409
    assert (
        client.post(ROOT, headers=owner, json={**body, "price_eur": 0}).status_code
        == 422
    )
    assert (
        client.post(
            ROOT, headers=owner, json={**body, "price_eur": "1.234"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            ROOT, headers=owner, json={**body, "url": "https://example.org"}
        ).status_code
        == 422
    )
    assert client.get(ROOT, headers={"Authorization": ""}).status_code in (401, 403)
    assert client.get("/v1/ai-models?limit=101").status_code == 422
    path = f"{ROOT}/{key}"
    assert client.post(path + "/checks", headers=owner, json={}).status_code == 422
    assert (
        client.post(
            path + "/checks", headers=other, json={"confirm_provider_call": True}
        ).status_code
        == 404
    )
    denied = client.delete(path, headers=other)
    assert denied.status_code == 404
    removed = client.delete(path, headers=owner)
    assert removed.status_code == 204
    assert client.post(ROOT, headers=owner, json=body).status_code == 201


def test_probe_publish_expiry_and_revoke(client, offer, monkeypatch):
    owner, body, key = offer
    path = f"{ROOT}/{key}/checks"
    params = {"confirm_provider_call": True}

    async def echo(prompt, timeout):
        settings = providers.workflow_provider_credentials.get()
        assert settings["api_key"] == SECRET and settings["model"] == "test-model"
        return prompt.split()[-1], {"stop_reason": "end_turn"}

    monkeypatch.setattr(providers, "_call_teneta_claude", echo)
    assert client.post(path, headers=owner, json=params).json()["status"] == "verified"
    assert key not in catalog(client)
    params["publish_on_success"] = True
    assert client.post(path, headers=owner, json=params).json()["status"] == "published"
    public = catalog(client)[key]
    assert set(public) == {
        "id",
        "model",
        "price_eur",
        "checked_at",
        "latency_ms",
        "per_request",
    }
    assert public["per_request"] == {
        "estimate_only": True,
        "charge_acp": "13.00",
        "racp_equivalent": "130.00",
        "fee_acp": "1.30",
        "provider_acp": "11.70",
    }
    assert public["price_eur"] == "0.13"
    buyer = register(client)
    endpoint = "/v1/ai-models/estimate"
    draft = {"offer_ids": [key, key], "rows": 3}
    assert client.post(endpoint, headers=owner, json=draft).status_code == 409
    for bad in ({"rows": 21}, {"price_eur": "0.01"}, {"offer_ids": [key] * 6}):
        assert (
            client.post(endpoint, headers=buyer, json={**draft, **bad}).status_code
            == 422
        )
    quote = client.post(endpoint, headers=buyer, json=draft)
    assert quote.status_code == 200, quote.text
    assert quote.json() == {
        "estimate_only": True,
        "price_eur": "0.78",
        "requests": 6,
        "charge_acp": "78.00",
        "racp_equivalent": "780.00",
        "fee_acp": "7.80",
        "provider_acp": "70.20",
    }
    future = providers.now() + timedelta(days=2)
    with monkeypatch.context() as patch:
        patch.setattr(providers, "now", lambda: future)
        assert client.post(endpoint, headers=buyer, json=draft).status_code == 409
        assert key not in catalog(client)
        assert client.get(ROOT, headers=owner).json()[0]["status"] == "expired"
    removed = client.delete(CONNECTIONS + "/" + body["connection_id"], headers=owner)
    assert removed.status_code == 200
    assert key not in catalog(client)


def test_failed_recheck_hides_listing(client, offer, monkeypatch):
    owner, _, key = offer
    path = f"{ROOT}/{key}/checks"
    params = {"confirm_provider_call": True, "publish_on_success": True}

    async def error(prompt, timeout):
        raise TimeoutError(SECRET)

    async def wrong(prompt, timeout):
        return "incorrect", {"stop_reason": "end_turn"}

    async def echo(prompt, timeout):
        return prompt.split()[-1], {"stop_reason": "end_turn"}

    for fake in (wrong, error):
        monkeypatch.setattr(providers, "_call_teneta_claude", echo)
        assert (
            client.post(path, headers=owner, json=params).json()["status"]
            == "published"
        )
        monkeypatch.setattr(providers, "_call_teneta_claude", fake)
        res = client.post(path, headers=owner, json=params)
        assert res.json()["status"] == "failed"
        assert SECRET not in res.text and key not in catalog(client)
