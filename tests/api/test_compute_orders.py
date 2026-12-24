import asyncio
import os
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.config import get_settings
from app.db.models import ComputeNode, LedgerEventTypeEnum
from app.db.session import SessionLocal
from app.services import compute_orders as orders
from app.services import ledger
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_reserve import fill_health_reserve


def test_compute_trading(client, monkeypatch):
    base = "/v1/compute"

    def user():
        resp = client.post(
            "/v1/auth/users",
            headers={"Authorization": ""},
            json={
                "email": f"worker-{uuid4().hex}@test.com",
                "password": "test-pass-12345",
                "display_name": "Owner",
            },
        )
        headers = {"Authorization": "Bearer " + resp.json()["access_token"]}
        grant_node_consent(client, headers)
        return headers

    fleet = fill_health_reserve(client)
    buyer = user()
    seller = user()

    def node(owner):
        resp = client.post(base + "/nodes", headers=owner, json={"name": "Test"}).json()
        return (
            base + "/nodes/" + resp["id"],
            {"X-Node-Token": resp["token"], "Authorization": ""},
            resp["id"],
        )

    path, h, key = node(seller)
    _, _, buyer_node = node(buyer)
    metrics = {
        "catalog_v2": True,
        "cpu_percent": 5,
        "cpu_count": 4,
        "ram_total_mb": 4096,
        "ram_used_mb": 256,
    }

    def heartbeat(data):
        r = client.post(path + "/heartbeat", headers=h, json=data)
        assert r.status_code == 204

    heartbeat(metrics)

    def offer():
        return client.post(path + "/offer", headers=seller, json={"price_eur": "0.02"})

    def get_work():
        resp = client.post(path + "/work", headers=h)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def proof(job, counts):
        return client.post(
            path + "/work/" + job["id"],
            headers=h,
            json={"lease_id": job["lease_id"], "counts": counts},
        )

    def count(job):
        if os.getenv("TEST_DOCKER_COMPUTE") == "1":
            from scripts.compute_agent import isolated_count

            return isolated_count(job["text"], job["kind"])
        if job["kind"] in ("stats", "lengths"):
            from app.services.compute_catalog import evaluate

            return evaluate(job["kind"], job["text"])
        return word_counts(job["text"])

    def match(maximum="1"):
        fleet.beat(client)
        return client.get(base + "/match?max_eur=" + maximum, headers=buyer).json()

    monkeypatch.setattr(get_settings(), "ff_compute_orders", False)
    failed = proof(get_work(), {"wrong": 1})
    assert failed.json()["status"] == "failed"
    challenge = get_work()
    assert challenge["kind"] == "benchmark"
    response = proof(challenge, count(challenge))
    assert response.json()["status"] == "verified"
    denied = offer()
    assert denied.status_code == 409
    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    assert (
        client.post(
            path + "/offer",
            headers=seller,
            json={"price_eur": "0.02", "floor_eur": "0.03"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            path + "/offer",
            headers=seller,
            json={"price_eur": "0.10", "floor_eur": "0.02"},
        ).status_code
        == 204
    )
    heartbeat({**metrics, "cpu_percent": 40})
    assert Decimal(match("0.06")["price_eur"]) == Decimal("0.06")
    fleet.beat(client)
    report = client.get(base + "/network", headers=buyer).json()
    fleet.beat(client)
    assert (
        client.get(base + "/match?max_eur=1&min_threads=5", headers=buyer).json()
        is None
    )
    fleet.beat(client)
    assert (
        client.get(base + "/match?max_eur=1&min_ram_mb=8192", headers=buyer).json()
        is None
    )
    fleet.beat(client)
    assert (
        client.get(base + "/match?max_eur=1&gpu_only=true", headers=buyer).json()
        is None
    )
    assert report["online"] >= report["idle"] >= 1 and report["offers"]["count"] >= 1
    assert Decimal(report["min_eur"]["count"]) <= Decimal("0.06")
    heartbeat({**metrics, "cpu_percent": 80})
    assert match("0.06") is None
    heartbeat(metrics)
    enabled = offer()
    assert enabled.status_code == 204
    assert match("0.01") is None
    assert match()["node_id"] == key
    second_path, second_headers, second_key = node(seller)
    ping = client.post(second_path + "/heartbeat", headers=second_headers, json=metrics)
    assert ping.status_code == 204
    second_job = client.post(second_path + "/work", headers=second_headers).json()
    checked = client.post(
        second_path + "/work/" + second_key,
        headers=second_headers,
        json={"lease_id": second_job["lease_id"], "counts": count(second_job)},
    )
    assert checked.json()["status"] == "verified"
    for price, expected in (("0.03", key), ("0.01", second_key)):
        listed = client.post(
            second_path + "/offer", headers=seller, json={"price_eur": price}
        )
        assert listed.status_code == 204 and match()["node_id"] == expected
    revoked = client.delete(second_path, headers=seller)
    assert revoked.status_code == 204 and match()["node_id"] == key
    fleet.beat(client)
    assert client.get(base + "/match?max_eur=1", headers=seller).json() is None
    heartbeat({**metrics, "cpu_percent": 95})
    assert match() is None
    heartbeat(metrics)

    async def accounts():
        async with SessionLocal.begin() as s:
            ids = []
            for uid in (buyer_node, key):
                n = await s.get(ComputeNode, uid)
                a = await ledger.get_or_create_account(s, "user", UUID(str(n.owner_id)))
                ids.append(a.id)
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(10),
                dst_account_id=ids[0],
            )
            return ids

    ids = asyncio.run(accounts())

    async def balances():
        async with SessionLocal.begin() as s:
            return [
                (await ledger.balance_for_account(s, aid, "ACP")).get("ACP", 0)
                for aid in ids
            ]

    before = asyncio.run(balances())
    body = {
        "request_id": str(uuid4()),
        "node_id": key,
        "consent_public": True,
        "public_text": "Text text. Sample",
        "confirmed_acp": "2.00",
    }

    def buy(**kwargs):
        fleet.beat(client)
        return client.post(base + "/orders", headers=buyer, json={**body, **kwargs})

    rejected = buy(confirmed_acp="1")
    assert rejected.status_code == 409
    denied = buy(consent_public=False)
    assert denied.status_code == 403
    for _ in range(2):
        purchased = buy()
        assert purchased.status_code == 200, purchased.text
    assert asyncio.run(balances()) == [before[0] - 2, before[1]]
    assert match() is None
    job = get_work()
    assert job["kind"] == "count" and job["text"] == body["public_text"]
    counts = count(job)
    for _ in range(2):
        paid = proof(job, counts)
        assert paid.json()["status"] == "paid"
    paid_balances = [before[0] - 2, before[1] + Decimal("1.90")]
    assert asyncio.run(balances()) == paid_balances
    assert client.get(base + "/orders/" + job["id"], headers=seller).status_code == 404
    assert (
        client.get(base + "/orders/" + job["id"], headers=buyer).json()["counts"]
        == counts
    )
    income = {
        n["id"]: n["earned_acp"]
        for n in client.get(base + "/nodes", headers=seller).json()
    }
    assert income[key] == "1.90" and income[second_key] == "0.00"
    history = client.get(base + "/orders", headers=buyer).json()
    assert history["enabled"] and history["items"][0]["counts"] == counts
    assert history["items"][0]["operation"] == "count"

    async def verify_link():
        import pytest
        from fastapi import HTTPException

        from app.services.compute_catalog import attach

        async with SessionLocal.begin() as s:
            owner_node = await s.get(ComputeNode, buyer_node)
            other_node = await s.get(ComputeNode, key)
            text = await attach(s, owner_node.owner_id, job["id"], "Summarize")
            assert '"text": 2' in text and "Text text. Sample" not in text
            with pytest.raises(HTTPException) as exc:
                await attach(s, other_node.owner_id, job["id"], "Summarize")
            assert exc.value.status_code == 404

    asyncio.run(verify_link())
    assert client.get(base + "/nodes", headers=seller).json()
    for kind in ("stats", "lengths"):
        granted = client.post(
            path + "/offer",
            headers=seller,
            json={"price_eur": "0.02", "operation": kind},
        )
        assert granted.status_code == 204
        assert match() is None
        fleet.beat(client)
        candidate = client.get(
            base + "/match?max_eur=1&operation=" + kind, headers=buyer
        ).json()
        assert candidate["reliability"] and candidate["completed"] >= 1
        bad = buy(request_id=str(uuid4()))
        assert bad.status_code == 409
        placed = buy(request_id=str(uuid4()), operation=kind)
        assert placed.status_code == 200
        task = get_work()
        result = count(task)
        assert task["kind"] == kind
        expected = (
            {"words": 3, "characters": 17, "lines": 1, "unique": 3}
            if kind == "stats"
            else {"4": 1, "5": 1, "6": 1}
        )
        assert result == expected
        verified = proof(task, result)
        assert verified.json()["status"] == "paid"
    paid_balances = asyncio.run(balances())
    third_path, third_headers, third_key = node(seller)
    ping = client.post(third_path + "/heartbeat", headers=third_headers, json=metrics)
    assert ping.status_code == 204
    benchmark = client.post(third_path + "/work", headers=third_headers).json()
    checked = client.post(
        third_path + "/work/" + third_key,
        headers=third_headers,
        json={"lease_id": benchmark["lease_id"], "counts": count(benchmark)},
    )
    assert checked.status_code == 200
    for url, price in ((path, "0.06"), (third_path, "0.05")):
        listed = client.post(url + "/offer", headers=seller, json={"price_eur": price})
        assert listed.status_code == 204
    for policy, chosen in (
        ("price", third_key),
        ("balanced", key),
        ("reliability", key),
    ):
        fleet.beat(client)
        selected = client.get(base + "/match?max_eur=1&policy=" + policy, headers=buyer)
        assert selected.json()["node_id"] == chosen
    removed = client.delete(third_path, headers=seller)
    assert removed.status_code == 204
    assert not client.get(base + "/orders", headers=seller).json()["items"]
    for timeout in (False, True):
        offered = offer()
        assert offered.status_code == 204
        order = buy(request_id=str(uuid4()))
        assert order.status_code == 200
        job = get_work()
        if timeout:
            future = orders.now() + timedelta(seconds=61)
            monkeypatch.setattr(orders, "now", lambda future=future: future)
            monkeypatch.setattr("app.services.compute_clock.now", lambda future=future: future)

            async def sweep():
                async with SessionLocal.begin() as s:
                    await orders.sweep(s)

            asyncio.run(sweep())
        result = proof(job, counts if timeout else {"wrong": 1})
        assert result.json()["status"] == "refunded"
        assert asyncio.run(balances()) == paid_balances


def test_local_device_selection():
    from types import SimpleNamespace

    node = SimpleNamespace(
        metrics={
            "gpu_count": 1,
            "gpu_percent": 0,
            "cpu_percent": 10,
            "ram_total_mb": 4096,
            "ram_used_mb": 256,
        }
    )
    assert orders.device(node) is None
    node.metrics["qwen"] = True
    assert orders.device(node) == "gpu"
    node.metrics["gpu_percent"] = 95
    assert orders.device(node) == "cpu"
    node.metrics["ram_used_mb"] = 3000
    assert orders.device(node) is None
