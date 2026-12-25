"""Phone nodes join after recorded consent and heartbeat under existing rules."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.db.models import ComputeNode
from app.db.session import SessionLocal
from app.main import app
from app.services import ledger
from app.services.compute_clock import now
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes

METRICS = {
    "cpu_count": 4,
    "cpu_percent": 18,
    "ram_total_mb": 3072,
    "ram_used_mb": 1400,
}


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"phone-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "PhoneOwner",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    me = client.get("/v1/users/me", headers=headers)
    assert me.status_code == 200, me.text
    return headers, me.json()["id"]


async def _user_balance(user_id):
    async with SessionLocal.begin() as session:
        account = await ledger.get_or_create_account(session, "user", UUID(str(user_id)))
        balances = await ledger.balance_for_account(session, account.id, "ACP")
        return balances.get("ACP", 0)


def test_phone_node_routes_registered():
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/v1/phone-node" in paths
    assert "/v1/phone-node/me" in paths
    assert "/v1/phone-node/join" in paths


def test_phone_heartbeat_preflight_allows_node_token(client):
    response = client.options(
        "/v1/compute/nodes/00000000-0000-0000-0000-000000000001/heartbeat",
        headers={
            "Authorization": "",
            "Origin": "https://ancap.cloud",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-node-token",
        },
    )
    assert response.status_code == 200, response.text
    assert response.headers.get("access-control-allow-origin") == "https://ancap.cloud"
    allowed = (response.headers.get("access-control-allow-headers") or "").lower()
    assert "x-node-token" in allowed


def test_public_catalog_is_honest(client):
    res = client.get("/v1/phone-node", headers={"Authorization": ""})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["accounting_rate"] == "1 EUR = 100 ACP"
    assert body["public_chat_free"] is True
    assert body["computer_help_free"] is True
    assert body["presence_pays_acp"] is False
    assert body["reserve_wait_pays_acp"] is False
    assert body["income_guaranteed"] is False
    assert body["local_model_on_phone"] is False
    assert body["reads_personal_files"] is False
    assert body["remote_access"] is False
    assert body["desktop_install_os"] == ["windows", "linux", "macos"]
    assert body["phone_platforms"] == ["android", "ios"]
    assert "token" not in body


def test_join_requires_sign_in_and_recorded_consent(client):
    refused = client.post(
        "/v1/phone-node/join",
        headers={"Authorization": ""},
        json={"name": "guest-phone", "platform": "android"},
    )
    assert refused.status_code == 401

    headers, _ = _user(client)
    silent = client.post(
        "/v1/phone-node/join",
        headers=headers,
        json={"name": "silent-phone", "platform": "ios"},
    )
    assert silent.status_code == 403, silent.text
    me = client.get("/v1/phone-node/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["consent_accepted"] is False
    assert me.json()["nodes"] == []


def test_desktop_installer_still_refuses_phone_os_names(client):
    headers, _ = _user(client)
    grant_node_consent(client, headers)
    commands = client.get("/v1/connect-earn/me", headers=headers).json()["commands"]
    token = commands["linux"].split("token=")[1].split("'")[0]
    for os_name in ("android", "ios", "iphone"):
        refused = client.get(
            "/v1/connect-earn/install/" + os_name,
            headers={"Authorization": ""},
            params={"code": commands["setup_code"], "token": token},
        )
        assert refused.status_code == 404, refused.text
        help_refused = client.get(
            "/v1/computer-help/install/" + os_name,
            headers={"Authorization": ""},
        )
        assert help_refused.status_code in (401, 404), help_refused.text


def test_phone_join_stores_token_once_and_heartbeats_online(client):
    headers, user_id = _user(client)
    grant_node_consent(client, headers)
    before = asyncio.run(_user_balance(user_id))
    created = client.post(
        "/v1/phone-node/join",
        headers=headers,
        json={"name": "pixel-phone", "platform": "android"},
    )
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    token = created.json()["token"]
    assert token
    owner = client.get("/v1/phone-node/me", headers=headers).json()
    assert owner["token_hidden"] is True
    assert token not in str(owner)
    assert owner["nodes"][0]["id"] == node_id
    assert owner["nodes"][0]["platform"] == "android"
    assert owner["nodes"][0]["online"] is False
    assert Decimal(str(owner["nodes"][0]["earned_acp"])) == Decimal("0.00")

    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["platform"] == "android"
    assert listed["online"] is False

    agent = {"X-Node-Token": token, "Authorization": ""}
    beat = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    assert beat.status_code == 204, beat.text
    asyncio.run(isolate_nodes([node_id]))
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    live = client.get("/v1/phone-node/me", headers=headers).json()["nodes"][0]
    assert live["online"] is True
    assert Decimal(str(live["earned_acp"])) == Decimal("0.00")
    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["online"] is True
    assert Decimal(str(listed["earned_acp"])) == Decimal("0")
    assert asyncio.run(_user_balance(user_id)) == before

    public = client.get("/v1/compute/network-public").json()
    assert public["online"] >= 1


def test_pause_resume_stale_and_withdrawn_phone_are_not_online(client):
    headers, _ = _user(client)
    grant_node_consent(client, headers)
    created = client.post(
        "/v1/phone-node/join",
        headers=headers,
        json={"name": "iphone-node", "platform": "ios"},
    )
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {"X-Node-Token": created.json()["token"], "Authorization": ""}
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )

    paused = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        headers=headers,
        json={"paused": True},
    )
    assert paused.status_code == 200, paused.text
    still = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    assert still.status_code == 204
    paused_view = client.get("/v1/phone-node/me", headers=headers).json()["nodes"][0]
    assert paused_view["paused"] is True
    assert paused_view["online"] is False

    resumed = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        headers=headers,
        json={"paused": False},
    )
    assert resumed.status_code == 200, resumed.text
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    live = client.get("/v1/phone-node/me", headers=headers).json()["nodes"][0]
    assert live["paused"] is False
    assert live["online"] is True

    async def stale():
        async with SessionLocal.begin() as session:
            node = await session.get(ComputeNode, node_id)
            node.seen_at = now() - timedelta(seconds=120)

    asyncio.run(stale())
    stale_view = client.get("/v1/phone-node/me", headers=headers).json()["nodes"][0]
    assert stale_view["online"] is False

    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    withdrawn = client.post("/v1/compute/node-consent/withdraw", headers=headers)
    assert withdrawn.status_code == 200, withdrawn.text
    after = client.get("/v1/phone-node/me", headers=headers).json()
    assert after["consent_accepted"] is False
    assert after["nodes"][0]["paused"] is True
    assert after["nodes"][0]["online"] is False
    resume_blocked = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        headers=headers,
        json={"paused": False},
    )
    assert resume_blocked.status_code == 403


def test_computer_register_stays_on_computer_platform(client):
    headers, _ = _user(client)
    grant_node_consent(client, headers)
    created = client.post(
        "/v1/compute/nodes", json={"name": "desk-pc"}, headers=headers
    )
    assert created.status_code == 201, created.text
    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["platform"] == "computer"
    phones = client.get("/v1/phone-node/me", headers=headers).json()["nodes"]
    assert phones == []
