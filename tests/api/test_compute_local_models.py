from uuid import uuid4

from app.config import get_settings
from app.services.compute_pilot import word_counts
from tests.compute_consent import grant_node_consent
from tests.compute_reserve import fill_health_reserve


def test_any_local_model_load_and_match(client, monkeypatch):
    base = "/v1/compute"

    def user():
        resp = client.post(
            "/v1/auth/users",
            headers={"Authorization": ""},
            json={
                "email": f"model-{uuid4().hex}@test.com",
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
    registered = client.post(
        base + "/nodes", headers=seller, json={"name": "Local"}
    ).json()
    path = base + "/nodes/" + registered["id"]
    node_headers = {"X-Node-Token": registered["token"], "Authorization": ""}
    metrics = {
        "catalog_v2": True,
        "cpu_percent": 5,
        "cpu_count": 4,
        "ram_total_mb": 8192,
        "ram_used_mb": 256,
        "models": [
            {
                "id": "llama3.2:latest",
                "source": "ollama",
                "name": "llama3.2:latest",
            }
        ],
    }
    assert client.post(path + "/heartbeat", headers=node_headers, json=metrics).status_code == 204
    listed = client.get(base + "/nodes", headers=seller).json()
    assert listed[0]["metrics"]["models"][0]["id"] == "llama3.2:latest"

    denied = client.post(
        path + "/models",
        headers=seller,
        json={"source": "huggingface", "model": "qwen2.5:3b"},
    )
    assert denied.status_code == 422
    queued = client.post(
        path + "/models",
        headers=seller,
        json={
            "source": "huggingface",
            "model": "org/custom-model",
            "license": "Apache-2.0",
        },
    )
    assert queued.status_code == 200, queued.text
    load = queued.json()
    assert load["status"] == "awaiting_consent"
    blocked = client.post(path + "/models/claim", headers=node_headers)
    assert blocked.json() is None
    accepted = client.post(
        path + "/model-class-consent",
        headers=seller,
        json={
            "source": "huggingface",
            "model": "org/custom-model",
            "accepted": True,
        },
    )
    assert accepted.status_code == 200, accepted.text
    # Approval of one model does not replace the download consent checkbox.
    assert client.post(path + "/models/claim", headers=node_headers).json() is None
    grant_node_consent(client, seller, model_download=True)
    claimed = client.post(path + "/models/claim", headers=node_headers)
    assert claimed.json()["id"] == load["id"]
    assert claimed.json()["model_download"] is True
    ready = client.post(
        path + "/models/" + load["id"],
        headers=node_headers,
        json={"status": "ready"},
    )
    assert ready.json()["status"] == "ready"

    metrics["models"].append(
        {
            "id": "hf.co/org/custom-model",
            "source": "huggingface",
            "name": "hf.co/org/custom-model",
        }
    )
    assert client.post(path + "/heartbeat", headers=node_headers, json=metrics).status_code == 204
    challenge = client.post(path + "/work", headers=node_headers).json()
    assert challenge["kind"] == "benchmark"
    proof = client.post(
        path + "/work/" + challenge["id"],
        headers=node_headers,
        json={"lease_id": challenge["lease_id"], "counts": word_counts(challenge["text"])},
    )
    assert proof.json()["status"] == "verified"
    loads = client.get(base + "/nodes", headers=seller).json()[0]["loads"]
    assert loads[0]["status"] == "ready"

    monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
    fleet.beat(client)
    offered = client.post(
        path + "/offer",
        headers=seller,
        json={
            "price_eur": "0.05",
            "operation": "local",
            "model": "hf.co/org/custom-model",
        },
    )
    assert offered.status_code == 204, offered.text
    fleet.beat(client)
    assert (
        client.get(
            base + "/match?max_eur=1&operation=local",
            headers=buyer,
        ).json()
        is None
    )
    fleet.beat(client)
    match = client.get(
        base
        + "/match?max_eur=1&operation=local&model=org/custom-model",
        headers=buyer,
    ).json()
    assert match["model"] == "hf.co/org/custom-model"
    fleet.beat(client)
    network = client.get(base + "/network", headers=buyer).json()
    assert network["offers"]["local:hf.co/org/custom-model"] >= 1
