"""Stage 5: one coordinator result, reroute on failure, recorded ACP only."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import update

from app.db.models import ComputeJob, LedgerEventTypeEnum
from app.db.session import SessionLocal
from app.services import compute_queue, ledger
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
            "email": f"settle-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Settle",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers, response.json()["user"]["id"] if "user" in response.json() else None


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


async def _user_balance(user_id):
    async with SessionLocal.begin() as session:
        account = await ledger.get_or_create_account(session, "user", UUID(str(user_id)))
        balances = await ledger.balance_for_account(session, account.id, "ACP")
        return balances.get("ACP", 0)


def test_heartbeat_and_reserve_wait_do_not_pay(client):
    headers, user_id = _user(client)
    if user_id is None:
        me = client.get("/v1/users/me", headers=headers).json()
        user_id = me["id"]
    before = asyncio.run(_user_balance(user_id))
    node_id, agent, path = _ready_node(client, headers, "idle-pay")
    asyncio.run(isolate_nodes([node_id]))
    asyncio.run(_clear_open_jobs())
    for _ in range(3):
        beat = client.post(path + "/heartbeat", headers=agent, json=METRICS)
        assert beat.status_code == 204
        claimed = client.post(path + "/claim", headers=agent)
        assert claimed.status_code == 200
        assert claimed.json() is None
    listed = client.get("/v1/compute/nodes", headers=headers).json()[0]
    assert listed["earned_acp"] in ("0", "0.00", 0)
    assert Decimal(str(listed["earned_acp"])) == Decimal("0")
    assert asyncio.run(_user_balance(user_id)) == before


def test_failed_job_reroutes_and_coordinator_keeps_one_result(client):
    owner, _ = _user(client)
    other, _ = _user(client)
    first_id, first_agent, first_path = _ready_node(client, owner, "first")
    second_id, second_agent, second_path = _ready_node(client, other, "second")
    asyncio.run(isolate_nodes([first_id, second_id]))
    asyncio.run(_clear_open_jobs())
    client.post(first_path + "/heartbeat", headers=first_agent, json=METRICS)
    client.post(second_path + "/heartbeat", headers=second_agent, json=METRICS)

    _drain_queue(client, ((first_path, first_agent), (second_path, second_agent)))
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    claimed = None
    winner = None
    for path, agent, node_id in (
        (first_path, first_agent, first_id),
        (second_path, second_agent, second_id),
    ):
        task = client.post(path + "/claim", headers=agent).json()
        if task:
            claimed = task
            winner = (path, agent, node_id)
            break
    assert claimed and claimed["id"] == job["id"]
    failed = client.post(
        winner[0] + "/jobs/" + job["id"],
        headers=winner[1],
        json={"lease_id": claimed["lease_id"], "counts": {"bad": 1}},
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "queued"
    assert failed.json().get("result") in (None, {})

    other_node = (
        (second_path, second_agent, second_id)
        if winner[2] == first_id
        else (first_path, first_agent, first_id)
    )
    retry_failed = client.post(winner[0] + "/claim", headers=winner[1]).json()
    rerouted = client.post(other_node[0] + "/claim", headers=other_node[1]).json()
    assert retry_failed is None
    assert rerouted["id"] == job["id"]
    done = client.post(
        other_node[0] + "/jobs/" + job["id"],
        headers=other_node[1],
        json={"lease_id": rerouted["lease_id"], "counts": word_counts(rerouted["text"])},
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "verified"
    assert body["result"] == word_counts(rerouted["text"])
    again = client.get("/v1/compute/jobs/" + job["id"], headers=owner).json()
    assert again["status"] == "verified"
    assert again["result"] == body["result"]
    stale = client.post(
        winner[0] + "/jobs/" + job["id"],
        headers=winner[1],
        json={"lease_id": claimed["lease_id"], "counts": word_counts(claimed["text"])},
    )
    assert stale.status_code == 409
    paid_owner = other if other_node[2] == second_id else owner
    row = client.get("/v1/compute/nodes", headers=paid_owner).json()[0]
    assert row["verified_jobs"] == 1
    assert Decimal(str(row["earned_acp"])) == Decimal("0")
    assert row["estimated_acp"] == "0.95"


async def _clear_open_jobs():
    async with SessionLocal.begin() as session:
        await session.execute(
            update(ComputeJob)
            .where(ComputeJob.status.in_(("queued", "running")))
            .values(status="failed", lease_id=None, lease_until=None)
        )


def _drain_queue(client, workers):
    for _ in range(30):
        progressed = False
        for path, agent in workers:
            task = client.post(path + "/claim", headers=agent).json()
            if not task:
                continue
            progressed = True
            client.post(
                path + "/jobs/" + task["id"],
                headers=agent,
                json={"lease_id": task["lease_id"], "counts": word_counts(task["text"])},
            )
        if not progressed:
            return


def test_timeout_reroutes_queue_job(client, monkeypatch):
    owner, _ = _user(client)
    other, _ = _user(client)
    first_id, first_agent, first_path = _ready_node(client, owner, "slow")
    second_id, second_agent, second_path = _ready_node(client, other, "spare")
    asyncio.run(isolate_nodes([first_id, second_id]))
    asyncio.run(_clear_open_jobs())
    client.post(first_path + "/heartbeat", headers=first_agent, json=METRICS)
    client.post(second_path + "/heartbeat", headers=second_agent, json=METRICS)
    _drain_queue(client, ((first_path, first_agent), (second_path, second_agent)))
    job = client.post(
        "/v1/compute/jobs", json={"request_id": str(uuid4())}, headers=owner
    ).json()
    claimed = None
    winner = None
    for path, agent, node_id in (
        (first_path, first_agent, first_id),
        (second_path, second_agent, second_id),
    ):
        task = client.post(path + "/claim", headers=agent).json()
        if task:
            claimed = task
            winner = (path, agent, node_id)
            break
    assert claimed and claimed["id"] == job["id"]
    future = compute_queue.now() + timedelta(seconds=65)
    monkeypatch.setattr(compute_queue, "now", lambda: future)
    monkeypatch.setattr("app.services.compute_clock.now", lambda: future)
    other_node = (
        (second_path, second_agent, second_id)
        if winner[2] == first_id
        else (first_path, first_agent, first_id)
    )
    client.post(other_node[0] + "/heartbeat", headers=other_node[1], json=METRICS)
    client.post(winner[0] + "/heartbeat", headers=winner[1], json=METRICS)
    skipped = client.post(winner[0] + "/claim", headers=winner[1]).json()
    taken = client.post(other_node[0] + "/claim", headers=other_node[1]).json()
    assert skipped is None
    assert taken["id"] == job["id"]
    assert taken["lease_id"] != claimed["lease_id"]


def test_paid_order_reroutes_then_pays_completing_owner(client, monkeypatch):
    from app.config import get_settings

    fleet = fill_health_reserve(client)
    buyer_headers, buyer_id = _user(client)
    seller_headers, seller_id = _user(client)
    backup_headers, backup_id = _user(client)
    if buyer_id is None:
        buyer_id = client.get("/v1/users/me", headers=buyer_headers).json()["id"]
        seller_id = client.get("/v1/users/me", headers=seller_headers).json()["id"]
        backup_id = client.get("/v1/users/me", headers=backup_headers).json()["id"]
    seller_node, seller_agent, seller_path = _ready_node(
        client, seller_headers, "paid-a"
    )
    backup_node, backup_agent, backup_path = _ready_node(
        client, backup_headers, "paid-b"
    )
    keep = [
        seller_node,
        backup_node,
        *[item[0].rsplit("/", 1)[-1] for item in fleet.agents],
    ]
    asyncio.run(isolate_nodes(keep))
    fleet.beat(client)
    client.post(seller_path + "/heartbeat", headers=seller_agent, json=METRICS)
    client.post(backup_path + "/heartbeat", headers=backup_agent, json=METRICS)
    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    for path, headers in ((seller_path, seller_headers), (backup_path, backup_headers)):
        offered = client.post(path + "/offer", headers=headers, json={"price_eur": "0.02"})
        assert offered.status_code == 204, offered.text
    fleet.beat(client)
    client.post(seller_path + "/heartbeat", headers=seller_agent, json=METRICS)
    client.post(backup_path + "/heartbeat", headers=backup_agent, json=METRICS)

    async def fund():
        async with SessionLocal.begin() as session:
            account = await ledger.get_or_create_account(
                session, "user", UUID(str(buyer_id))
            )
            await ledger.append_event(
                session,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal("5"),
                dst_account_id=account.id,
            )

    asyncio.run(fund())
    bought = client.post(
        "/v1/compute/orders",
        headers=buyer_headers,
        json={
            "request_id": str(uuid4()),
            "node_id": seller_node,
            "public_text": "alpha beta alpha",
            "consent_public": True,
            "confirmed_acp": "2.00",
        },
    )
    assert bought.status_code == 200, bought.text
    work = client.post(seller_path + "/work", headers=seller_agent).json()
    failed = client.post(
        seller_path + "/work/" + work["id"],
        headers=seller_agent,
        json={"lease_id": work["lease_id"], "counts": {"wrong": 1}},
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "queued"
    pending = client.get(
        "/v1/compute/orders/" + bought.json()["id"], headers=buyer_headers
    ).json()
    assert pending["status"] == "queued"
    backup_work = client.post(backup_path + "/work", headers=backup_agent).json()
    assert backup_work["id"] == bought.json()["id"]
    from app.services.compute_catalog import evaluate

    counts = evaluate("count", "alpha beta alpha")
    paid = client.post(
        backup_path + "/work/" + backup_work["id"],
        headers=backup_agent,
        json={"lease_id": backup_work["lease_id"], "counts": counts},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"
    seller_row = client.get("/v1/compute/nodes", headers=seller_headers).json()[0]
    backup_row = client.get("/v1/compute/nodes", headers=backup_headers).json()[0]
    assert Decimal(str(seller_row["earned_acp"])) == Decimal("0")
    assert Decimal(str(backup_row["earned_acp"])) == Decimal("1.90")
    earnings = client.get("/v1/ai-models/earnings", headers=backup_headers).json()
    assert Decimal(earnings["total_acp"]) >= Decimal("1.90")
    recorded = client.get("/v1/compute/nodes", headers=seller_headers).json()
    assert recorded[0]["id"] == seller_node
