import asyncio
import os
from uuid import uuid4

from app.services.compute_pilot import word_counts
from app.services.compute_trials import reference
from tests.compute_consent import grant_node_consent
from tests.compute_isolate import isolate_nodes
from tests.compute_reserve import fill_health_reserve


def test_two_shard_trial(client, monkeypatch):
    base = "/v1/compute"
    monkeypatch.setenv("ANCAP_AI_TRIAL", "1")

    def user():
        r = client.post(
            "/v1/auth/users",
            headers={"Authorization": ""},
            json={
                "email": f"trial-{uuid4().hex}@test.com",
                "password": "test-pass-12345",
                "display_name": "Tester",
            },
        )
        headers = {"Authorization": "Bearer " + r.json()["access_token"]}
        grant_node_consent(client, headers)
        return headers

    asyncio.run(isolate_nodes([]))
    fleet = fill_health_reserve(client)
    a, b = user(), user()

    physical = os.getenv("TEST_ANCAP_SERVER") == "1"
    if physical:
        from scripts.compute_agent import isolated_count, metrics

        monkeypatch.setenv("ANCAP_ISOLATED", "1")

    def worker(owner):
        resp = client.post(
            base + "/nodes", headers=owner, json={"name": "worker"}
        ).json()
        path = base + "/nodes/" + resp["id"]
        headers = {"X-Node-Token": resp["token"], "Authorization": ""}
        if physical:
            with monkeypatch.context() as ctx:
                ctx.setenv("ANCAP_SERVER_CPU", "1" if owner == b else "0")
                sample = metrics()
                print(
                    "server" if owner == b else "local",
                    sample["cpu_count"],
                    sample["ram_total_mb"],
                )
        ping = client.post(
            path + "/heartbeat",
            headers=headers,
            json=sample
            if physical
            else {
                "cpu_count": 4,
                "cpu_percent": 4,
                "ram_total_mb": 4096,
                "ram_used_mb": 256,
                "ai_trial": True,
                "catalog_v2": True,
            },
        )
        assert ping.status_code == 204

        def submit(job, value):
            return client.post(
                path + "/work/" + job["id"],
                headers=headers,
                json={"lease_id": job["lease_id"], "counts": value},
            )

        def claim():
            return client.post(path + "/work", headers=headers).json()

        challenge = claim()
        verified = submit(
            challenge,
            isolated_count(challenge["text"], "benchmark", server=owner == b)
            if physical
            else word_counts(challenge["text"]),
        )
        assert verified.json()["status"] == "verified"
        assert verified.status_code == 200
        return claim, submit, resp["id"]

    wa = worker(a)
    fleet.beat(client)
    denied = client.post(base + "/trials", headers=a)
    assert denied.status_code == 409
    wb = worker(b)
    asyncio.run(
        isolate_nodes(
            [wa[2], wb[2], *[item[0].rsplit("/", 1)[-1] for item in fleet.agents]]
        )
    )
    fleet.beat(client)
    trial = client.post(base + "/trials", headers=a)
    assert trial.status_code == 201, trial.text
    url = base + "/trials/" + trial.json()["id"]
    assert client.get(url, headers=b).status_code == 404
    jobs = [w[0]() for w in (wa, wb)]
    assert {j["kind"] for j in jobs} == {"relu_0", "relu_1"}
    assert wa[0]() is None

    def evaluate(job):
        part = int(job["kind"][-1])
        if physical:
            from scripts.compute_agent import isolated_count

            server = job is jobs[1]
            result = isolated_count(job["text"], job["kind"], server=server)
            print("server" if server else "local", job["kind"], result)
            return result
        if os.getenv("TEST_DOCKER_COMPUTE") == "1":
            from scripts.compute_agent import isolated_count

            return isolated_count(job["text"], job["kind"])
        return {"value": reference()[part]}

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(evaluate, jobs))
    for worker, job, value in zip((wa, wb), jobs, results, strict=True):
        for _ in range(2):
            resp = worker[1](job, value)
            assert resp.status_code == 200
    finished = client.get(url, headers=a).json()
    assert finished["result"] == 18 and finished["status"] == "verified"
    fleet.beat(client)
    invalid = client.post(base + "/trials", headers=b)
    assert invalid.status_code == 201
    bad = wa[1](wa[0](), {"value": 100})
    assert bad.json()["status"] == "failed"
    assert wb[0]() is None
    for owner in (a, b):
        assert (
            client.get(base + "/nodes", headers=owner).json()[0]["earned_acp"] == "0.00"
        )
