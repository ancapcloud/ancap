"""Stage 4: Dijkstra job routing after the health reserve."""

import asyncio
from uuid import uuid4

from app.db.models import ComputeNode
from app.db.session import SessionLocal
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes
from tests.compute_reserve import fill_health_reserve

METRICS = {
    "cpu_count": 8,
    "cpu_percent": 12,
    "ram_total_mb": 4096,
    "ram_used_mb": 512,
    "catalog_v2": True,
}


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"route-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Route",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers


def _ready_node(client, headers, name, metrics=None):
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


def _claim(client, path, agent):
    response = client.post(path + "/claim", headers=agent)
    assert response.status_code == 200, response.text
    return response.json()


def _finish(client, path, agent, task):
    done = client.post(
        path + "/jobs/" + task["id"],
        headers=agent,
        json={"lease_id": task["lease_id"], "counts": word_counts(task["text"])},
    )
    assert done.status_code == 200, done.text
    return done.json()


async def _routing_load(node_id):
    async with SessionLocal.begin() as session:
        node = await session.get(ComputeNode, node_id)
        return int(node.routing_load or 0)


def test_dijkstra_assigns_the_lighter_free_node(client):
    owner = _user(client)
    other = _user(client)
    slow_id, slow_agent, slow_path = _ready_node(
        client, owner, "slow", {**METRICS, "cpu_percent": 40}
    )
    fast_id, fast_agent, fast_path = _ready_node(
        client, other, "fast", {**METRICS, "cpu_percent": 6}
    )
    asyncio.run(isolate_nodes([slow_id, fast_id]))
    client.post(slow_path + "/heartbeat", headers=slow_agent, json={**METRICS, "cpu_percent": 40})
    client.post(fast_path + "/heartbeat", headers=fast_agent, json={**METRICS, "cpu_percent": 6})

    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    )
    assert job.status_code == 200, job.text
    skipped = _claim(client, slow_path, slow_agent)
    taken = _claim(client, fast_path, fast_agent)
    assert skipped is None
    assert taken["id"] == job.json()["id"]
    _finish(client, fast_path, fast_agent, taken)


def test_load_update_spreads_the_next_job(client):
    first_owner = _user(client)
    second_owner = _user(client)
    first_id, first_agent, first_path = _ready_node(client, first_owner, "one")
    second_id, second_agent, second_path = _ready_node(client, second_owner, "two")
    asyncio.run(isolate_nodes([first_id, second_id]))
    client.post(first_path + "/heartbeat", headers=first_agent, json=METRICS)
    client.post(second_path + "/heartbeat", headers=second_agent, json=METRICS)

    first_job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=first_owner
    ).json()
    claimed = None
    winner = None
    for path, agent, node_id in (
        (first_path, first_agent, first_id),
        (second_path, second_agent, second_id),
    ):
        task = _claim(client, path, agent)
        if task:
            claimed = task
            winner = (path, agent, node_id)
            break
    assert claimed and claimed["id"] == first_job["id"]
    _finish(client, winner[0], winner[1], claimed)
    assert asyncio.run(_routing_load(winner[2])) >= 1

    second_job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=first_owner
    ).json()
    other = (
        (second_path, second_agent, second_id)
        if winner[2] == first_id
        else (first_path, first_agent, first_id)
    )
    again = _claim(client, winner[0], winner[1])
    spread = _claim(client, other[0], other[1])
    assert again is None
    assert spread["id"] == second_job["id"]
    _finish(client, other[0], other[1], spread)


def test_paused_and_over_ceiling_nodes_stay_out_of_the_graph(client):
    owner = _user(client)
    paused_owner = _user(client)
    free_id, free_agent, free_path = _ready_node(client, owner, "free")
    paused_id, paused_agent, paused_path = _ready_node(
        client, paused_owner, "paused"
    )
    busy_id, busy_agent, busy_path = _ready_node(
        client, owner, "busy", {**METRICS, "cpu_percent": 95}
    )
    asyncio.run(isolate_nodes([free_id, paused_id, busy_id]))
    paused = client.post(
        f"/v1/compute/nodes/{paused_id}/controls",
        json={"paused": True},
        headers=paused_owner,
    )
    assert paused.status_code == 200, paused.text
    client.post(free_path + "/heartbeat", headers=free_agent, json=METRICS)
    client.post(paused_path + "/heartbeat", headers=paused_agent, json=METRICS)
    client.post(
        busy_path + "/heartbeat",
        headers=busy_agent,
        json={**METRICS, "cpu_percent": 95},
    )

    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    assert _claim(client, paused_path, paused_agent) is None
    assert _claim(client, busy_path, busy_agent) is None
    taken = _claim(client, free_path, free_agent)
    assert taken["id"] == job["id"]
    _finish(client, free_path, free_agent, taken)


def test_health_reserve_stays_first_for_optional_jobs(client, monkeypatch):
    from app.config import get_settings

    fleet = fill_health_reserve(client)
    seller = _user(client)
    buyer = _user(client)
    node_id, agent, path = _ready_node(client, seller, "paid")
    keep = [node_id, *[item[0].rsplit("/", 1)[-1] for item in fleet.agents]]
    asyncio.run(isolate_nodes(keep))
    fleet.beat(client)
    client.post(path + "/heartbeat", headers=agent, json=METRICS)

    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    offered = client.post(path + "/offer", headers=seller, json={"price_eur": "0.02"})
    assert offered.status_code == 204, offered.text
    fleet.beat(client)
    reserve = client.get("/v1/compute/health-reserve", headers=seller).json()
    assert reserve["status"] == "sufficient"
    matched = client.get("/v1/compute/match?max_eur=1", headers=buyer).json()
    assert matched is not None
    assert matched["node_id"] == node_id

    reserved_path, reserved_agent = fleet.agents[0]
    blocked = client.post(reserved_path + "/provider/claim", headers=reserved_agent)
    assert blocked.status_code == 200
    assert blocked.json() is None
