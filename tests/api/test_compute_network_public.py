"""Stage 6: public measured network power for the homepage."""

import asyncio
from datetime import timedelta
from uuid import uuid4

from app.db.models import ComputeNode
from app.db.session import SessionLocal
from app.services.compute_clock import now
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes
from tests.compute_reserve import RESERVE_METRICS, fill_health_reserve

METRICS = {
    **RESERVE_METRICS,
    "cpu_percent": 12,
    "models": [
        {"id": "qwen2.5:3b", "source": "ollama", "name": "Qwen 2.5 3B"},
    ],
}

PRIVATE_KEYS = {
    "id",
    "name",
    "owner_id",
    "token",
    "token_digest",
    "address",
    "hostname",
    "job",
    "text",
}


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"public-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "PublicPower",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers


def _ready_node(client, headers, name="spare", metrics=None):
    created = client.post("/v1/compute/nodes", json={"name": name}, headers=headers)
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {"X-Node-Token": created.json()["token"], "Authorization": ""}
    path = f"/v1/compute/nodes/{node_id}"
    payload = metrics or METRICS
    beat = client.post(path + "/heartbeat", headers=agent, json=payload)
    assert beat.status_code == 204, beat.text
    challenge = client.post(path + "/work", headers=agent).json()
    proved = client.post(
        path + "/work/" + challenge["id"],
        headers=agent,
        json={
            "lease_id": challenge["lease_id"],
            "counts": word_counts(challenge["text"]),
        },
    )
    assert proved.json()["status"] == "verified"
    return node_id, agent, path


def _public(client):
    response = client.get(
        "/v1/compute/network-public", headers={"Authorization": ""}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_network_public_is_open_and_authenticated_network_stays_closed(client):
    opened = client.get(
        "/v1/compute/network-public", headers={"Authorization": ""}
    )
    assert opened.status_code == 200, opened.text
    closed = client.get("/v1/compute/network", headers={"Authorization": ""})
    assert closed.status_code in (401, 403)


def test_empty_network_shows_zero_and_unknown_not_marketing_numbers(client):
    asyncio.run(isolate_nodes([]))
    body = _public(client)
    assert body["measured"] is False
    assert body["online"] == 0
    assert body["idle"] == 0
    assert body["cpu_threads"] == 0
    assert body["gpus"] == 0
    assert body["free_ram_mb"] == 0
    assert body["cpu_reported"] is False
    assert body["gpu_reported"] is False
    assert body["ram_reported"] is False
    assert body["models"] == []
    assert body["reserve"] == "unknown"
    assert body["eur_acp_rate"] == 100
    assert body["public_chat_free"] is True
    assert body["computer_help_free"] is True
    assert PRIVATE_KEYS.isdisjoint(body)


def test_public_summary_counts_only_measured_opted_in_nodes(client):
    headers = _user(client)
    node_id, agent, path = _ready_node(client, headers, "measured-a")
    asyncio.run(isolate_nodes([node_id]))
    client.post(path + "/heartbeat", headers=agent, json=METRICS)

    body = _public(client)
    assert body["measured"] is True
    assert body["online"] == 1
    assert body["idle"] == 1
    assert body["cpu_threads"] == METRICS["cpu_count"]
    assert body["free_ram_mb"] == METRICS["ram_total_mb"] - METRICS["ram_used_mb"]
    assert body["gpus"] == 0
    assert body["cpu_reported"] is True
    assert body["ram_reported"] is True
    assert body["gpu_reported"] is False
    assert body["models"] == ["qwen2.5:3b"]
    assert body["reserve"] == "thin"
    encoded = str(body)
    assert node_id not in encoded
    assert "measured-a" not in encoded
    assert PRIVATE_KEYS.isdisjoint(body)


def test_paused_stale_and_withdrawn_nodes_are_excluded(client):
    headers = _user(client)
    live_id, live_agent, live_path = _ready_node(client, headers, "live-node")
    paused_headers = _user(client)
    paused_id, paused_agent, paused_path = _ready_node(
        client, paused_headers, "paused-node"
    )
    stale_headers = _user(client)
    stale_id, stale_agent, stale_path = _ready_node(
        client, stale_headers, "stale-node"
    )
    withdrawn_headers = _user(client)
    withdrawn_id, withdrawn_agent, withdrawn_path = _ready_node(
        client, withdrawn_headers, "withdrawn-node"
    )
    asyncio.run(
        isolate_nodes([live_id, paused_id, stale_id, withdrawn_id])
    )
    client.post(live_path + "/heartbeat", headers=live_agent, json=METRICS)
    paused = client.post(
        f"/v1/compute/nodes/{paused_id}/controls",
        json={"paused": True},
        headers=paused_headers,
    )
    assert paused.status_code == 200, paused.text
    client.post(paused_path + "/heartbeat", headers=paused_agent, json=METRICS)
    client.post(stale_path + "/heartbeat", headers=stale_agent, json=METRICS)
    client.post(
        withdrawn_path + "/heartbeat", headers=withdrawn_agent, json=METRICS
    )

    async def stale_one():
        async with SessionLocal.begin() as session:
            node = await session.get(ComputeNode, stale_id)
            node.seen_at = now() - timedelta(minutes=10)

    asyncio.run(stale_one())
    withdrawn = client.post(
        "/v1/compute/node-consent/withdraw", headers=withdrawn_headers
    )
    assert withdrawn.status_code == 200, withdrawn.text

    body = _public(client)
    assert body["measured"] is True
    assert body["online"] == 1
    assert body["idle"] == 1
    assert body["cpu_threads"] == METRICS["cpu_count"]
    encoded = str(body)
    for secret in (live_id, paused_id, stale_id, withdrawn_id, "paused-node"):
        assert secret not in encoded


def test_five_measured_spare_nodes_mark_reserve_sufficient(client):
    fleet = fill_health_reserve(client)
    keep = [item[0].rsplit("/", 1)[-1] for item in fleet.agents]
    asyncio.run(isolate_nodes(keep))
    fleet.beat(client)
    body = _public(client)
    assert body["measured"] is True
    assert body["online"] == 5
    assert body["idle"] == 5
    assert body["cpu_threads"] == 20
    assert body["free_ram_mb"] == 5 * (4096 - 512)
    assert body["reserve"] == "sufficient"
    assert body["models"] == []


def test_unproven_heartbeat_counts_online_without_inventing_spare_capacity(client):
    headers = _user(client)
    created = client.post(
        "/v1/compute/nodes", json={"name": "fresh-only"}, headers=headers
    )
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {"X-Node-Token": created.json()["token"], "Authorization": ""}
    beat = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat",
        headers=agent,
        json=METRICS,
    )
    assert beat.status_code == 204, beat.text
    asyncio.run(isolate_nodes([node_id]))
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat",
        headers=agent,
        json=METRICS,
    )
    body = _public(client)
    assert body["measured"] is True
    assert body["online"] == 1
    assert body["idle"] == 0
    assert body["cpu_threads"] == 0
    assert body["free_ram_mb"] == 0
    assert body["cpu_reported"] is True
    assert body["ram_reported"] is True
    assert body["gpu_reported"] is True
    assert body["models"] == []
    assert body["reserve"] == "thin"


