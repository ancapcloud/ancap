"""Stage 3: health reserve before user answers and paid jobs."""

import asyncio
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db.models import ComputeNode
from app.db.session import SessionLocal
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_reserve import RESERVE_METRICS, fill_health_reserve

METRICS = {
    **RESERVE_METRICS,
    "cpu_percent": 12,
}


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"health-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Health",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers


def _ready_node(client, headers, name="spare"):
    created = client.post("/v1/compute/nodes", json={"name": name}, headers=headers)
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {"X-Node-Token": created.json()["token"], "Authorization": ""}
    path = f"/v1/compute/nodes/{node_id}"
    beat = client.post(path + "/heartbeat", headers=agent, json=METRICS)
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


async def _stale_except(keep_ids):
    keep = {str(item) for item in keep_ids}
    async with SessionLocal.begin() as session:
        rows = (await session.scalars(select(ComputeNode))).all()
        for node in rows:
            if str(node.id) not in keep and node.seen_at is not None:
                node.seen_at = node.seen_at - timedelta(minutes=10)
                node.reserve_purpose = None


def _reserve(client, headers):
    response = client.get("/v1/compute/health-reserve", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _fail_open_jobs():
    from sqlalchemy import update

    from app.db.models import ComputeJob

    async with SessionLocal.begin() as session:
        await session.execute(
            update(ComputeJob)
            .where(ComputeJob.status.in_(("queued", "running")))
            .values(status="failed", lease_id=None, lease_until=None)
        )


def test_health_reserve_requires_auth(client):
    denied = client.get(
        "/v1/compute/health-reserve", headers={"Authorization": ""}
    )
    assert denied.status_code in (401, 403)


def test_thin_reserve_blocks_optional_jobs_but_keeps_queue(client, monkeypatch):
    from app.config import get_settings

    headers = _user(client)
    other = _user(client)
    first, agent, path = _ready_node(client, headers, "thin-a")
    second, second_agent, second_path = _ready_node(client, other, "thin-b")
    asyncio.run(_stale_except([first, second]))
    asyncio.run(_fail_open_jobs())
    client.post(path + "/heartbeat", headers=agent, json=METRICS)
    client.post(second_path + "/heartbeat", headers=second_agent, json=METRICS)

    view = _reserve(client, headers)
    assert view["status"] == "thin"
    assert view["reserved"] == 2
    assert view["remainder"] == 0
    assert view["waiting_pays_acp"] is False
    assert view["takes_busy_owner_machine"] is False
    assert view["takes_paused_node"] is False
    assert view["takes_unjoined_computer"] is False
    assert set(view["purposes"]) == {
        "health",
        "queue",
        "fallback",
        "reroute",
        "burst",
    }

    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    offered = client.post(
        path + "/offer", headers=headers, json={"price_eur": "0.02"}
    )
    assert offered.status_code == 204, offered.text
    matched = client.get("/v1/compute/match?max_eur=1", headers=other)
    assert matched.status_code == 200
    assert matched.json() is None

    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=other
    )
    assert job.status_code == 200, job.text
    claimed = None
    claimed_path = None
    claimed_agent = None
    claimed_headers = None
    for claim_path, claim_agent, claim_headers in (
        (path, agent, headers),
        (second_path, second_agent, other),
    ):
        response = client.post(claim_path + "/claim", headers=claim_agent)
        assert response.status_code == 200, response.text
        if response.json():
            claimed = response.json()
            claimed_path = claim_path
            claimed_agent = claim_agent
            claimed_headers = claim_headers
            break
    assert claimed and claimed["id"] == job.json()["id"]
    done = client.post(
        claimed_path + "/jobs/" + job.json()["id"],
        headers=claimed_agent,
        json={
            "lease_id": claimed["lease_id"],
            "counts": word_counts(claimed["text"]),
        },
    )
    assert done.status_code == 200, done.text
    listed = client.get("/v1/compute/nodes", headers=claimed_headers).json()[0]
    assert listed["verified_jobs"] == 1
    waiting_headers = other if claimed_headers is headers else headers
    waiting = client.get("/v1/compute/nodes", headers=waiting_headers).json()[0]
    assert waiting["verified_jobs"] == 0
    assert waiting["estimated_acp"] == "0.00"


def test_sufficient_reserve_keeps_remainder_for_paid_jobs(client, monkeypatch):
    from app.config import get_settings

    fleet = fill_health_reserve(client)
    seller = _user(client)
    buyer = _user(client)
    node_id, agent, path = _ready_node(client, seller, "paid-remainder")
    asyncio.run(
        _stale_except([node_id, *[item[0].rsplit("/", 1)[-1] for item in fleet.agents]])
    )
    fleet.beat(client)
    client.post(path + "/heartbeat", headers=agent, json=METRICS)

    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    offered = client.post(
        path + "/offer", headers=seller, json={"price_eur": "0.02"}
    )
    assert offered.status_code == 204, offered.text
    fleet.beat(client)
    view = _reserve(client, seller)
    assert view["status"] == "sufficient"
    assert view["reserved"] >= 5
    assert view["remainder"] >= 1
    matched = client.get("/v1/compute/match?max_eur=1", headers=buyer).json()
    assert matched is not None, view
    assert matched["node_id"] == node_id

    reserved_path, reserved_agent = fleet.agents[0]
    blocked = client.post(reserved_path + "/provider/claim", headers=reserved_agent)
    assert blocked.status_code == 200
    assert blocked.json() is None
    unpaid = client.get("/v1/compute/nodes", headers=seller).json()
    assert all(row["estimated_acp"] == "0.00" for row in unpaid)


