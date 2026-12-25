"""Stage 7: public connect-earn page reads recorded payouts and one-command setup."""

from decimal import Decimal
from uuid import uuid4

from app.main import app
from tests.compute_consent import grant_node_consent


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"earn-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "EarnOwner",
        },
    )
    assert response.status_code in (200, 201), response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_connect_earn_routes_registered():
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/v1/connect-earn" in paths
    assert "/v1/connect-earn/me" in paths
    assert "/v1/connect-earn/install/{os_name}" in paths
    assert "/v1/connect-earn/join" in paths


def test_public_catalog_is_honest_and_unauthenticated(client):
    res = client.get("/v1/connect-earn", headers={"Authorization": ""})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["accounting_rate"] == "1 EUR = 100 ACP"
    assert body["eur_acp_rate"] == 100
    assert body["compute_owner_percent"] == 95
    assert body["compute_fee_percent"] == 5
    assert body["public_chat_free"] is True
    assert body["computer_help_free"] is True
    assert body["computer_help_charge_acp"] == "0.00"
    assert body["presence_pays_acp"] is False
    assert body["reserve_wait_pays_acp"] is False
    assert body["income_guaranteed"] is False
    assert body["recorded_earnings_only"] is True
    assert body["terms_url"] == "/legal/terms"
    assert "estimated" not in body
    assert "token" not in body


def test_owner_view_requires_sign_in(client):
    res = client.get("/v1/connect-earn/me", headers={"Authorization": ""})
    assert res.status_code == 401


def test_setup_command_requires_recorded_consent(client):
    headers = _user(client)
    me = client.get("/v1/connect-earn/me", headers=headers)
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["consent_accepted"] is False
    assert body["commands"] is None
    assert body["nodes"] == []
    assert Decimal(str(body["recorded_total_acp"])) == Decimal("0")
    assert "estimated" not in str(body)

    refused = client.get(
        "/v1/connect-earn/install/linux",
        headers={"Authorization": ""},
        params={"code": "missing", "token": "missing-token-value-that-is-long"},
    )
    assert refused.status_code == 401


def test_one_command_setup_registers_node_and_hides_token_from_page(client):
    headers = _user(client)
    grant_node_consent(client, headers)
    me = client.get("/v1/connect-earn/me", headers=headers)
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["consent_accepted"] is True
    commands = body["commands"]
    assert commands["linux"].startswith("curl -fsSL ")
    assert "/connect-earn/install/linux?" in commands["linux"]
    assert body["token_hidden"] is True
    assert "ANCAP_NODE_TOKEN" not in me.text

    code = commands["setup_code"]
    token = commands["linux"].split("token=")[1].split("'")[0]
    script = client.get(
        "/v1/connect-earn/install/linux",
        headers={"Authorization": ""},
        params={"code": code, "token": token},
    )
    assert script.status_code == 200, script.text
    text = script.text
    assert "connect-earn/join" in text
    assert "node.env" in text
    assert "The token is not printed" in text
    assert "download a new model" in text
    assert "Python 3 is missing" in text
    api_line = next(line for line in text.splitlines() if line.startswith("API="))
    sources_line = next(line for line in text.splitlines() if line.startswith("SOURCES="))
    assert not api_line.rstrip("'").endswith("/v1")
    assert "/v1" in sources_line

    windows = client.get(
        "/v1/connect-earn/install/windows",
        headers={"Authorization": ""},
        params={"code": code, "token": token},
    )
    assert windows.status_code == 200, windows.text
    win_api = next(line for line in windows.text.splitlines() if line.startswith("$Api = "))
    win_sources = next(line for line in windows.text.splitlines() if line.startswith("$Sources = "))
    assert not win_api.rstrip("'").endswith("/v1")
    assert "/v1" in win_sources
    assert "/connect-earn/join" in windows.text

    joined = client.post(
        "/v1/connect-earn/join",
        headers={"Authorization": ""},
        params={"code": code, "token": token},
        json={"name": "earn-box"},
    )
    assert joined.status_code == 201, joined.text
    assert joined.json()["id"]
    node_token = joined.json()["token"]
    assert node_token

    again = client.post(
        "/v1/connect-earn/join",
        headers={"Authorization": ""},
        params={"code": code, "token": token},
        json={"name": "earn-box-2"},
    )
    assert again.status_code == 409

    owner = client.get("/v1/connect-earn/me", headers=headers).json()
    assert len(owner["nodes"]) == 1
    node = owner["nodes"][0]
    assert node["name"] == "earn-box"
    assert Decimal(str(node["earned_acp"])) == Decimal("0.00")
    assert "estimated_acp" not in node
    assert node_token not in str(owner)
    assert owner["commands"]["setup_code"] != code

    listed = client.get("/v1/compute/nodes", headers=headers).json()
    assert listed[0]["id"] == node["id"]
    paused = client.post(
        f"/v1/compute/nodes/{node['id']}/controls",
        headers=headers,
        json={"paused": True, "ceiling_cpu_percent": 40, "ceiling_ram_spare_mb": 256},
    )
    assert paused.status_code == 200, paused.text
    refreshed = client.get("/v1/connect-earn/me", headers=headers).json()["nodes"][0]
    assert refreshed["paused"] is True
    assert refreshed["ceiling_cpu_percent"] == 40
    assert refreshed["ceiling_ram_spare_mb"] == 256


def test_join_without_consent_fails_even_with_old_ticket(client):
    headers = _user(client)
    grant_node_consent(client, headers)
    commands = client.get("/v1/connect-earn/me", headers=headers).json()["commands"]
    token = commands["linux"].split("token=")[1].split("'")[0]
    withdrawn = client.post("/v1/compute/node-consent/withdraw", headers=headers)
    assert withdrawn.status_code == 200, withdrawn.text
    joined = client.post(
        "/v1/connect-earn/join",
        headers={"Authorization": ""},
        params={"code": commands["setup_code"], "token": token},
        json={"name": "late-box"},
    )
    assert joined.status_code == 403
    me = client.get("/v1/connect-earn/me", headers=headers).json()
    assert me["consent_accepted"] is False
    assert me["commands"] is None
    assert me["nodes"] == []
