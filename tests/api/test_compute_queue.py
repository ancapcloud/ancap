from datetime import timedelta
from uuid import uuid4

import asyncio

from app.services import compute_queue
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes


def test_compute_leases(client, monkeypatch):
    def register():
        r = client.post(
            "/v1/auth/users",
            headers={"Authorization": ""},
            json={
                "email": f"node-{uuid4().hex}@test.com",
                "password": "test-pass-12345",
                "display_name": "Tester",
            },
        )
        headers = {"Authorization": "Bearer " + r.json()["access_token"]}
        grant_node_consent(client, headers)
        return headers

    owner = register()
    other = register()
    nodes = "/v1/compute/nodes"
    jobs = "/v1/compute/jobs"

    def agent(name, headers):
        r = client.post(nodes, json={"name": name}, headers=headers)
        assert r.status_code == 201, r.text
        return nodes + "/" + r.json()["id"], {
            "X-Node-Token": r.json()["token"],
            "Authorization": "",
        }

    a, ha = agent("alpha", owner)
    b, hb = agent("beta", other)
    data = {
        "cpu_count": 8,
        "cpu_percent": 22,
        "ram_total_mb": 4096,
        "ram_used_mb": 1500,
        "gpu_count": 1,
        "gpu_percent": 45,
    }
    bad = client.post(a + "/heartbeat", headers=hb, json=data)
    assert bad.status_code == 403
    bad = client.post(a + "/heartbeat", headers=ha, json={**data, "ram_used_mb": 5000})
    assert bad.status_code == 422
    for url, h in ((a, ha), (b, hb)):
        resp = client.post(url + "/heartbeat", headers=h, json=data)
        assert resp.status_code == 204, resp.text
    rows = client.get(nodes, headers=owner).json()
    assert (
        len(rows) == 1 and rows[0]["online"] and rows[0]["metrics"]["gpu_percent"] == 45
    )
    assert "token" not in str(rows)
    asyncio.run(isolate_nodes([a.rsplit("/", 1)[-1], b.rsplit("/", 1)[-1]]))
    for url, h in ((a, ha), (b, hb)):
        resp = client.post(url + "/heartbeat", headers=h, json=data)
        assert resp.status_code == 204, resp.text
    key = str(uuid4())
    for _ in range(2):
        posted = client.post(jobs, headers=other, json={"request_id": key})
        assert posted.json()["id"] == key
    assert client.get(jobs + "/" + key, headers=owner).status_code == 404
    claimed = {
        a: client.post(a + "/claim", headers=ha).json(),
        b: client.post(b + "/claim", headers=hb).json(),
    }
    winners = [path for path, body in claimed.items() if body]
    assert len(winners) == 1
    first_path = winners[0]
    first_headers = ha if first_path == a else hb
    first = claimed[first_path]
    assert first["id"] == key
    other_path = b if first_path == a else a
    other_headers = hb if first_path == a else ha
    empty = client.post(other_path + "/claim", headers=other_headers)
    assert empty.json() is None
    future = compute_queue.now() + timedelta(seconds=65)
    monkeypatch.setattr(compute_queue, "now", lambda: future)
    retry = {
        a: client.post(a + "/claim", headers=ha).json(),
        b: client.post(b + "/claim", headers=hb).json(),
    }
    retry_winners = [path for path, body in retry.items() if body]
    assert len(retry_winners) == 1
    second_path = retry_winners[0]
    second_headers = ha if second_path == a else hb
    second = retry[second_path]
    assert first["lease_id"] != second["lease_id"]

    def result(url, h, task, counts):
        return client.post(
            url + "/jobs/" + key,
            headers=h,
            json={"lease_id": task["lease_id"], "counts": counts},
        )

    stale = result(first_path, first_headers, first, word_counts(first["text"]))
    assert stale.status_code == 409
    wrong = result(second_path, second_headers, second, {"bad": 1})
    assert wrong.json()["status"] == "queued"
    retry = {
        a: client.post(a + "/claim", headers=ha).json(),
        b: client.post(b + "/claim", headers=hb).json(),
    }
    third_winners = [path for path, body in retry.items() if body]
    assert len(third_winners) == 1
    third_path = third_winners[0]
    third_headers = ha if third_path == a else hb
    third = retry[third_path]
    for _ in range(2):
        accepted = result(third_path, third_headers, third, word_counts(third["text"]))
        assert accepted.json()["reward"] == {
            "estimate_only": True,
            "gross_units": 100,
            "fee_units": 5,
            "net_units": 95,
        }
    verified_owner = owner if third_path == a else other
    row = client.get(nodes, headers=verified_owner).json()[0]
    assert row["verified_jobs"] == 1 and row["estimated_acp"] == "0.95"
    denied = client.delete(a, headers=other)
    assert denied.status_code == 404
    removed = client.delete(a, headers=owner)
    assert removed.status_code == 204
    denied = client.post(a + "/heartbeat", headers=ha, json=data)
    assert denied.status_code == 403
    monkeypatch.setattr(compute_queue, "now", lambda: future + timedelta(seconds=45))
    assert not client.get(nodes, headers=other).json()[0]["online"]


