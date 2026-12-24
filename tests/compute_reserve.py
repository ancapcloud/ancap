"""Fill the health reserve so later nodes can take optional jobs."""

from uuid import uuid4

from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent

RESERVE_METRICS = {
    "cpu_count": 4,
    "cpu_percent": 8,
    "ram_total_mb": 4096,
    "ram_used_mb": 512,
    "catalog_v2": True,
}


class ReserveFleet:
    def __init__(self):
        self.agents = []

    def beat(self, client):
        for path, headers in self.agents:
            response = client.post(
                path + "/heartbeat", headers=headers, json=RESERVE_METRICS
            )
            assert response.status_code == 204, response.text
        return self


def fill_health_reserve(client, count=5):
    created = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"reserve-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Reserve",
        },
    )
    assert created.status_code in (200, 201), created.text
    headers = {"Authorization": "Bearer " + created.json()["access_token"]}
    grant_node_consent(client, headers)
    fleet = ReserveFleet()
    for index in range(count):
        registered = client.post(
            "/v1/compute/nodes",
            headers=headers,
            json={"name": f"reserve-{index}"},
        )
        assert registered.status_code == 201, registered.text
        path = "/v1/compute/nodes/" + registered.json()["id"]
        agent = {
            "X-Node-Token": registered.json()["token"],
            "Authorization": "",
        }
        beat = client.post(path + "/heartbeat", headers=agent, json=RESERVE_METRICS)
        assert beat.status_code == 204, beat.text
        challenge = client.post(path + "/work", headers=agent)
        assert challenge.status_code == 200, challenge.text
        job = challenge.json()
        assert job and job["kind"] == "benchmark", job
        proved = client.post(
            path + "/work/" + job["id"],
            headers=agent,
            json={"lease_id": job["lease_id"], "counts": word_counts(job["text"])},
        )
        assert proved.status_code == 200, proved.text
        assert proved.json()["status"] == "verified"
        fleet.agents.append((path, agent))
    reserved = client.get("/v1/compute/health-reserve", headers=headers)
    assert reserved.status_code == 200, reserved.text
    return fleet
