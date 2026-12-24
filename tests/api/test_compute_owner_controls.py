"""Stage 2: owner pause and spare-capacity ceiling."""

from uuid import uuid4

from app.services.compute_pilot import word_counts
import asyncio

from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes

METRICS = {
    "cpu_count": 8,
    "cpu_percent": 22,
    "ram_total_mb": 4096,
    "ram_used_mb": 1500,
    "gpu_count": 1,
    "gpu_percent": 45,
}


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"owner-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Owner",
        },
    )
    assert response.status_code in (200, 201), response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _node(client, headers, name="desk"):
    grant_node_consent(client, headers)
    created = client.post("/v1/compute/nodes", json={"name": name}, headers=headers)
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {
        "X-Node-Token": created.json()["token"],
        "Authorization": "",
    }
    beat = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    assert beat.status_code == 204, beat.text
    return node_id, agent


def _finish(client, node_id, agent, task):
    done = client.post(
        f"/v1/compute/nodes/{node_id}/jobs/{task['id']}",
        headers=agent,
        json={"lease_id": task["lease_id"], "counts": word_counts(task["text"])},
    )
    assert done.status_code == 200, done.text


def _drain_queue(client, headers):
    node_id, agent = _node(client, headers, "drain-pc")
    asyncio.run(isolate_nodes([node_id]))
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    for _ in range(20):
        taken = client.post(f"/v1/compute/nodes/{node_id}/claim", headers=agent)
        assert taken.status_code == 200, taken.text
        task = taken.json()
        if not task:
            return
        _finish(client, node_id, agent, task)
    raise AssertionError("Compute queue did not drain")


def test_join_still_requires_recorded_consent(client):
    headers = _user(client)
    refused = client.post(
        "/v1/compute/nodes", json={"name": "no-consent"}, headers=headers
    )
    assert refused.status_code == 403, refused.text


def test_pause_blocks_new_jobs_and_resume_needs_consent(client):
    headers = _user(client)
    other = _user(client)
    _drain_queue(client, headers)
    node_id, agent = _node(client, headers)
    asyncio.run(isolate_nodes([node_id]))
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["paused"] is False
    assert listed["talks_only_to_ancap"] is True
    assert listed["does_not_copy_itself"] is True
    assert listed["does_not_scan_local_network"] is True
    assert listed["does_not_change_owner_system"] is True

    paused = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        json={"paused": True},
        headers=headers,
    )
    assert paused.status_code == 200, paused.text
    assert paused.json()["paused"] is True
    assert paused.json()["online"] is False

    still_alive = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    assert still_alive.status_code == 204, still_alive.text

    job = client.post(
        "/v1/compute/jobs",
        json={"request_id": str(uuid4())},
        headers=other,
    )
    assert job.status_code == 200, job.text
    claimed = client.post(
        f"/v1/compute/nodes/{node_id}/claim", headers=agent
    )
    assert claimed.status_code == 200, claimed.text
    assert claimed.json() is None

    resumed = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        json={"paused": False},
        headers=headers,
    )
    assert resumed.status_code == 200, resumed.text
    taken = client.post(f"/v1/compute/nodes/{node_id}/claim", headers=agent)
    assert taken.status_code == 200, taken.text
    assert taken.json()["id"] == job.json()["id"]
    _finish(client, node_id, agent, taken.json())

    client.post("/v1/compute/node-consent/withdraw", headers=headers)
    blocked = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        json={"paused": False},
        headers=headers,
    )
    assert blocked.status_code == 403, blocked.text


def test_ceiling_skips_busy_owner_machine_and_caps_jobs(client):
    headers = _user(client)
    other = _user(client)
    _drain_queue(client, headers)
    node_id, agent = _node(client, headers, "ceiling-pc")
    asyncio.run(isolate_nodes([node_id]))
    client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )

    saved = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        json={
            "ceiling_cpu_percent": 40,
            "ceiling_ram_spare_mb": 512,
            "ceiling_jobs_per_day": 1,
            "clear_hours": True,
        },
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["ceiling_cpu_percent"] == 40
    assert body["ceiling_jobs_per_day"] == 1
    assert body["ceiling_jobs_remaining"] == 1

    busy = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat",
        headers=agent,
        json={**METRICS, "cpu_percent": 55},
    )
    assert busy.status_code == 204
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=other
    )
    skipped = client.post(f"/v1/compute/nodes/{node_id}/claim", headers=agent)
    assert skipped.json() is None

    idle = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat",
        headers=agent,
        json=METRICS,
    )
    assert idle.status_code == 204
    taken = client.post(f"/v1/compute/nodes/{node_id}/claim", headers=agent)
    assert taken.json()["id"] == job.json()["id"]
    leftover = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert leftover["ceiling_jobs_remaining"] == 0
    _finish(client, node_id, agent, taken.json())

    second = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=other
    )
    assert second.status_code == 200
    capped = client.post(f"/v1/compute/nodes/{node_id}/claim", headers=agent)
    assert capped.json() is None
    _drain_queue(client, headers)


def test_leave_revokes_node_and_controls_require_owner(client):
    headers = _user(client)
    stranger = _user(client)
    node_id, agent = _node(client, headers, "leave-pc")
    denied = client.post(
        f"/v1/compute/nodes/{node_id}/controls",
        json={"paused": True},
        headers=stranger,
    )
    assert denied.status_code == 404
    left = client.delete(f"/v1/compute/nodes/{node_id}", headers=headers)
    assert left.status_code == 204
    gone = client.post(
        f"/v1/compute/nodes/{node_id}/heartbeat", headers=agent, json=METRICS
    )
    assert gone.status_code == 403
    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["enabled"] is False


def test_agent_talks_only_to_ancap():
    from pathlib import Path

    source = Path("scripts/compute_agent.py").read_text(encoding="utf-8")
    assert "Talks only to ANCAP_API" in source
    assert "does not copy itself, scan the local network, or change the owner" in source
    assert "192.168." not in source
    assert "nmap" not in source
