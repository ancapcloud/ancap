"""Stage 9: drop, pause, return, and coordinator-unavailable reassembly."""

import asyncio
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db.models import ComputeNode
from app.db.session import SessionLocal
from app.services.compute_pilot import word_counts
from app.services import compute_reassembly
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes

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
            "email": f"reasm-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Reasm",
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


async def _stale(node_id):
    async with SessionLocal.begin() as session:
        node = await session.scalar(select(ComputeNode).where(ComputeNode.id == node_id))
        node.seen_at = node.seen_at - timedelta(minutes=10)


async def _clear_open_jobs():
    from sqlalchemy import update
    from app.db.models import ComputeJob

    async with SessionLocal.begin() as session:
        await session.execute(
            update(ComputeJob)
            .where(ComputeJob.status.in_(("queued", "running")))
            .values(status="failed", lease_id=None, lease_until=None)
        )


def _pair(client):
    first = _user(client)
    second = _user(client)
    first_id, first_agent, first_path = _ready_node(client, first, "one")
    second_id, second_agent, second_path = _ready_node(client, second, "two")
    asyncio.run(isolate_nodes([first_id, second_id]))
    asyncio.run(_clear_open_jobs())
    client.post(first_path + "/heartbeat", headers=first_agent, json=METRICS)
    client.post(second_path + "/heartbeat", headers=second_agent, json=METRICS)
    return (
        (first, first_id, first_agent, first_path),
        (second, second_id, second_agent, second_path),
    )


def _take(client, nodes, job_id):
    claimed = None
    winner = None
    for owner, node_id, agent, path in nodes:
        task = _claim(client, path, agent)
        if task:
            claimed = task
            winner = (owner, node_id, agent, path)
            break
    assert claimed and claimed["id"] == job_id
    other = nodes[1] if winner[1] == nodes[0][1] else nodes[0]
    return claimed, winner, other


def test_silent_node_drops_and_unfinished_job_is_reassigned(client):
    nodes = _pair(client)
    owner = nodes[0][0]
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    claimed, winner, other = _take(client, nodes, job["id"])
    asyncio.run(_stale(winner[1]))
    client.post(other[3] + "/heartbeat", headers=other[2], json=METRICS)
    skipped = client.post(winner[3] + "/claim", headers=winner[2])
    assert skipped.status_code in (200, 409), skipped.text
    if skipped.status_code == 200:
        assert skipped.json() is None
    rerouted = _claim(client, other[3], other[2])
    assert rerouted["id"] == job["id"]
    listed = client.get("/v1/compute/nodes", headers=winner[0]).json()[0]
    assert listed["dropped"] is True
    assert listed["drop_reason"] == "silent"
    assert listed["in_working_graph"] is False
    cabinet = client.get("/v1/cabinet/connections", headers=winner[0]).json()
    cards = [row for row in cabinet["devices"] if row["kind"] == "compute_node"]
    assert cards[0]["status"] == "dropped"
    assert cabinet["continues_on_remaining_nodes"] is True
    view = client.get("/v1/compute/reassembly", headers=winner[0]).json()
    assert view["continues_on_remaining_nodes"] is True
    assert view["searches_other_machines"] is False
    assert view["copies_agent"] is False
    assert view["infects"] is False
    _finish(client, other[3], other[2], rerouted)
    assert claimed["lease_id"] != rerouted["lease_id"]


def test_paused_node_drops_and_job_moves_to_remaining_node(client):
    nodes = _pair(client)
    owner = nodes[0][0]
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    claimed, winner, other = _take(client, nodes, job["id"])
    paused = client.post(
        f"/v1/compute/nodes/{winner[1]}/controls",
        json={"paused": True},
        headers=winner[0],
    )
    assert paused.status_code == 200, paused.text
    assert paused.json()["paused"] is True
    assert paused.json()["dropped"] is True
    client.post(other[3] + "/heartbeat", headers=other[2], json=METRICS)
    skipped = _claim(client, winner[3], winner[2])
    rerouted = _claim(client, other[3], other[2])
    assert skipped is None
    assert rerouted["id"] == job["id"]
    cabinet = client.get("/v1/cabinet/connections", headers=winner[0]).json()
    cards = [row for row in cabinet["devices"] if row["kind"] == "compute_node"]
    assert cards[0]["status"] == "paused"
    assert cabinet["continues_on_remaining_nodes"] is True
    _finish(client, other[3], other[2], rerouted)
    assert claimed["id"] == rerouted["id"]


def test_returned_node_with_consent_can_take_spare_capacity_again(client):
    nodes = _pair(client)
    owner = nodes[0][0]
    first_job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    claimed, winner, other = _take(client, nodes, first_job["id"])
    paused = client.post(
        f"/v1/compute/nodes/{winner[1]}/controls",
        json={"paused": True},
        headers=winner[0],
    )
    assert paused.status_code == 200, paused.text
    client.post(other[3] + "/heartbeat", headers=other[2], json=METRICS)
    rerouted = _claim(client, other[3], other[2])
    assert rerouted["id"] == first_job["id"]
    _finish(client, other[3], other[2], rerouted)

    resumed = client.post(
        f"/v1/compute/nodes/{winner[1]}/controls",
        json={"paused": False},
        headers=winner[0],
    )
    assert resumed.status_code == 200, resumed.text
    client.post(winner[3] + "/heartbeat", headers=winner[2], json=METRICS)
    client.post(other[3] + "/heartbeat", headers=other[2], json=METRICS)
    listed = client.get("/v1/compute/nodes", headers=winner[0]).json()[0]
    assert listed["paused"] is False
    assert listed["dropped"] is False
    assert listed["in_working_graph"] is True

    second = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    taken = None
    taker = None
    for path, agent, node_id in (
        (winner[3], winner[2], winner[1]),
        (other[3], other[2], other[1]),
    ):
        task = _claim(client, path, agent)
        if task:
            taken = task
            taker = (path, agent, node_id)
            break
    assert taken and taken["id"] == second["id"]
    _finish(client, taker[0], taker[1], taken)

    third = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    returned = _claim(client, winner[3], winner[2])
    spare = _claim(client, other[3], other[2])
    got = returned or spare
    assert got and got["id"] == third["id"]
    if returned:
        _finish(client, winner[3], winner[2], returned)
    else:
        _finish(client, other[3], other[2], spare)
    assert claimed["id"] == first_job["id"]


def test_coordinator_unavailable_assigns_no_new_work(client):
    nodes = _pair(client)
    owner = nodes[0][0]
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    compute_reassembly.set_coordinator_available(False)
    try:
        first = _claim(client, nodes[0][3], nodes[0][2])
        second = _claim(client, nodes[1][3], nodes[1][2])
        assert first is None
        assert second is None
        view = client.get("/v1/compute/reassembly", headers=owner).json()
        assert view["coordinator_available"] is False
        assert view["assigns_new_work"] is False
        assert view["searches_other_machines"] is False
        pending = client.get("/v1/compute/jobs/" + job["id"], headers=owner).json()
        assert pending["status"] == "queued"
    finally:
        compute_reassembly.set_coordinator_available(None)
    client.post(nodes[0][3] + "/heartbeat", headers=nodes[0][2], json=METRICS)
    client.post(nodes[1][3] + "/heartbeat", headers=nodes[1][2], json=METRICS)
    taken = None
    for _owner, _node_id, agent, path in nodes:
        task = _claim(client, path, agent)
        if task:
            taken = (path, agent, task)
            break
    assert taken and taken[2]["id"] == job["id"]
    _finish(client, taken[0], taken[1], taken[2])
