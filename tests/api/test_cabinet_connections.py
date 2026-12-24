"""Cabinet listing of stored devices and AI connections."""
from __future__ import annotations

from uuid import uuid4

from app.main import app
from app.services.eur_pricing import eur_to_acp
from tests.compute_consent import grant_node_consent


def _register_user(client):
    email = f"cabinet_{uuid4().hex[:12]}@test.com"
    res = client.post(
        "/v1/auth/users",
        json={"email": email, "password": "password123", "display_name": "cabinet_user"},
        headers={"Authorization": ""},
    )
    assert res.status_code in (200, 201), res.text
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/v1/users/me", headers=headers)
    assert me.status_code == 200, me.text
    return me.json(), headers


def test_cabinet_route_registered():
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/v1/cabinet/connections" in paths


def test_cabinet_connections_require_auth(client):
    res = client.get("/v1/cabinet/connections", headers={"Authorization": ""})
    assert res.status_code in (401, 403), res.text


def test_cabinet_empty_for_new_user(client):
    from decimal import Decimal

    assert eur_to_acp("1.00") == Decimal("100.00")
    _user, headers = _register_user(client)
    res = client.get("/v1/cabinet/connections", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["devices"] == []
    assert body["ai"] == []
    assert body["empty"] is True
    assert body["accounting_rate"] == "1 EUR = 100 ACP"
    catalog = client.get("/v1/computer-help/catalog", headers={"Authorization": ""})
    assert catalog.json()["earn"]["ff_compute_orders"] is False
    assert catalog.json()["earn"]["ff_ai_paid_calls"] is False


def _issue_command(client, headers):
    order = client.post("/v1/computer-help/orders", json={"target": "computer"}, headers=headers)
    assert order.status_code == 201, order.text
    commands = order.json()["commands"]
    query = commands["windows"].split("install/windows?", 1)[1].split("'", 1)[0]
    token = query.split("token=", 1)[1]
    return commands["command_code"], token


def test_installer_download_without_report_is_not_a_named_computer(client):
    _user, headers = _register_user(client)
    code, token = _issue_command(client, headers)
    download = client.get(
        f"/v1/computer-help/installer/windows?code={code}&token={token}",
        headers={"Authorization": ""},
    )
    assert download.status_code == 200, download.text

    body = client.get("/v1/cabinet/connections", headers=headers).json()
    assert body["empty"] is False
    kinds = {row["kind"] for row in body["devices"]}
    assert "installer_activity" in kinds
    assert "installed_computer" not in kinds
    assert "compute_node" not in kinds
    installer = next(row for row in body["devices"] if row["kind"] == "installer_activity")
    assert installer["status"] == "installer_files_downloaded"
    assert installer["os_name"] == "windows"
    assert installer["last_seen_at"]
    assert token not in str(body)
    assert code not in installer["name"]


def test_install_report_is_distinct_from_registered_node(client):
    _user, headers = _register_user(client)
    other, other_headers = _register_user(client)
    code, token = _issue_command(client, headers)
    download = client.get(
        f"/v1/computer-help/install/windows?code={code}&token={token}",
        headers={"Authorization": ""},
    )
    assert download.status_code == 200, download.text

    report = client.post(
        "/v1/computer-help/reports",
        headers={
            "Authorization": "",
            "X-Computer-Help-Code": code,
            "X-Computer-Help-Token": token,
        },
        json={
            "target": "computer",
            "os_name": "windows",
            "facts": {
                "os": "windows",
                "hostname": "WIN-DESK",
                "disk_free_gb": 40,
                "memory_mb": 16384,
                "python3": True,
            },
        },
    )
    assert report.status_code == 200, report.text

    listed = client.get("/v1/cabinet/connections", headers=headers).json()
    installed = [row for row in listed["devices"] if row["kind"] == "installed_computer"]
    assert len(installed) == 1
    assert installed[0]["name"] == "WIN-DESK"
    assert installed[0]["hostname"] == "WIN-DESK"
    assert installed[0]["status"] == "installed_unregistered"
    assert installed[0]["os_name"] == "windows"
    assert installed[0]["disk_free_gb"] == 40
    assert installed[0]["memory_mb"] == 16384
    assert installed[0]["latency_ms"] is None
    assert installed[0]["earned_acp"] is None
    assert installed[0]["estimated_acp"] is None
    assert "register" in installed[0]["actions"]
    assert "copy_start" in installed[0]["actions"]
    assert "start-agent.ps1" in installed[0]["start_command"]
    assert installed[0]["last_seen_at"]
    assert not any(row["kind"] == "installer_activity" for row in listed["devices"])
    assert not any(row["kind"] == "compute_node" for row in listed["devices"])
    assert token not in str(listed)

    grant_node_consent(client, headers)
    node = client.post("/v1/compute/nodes", json={"name": "office-pc"}, headers=headers)
    assert node.status_code == 201, node.text
    after = client.get("/v1/cabinet/connections", headers=headers).json()
    nodes = [row for row in after["devices"] if row["kind"] == "compute_node"]
    installed = [row for row in after["devices"] if row["kind"] == "installed_computer"]
    assert len(nodes) == 1
    assert nodes[0]["name"] == "office-pc"
    assert nodes[0]["id"] == node.json()["id"]
    assert nodes[0]["status"] == "registered_never_seen"
    assert nodes[0]["last_seen_at"] is None
    assert nodes[0]["hostname"] is None
    assert nodes[0]["latency_ms"] is None
    assert nodes[0]["disk_free_gb"] is None
    assert nodes[0]["memory_mb"] is None
    assert nodes[0]["earned_acp"] == "0.00"
    assert nodes[0]["estimated_acp"] == "0.00"
    assert "revoke" in nodes[0]["actions"]
    assert node.json()["id"] in nodes[0]["start_command"]
    assert len(installed) == 1
    assert installed[0]["name"] == "WIN-DESK"
    assert node.json()["token"] not in str(after)

    stolen = client.get("/v1/cabinet/connections", headers=other_headers).json()
    assert stolen["empty"] is True
    assert other["id"] != _user["id"]


def test_registered_node_heartbeat_and_ai_connection(client):
    _user, headers = _register_user(client)
    grant_node_consent(client, headers)
    node = client.post("/v1/compute/nodes", json={"name": "gpu-box"}, headers=headers)
    assert node.status_code == 201, node.text
    node_id = node.json()["id"]
    heartbeat = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat",
        headers={"Authorization": "", "X-Node-Token": node.json()["token"]},
        json={
            "cpu_count": 8,
            "cpu_percent": 12,
            "ram_total_mb": 8192,
            "ram_used_mb": 2048,
            "models": [{"id": "qwen2.5:3b", "source": "ollama", "name": "Qwen 2.5 3B"}],
        },
    )
    assert heartbeat.status_code == 204, heartbeat.text

    connection = client.post(
        "/v1/workflow-ops/connections",
        headers=headers,
        json={
            "name": "Studio Anthropic",
            "kind": "anthropic",
            "secret": "test-only-provider-credential",
            "config": {"model": "claude-sonnet-4-6"},
        },
    )
    assert connection.status_code == 201, connection.text
    listing = client.post(
        "/v1/ai-providers",
        headers=headers,
        json={"connection_id": connection.json()["id"], "price_eur": "0.13"},
    )
    assert listing.status_code == 201, listing.text

    body = client.get("/v1/cabinet/connections", headers=headers).json()
    nodes = [row for row in body["devices"] if row["kind"] == "compute_node"]
    assert len(nodes) == 1
    assert nodes[0]["status"] == "online"
    assert nodes[0]["last_seen_at"]
    assert nodes[0]["memory_mb"] == 8192
    assert nodes[0]["memory_used_mb"] == 2048
    assert nodes[0]["disk_free_gb"] is None
    assert nodes[0]["latency_ms"] is None
    assert any(model["name"] == "Qwen 2.5 3B" for model in nodes[0]["models"])
    kinds = {row["kind"] for row in body["ai"]}
    assert "local_model" in kinds
    assert "ai_connection" in kinds
    assert "marketplace_model" in kinds
    local = next(row for row in body["ai"] if row["kind"] == "local_model")
    assert local["name"] == "Qwen 2.5 3B"
    hosted = next(row for row in body["ai"] if row["kind"] == "ai_connection")
    assert hosted["name"] == "Studio Anthropic"
    assert hosted["detail"] == "anthropic"
    market = next(row for row in body["ai"] if row["kind"] == "marketplace_model")
    assert market["name"] == "claude-sonnet-4-6"
    assert market["status"] == "pending"
    dumped = str(body)
    assert "test-only-provider-credential" not in dumped
    assert node.json()["token"] not in dumped
    assert body["empty"] is False
    assert body["accounting_rate"] == "1 EUR = 100 ACP"

    revoked = client.delete(f"/v1/compute/nodes/{node_id}", headers=headers)
    assert revoked.status_code == 204, revoked.text
    after = client.get("/v1/cabinet/connections", headers=headers).json()
    revoked_nodes = [row for row in after["devices"] if row["kind"] == "compute_node"]
    assert revoked_nodes[0]["status"] == "revoked"
    assert "revoke" not in revoked_nodes[0]["actions"]