def test_agent_tick(client):
    import importlib.util
    import os

    import httpx
    import pytest

    from scripts import compute_agent

    if not importlib.util.find_spec("psutil"):
        pytest.skip("Optional node telemetry dependency not installed")
    grant_node_consent(client)
    registered = client.post("/v1/compute/nodes", json={"name": "local-agent"}).json()
    asyncio.run(isolate_nodes([registered["id"]]))
    job = client.post("/v1/compute/jobs", json={"request_id": str(uuid4())}).json()

    def forward(request):
        response = client.post(
            request.url.path,
            content=request.content,
            headers={
                "Authorization": "",
                "X-Node-Token": request.headers["X-Node-Token"],
                "Content-Type": "application/json",
            },
        )
        return httpx.Response(response.status_code, content=response.content)

    with httpx.Client(
        base_url=f"http://test/v1/compute/nodes/{registered['id']}/",
        headers={"X-Node-Token": registered["token"]},
        transport=httpx.MockTransport(forward),
    ) as worker:
        if os.getenv("TEST_DOCKER_COMPUTE") == "1":
            from unittest.mock import patch

            with patch.dict(os.environ, {"ANCAP_ISOLATED": "1"}):
                compute_agent.tick(worker)
            verified = client.get("/v1/compute/nodes").json()
            assert (
                next(n for n in verified if n["id"] == registered["id"])["latency_ms"]
                > 0
            )
        compute_agent.tick(worker)
    status = client.get("/v1/compute/jobs/" + job["id"]).json()
    assert status["status"] == "verified" and status["attempts"] == 1
    mine = client.get("/v1/compute/nodes").json()
    row = next(n for n in mine if n["id"] == registered["id"])
    assert (
        row["online"]
        and row["metrics"]["cpu_count"] > 0
        and row["estimated_acp"] == "0.95"
    )


def test_agent_reconnect(monkeypatch):
    import httpx

    from scripts import compute_agent

    sleeps = []
    events = iter([503, 503, 200, 503, 403])

    def probe(client):
        code = next(events)
        httpx.Response(
            code, request=httpx.Request("POST", "https://example.test/heartbeat")
        ).raise_for_status()

    monkeypatch.setattr(compute_agent, "tick", probe)
    monkeypatch.setattr(compute_agent.time, "sleep", sleeps.append)
    compute_agent.serve(None)
    assert sleeps == [2, 4, 20, 2]


def test_result_retry_keeps_lease(monkeypatch):
    from uuid import uuid4

    import httpx

    from scripts import compute_agent

    sends = []

    def handler(request):
        sends.append((request.url, request.content))
        if len(sends) == 1:
            raise httpx.ReadTimeout("Lost confirmation")
        return httpx.Response(503 if len(sends) == 2 else 200)

    monkeypatch.setattr(compute_agent.time, "sleep", lambda delay: None)
    with httpx.Client(
        base_url="https://example.test/", transport=httpx.MockTransport(handler)
    ) as client:
        compute_agent.submit_result(
            client,
            {"id": str(uuid4()), "lease_id": str(uuid4())},
            {"answer": "test", "device": "cpu"},
        )
    assert len(sends) == 3 and len(set(sends)) == 1