def test_reported_gpu_is_counted_and_missing_gpu_stays_unreported(client):
    headers = _user(client)
    gpu_metrics = {**METRICS, "gpu_count": 1, "gpu_percent": 10}
    node_id, agent, path = _ready_node(client, headers, "gpu-node", gpu_metrics)
    asyncio.run(isolate_nodes([node_id]))
    client.post(path + "/heartbeat", headers=agent, json=gpu_metrics)
    body = _public(client)
    assert body["measured"] is True
    assert body["idle"] == 1
    assert body["gpus"] == 1
    assert body["gpu_reported"] is True

    silent_headers = _user(client)
    silent_id, silent_agent, silent_path = _ready_node(
        client, silent_headers, "cpu-only"
    )
    asyncio.run(isolate_nodes([silent_id]))
    client.post(silent_path + "/heartbeat", headers=silent_agent, json=METRICS)
    silent = _public(client)
    assert silent["idle"] == 1
    assert silent["gpus"] == 0
    assert silent["gpu_reported"] is False

    zero_headers = _user(client)
    zero_metrics = {**METRICS, "gpu_count": 0}
    zero_id, zero_agent, zero_path = _ready_node(
        client, zero_headers, "gpu-zero", zero_metrics
    )
    asyncio.run(isolate_nodes([zero_id]))
    client.post(zero_path + "/heartbeat", headers=zero_agent, json=zero_metrics)
    zero = _public(client)
    assert zero["idle"] == 1
    assert zero["gpus"] == 0
    assert zero["gpu_reported"] is True

    missing_headers = _user(client)
    missing_metrics = {**METRICS, "gpu_count": 1}
    missing_id, missing_agent, missing_path = _ready_node(
        client, missing_headers, "gpu-no-load", missing_metrics
    )
    asyncio.run(isolate_nodes([missing_id]))
    client.post(
        missing_path + "/heartbeat", headers=missing_agent, json=missing_metrics
    )
    missing = _public(client)
    assert missing["idle"] == 1
    assert missing["gpus"] == 0
    assert missing["gpu_reported"] is False