def test_reserve_skips_busy_paused_and_needs_join(client):
    headers = _user(client)
    fleet = fill_health_reserve(client)
    busy_id, busy_agent, busy_path = _ready_node(client, headers, "busy-owner")
    paused_headers = _user(client)
    paused_id, paused_agent, paused_path = _ready_node(
        client, paused_headers, "paused-node"
    )
    keep = [
        busy_id,
        paused_id,
        *[item[0].rsplit("/", 1)[-1] for item in fleet.agents],
    ]
    asyncio.run(_stale_except(keep))
    fleet.beat(client)

    busy = client.post(
        busy_path + "/heartbeat",
        headers=busy_agent,
        json={**METRICS, "cpu_percent": 95},
    )
    assert busy.status_code == 204
    paused = client.post(
        f"/v1/compute/nodes/{paused_id}/controls",
        json={"paused": True},
        headers=paused_headers,
    )
    assert paused.status_code == 200, paused.text
    client.post(paused_path + "/heartbeat", headers=paused_agent, json=METRICS)

    view = _reserve(client, headers)
    assert view["status"] == "sufficient"
    assert view["eligible"] == 5
    listed = {
        row["id"]: row
        for row in client.get("/v1/compute/nodes", headers=headers).json()
    }
    assert listed[busy_id]["metrics"]["cpu_percent"] == 95

    refused = client.post(
        "/v1/compute/nodes",
        json={"name": "no-join"},
        headers=_user_without_consent(client),
    )
    assert refused.status_code == 403


def _user_without_consent(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"nojoin-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "NoJoin",
        },
    )
    assert response.status_code in (200, 201), response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_dropped_reserve_node_is_replaced_from_joined_spare(client):
    fleet = fill_health_reserve(client)
    extra = _user(client)
    extra_id, extra_agent, extra_path = _ready_node(client, extra, "hydra-spare")
    keep = [extra_id, *[item[0].rsplit("/", 1)[-1] for item in fleet.agents]]
    asyncio.run(_stale_except(keep))
    fleet.beat(client)
    client.post(extra_path + "/heartbeat", headers=extra_agent, json=METRICS)
    before = _reserve(client, extra)
    assert before["status"] == "sufficient"
    assert before["remainder"] >= 1

    remaining = fleet.agents[1:]
    asyncio.run(
        _stale_except(
            [extra_id, *[item[0].rsplit("/", 1)[-1] for item in remaining]]
        )
    )
    for path, agent in remaining:
        client.post(path + "/heartbeat", headers=agent, json=RESERVE_METRICS)
    client.post(extra_path + "/heartbeat", headers=extra_agent, json=METRICS)
    after = _reserve(client, extra)
    assert after["status"] == "sufficient"
    assert after["reserved"] >= 5
    listed = client.get("/v1/compute/nodes", headers=extra).json()[0]
    assert listed["id"] == extra_id
    assert listed["estimated_acp"] == "0.00"
    assert listed["verified_jobs"] == 0


def test_provider_claim_rechecks_current_consent_and_heartbeat(client, monkeypatch):
    from app.db.models import ComputeNodeConsent
    from app.services import pc_provider

    fleet = fill_health_reserve(client, count=6)
    headers = _user(client)
    created = client.post(
        "/v1/compute/nodes", headers=headers, json={"name": "provider-without-benchmark"}
    )
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    agent = {"X-Node-Token": created.json()["token"], "Authorization": ""}
    path = f"/v1/compute/nodes/{node_id}"
    keep = [node_id, *[item[0].rsplit("/", 1)[-1] for item in fleet.agents]]
    asyncio.run(_stale_except(keep))
    fleet.beat(client)

    def beat():
        response = client.post(
            path + "/heartbeat", headers=agent, json={**METRICS, "qwen": True}
        )
        assert response.status_code == 204, response.text

    beat()
    assert _reserve(client, headers)["status"] == "sufficient"
    taken = []

    async def take(node):
        taken.append(str(node.id))
        return None  # Mock broker, never deliver a real or paid request.

    monkeypatch.setattr(pc_provider, "take", take)

    def claim():
        response = client.post(path + "/provider/claim", headers=agent)
        assert response.status_code == 200, response.text
        assert response.json() is None

    claim()
    assert taken == [node_id]  # A valid provider need not fill the reserve.

    async def expire_terms():
        async with SessionLocal.begin() as session:
            node = await session.get(ComputeNode, node_id)
            consent = await session.scalar(
                select(ComputeNodeConsent).where(ComputeNodeConsent.owner_id == node.owner_id)
            )
            # Simulate the terms being superseded, preserving the node's
            # active token and unpaused state (not the withdrawal API).
            consent.terms_version = "obsolete"

    asyncio.run(expire_terms())
    assert client.get("/v1/compute/node-consent", headers=headers).json()["accepted"] is False
    assert _reserve(client, headers)["status"] == "sufficient"
    claim()
    assert taken == [node_id]

    grant_node_consent(client, headers)
    beat()
    claim()
    assert taken == [node_id, node_id]

    # The rest of the fleet is online but this node's heartbeat is stale.
    asyncio.run(_stale_except(keep[1:]))
    fleet.beat(client)
    assert _reserve(client, headers)["status"] == "sufficient"
    claim()
    assert taken == [node_id, node_id]
