"""Stage 8: governed learning and checked internet models."""

from uuid import uuid4

from tests.compute_consent import grant_node_consent


def _user(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"learn-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Owner",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers


def _node(client, headers, name="learn"):
    created = client.post("/v1/compute/nodes", json={"name": name}, headers=headers)
    assert created.status_code == 201, created.text
    node_id = created.json()["id"]
    token = created.json()["token"]
    return node_id, {"X-Node-Token": token, "Authorization": ""}


def test_failed_check_is_recorded_and_not_live(client):
    seller = _user(client)
    node_id, agent = _node(client, seller)
    path = "/v1/compute/nodes/" + node_id
    failed = client.post(
        path + "/models",
        headers=seller,
        json={"source": "huggingface", "model": "org/unknown-weights"},
    )
    assert failed.status_code == 200, failed.text
    body = failed.json()
    assert body["status"] == "failed"
    assert body["checks_passed"] is False
    intake = client.get(path + "/model-intake", headers=seller).json()
    assert intake["checks"][0]["passed"] is False
    assert intake["checks"][0]["license_ok"] is False
    assert client.post(path + "/models/claim", headers=agent).json() is None
    learning = client.get("/v1/compute/learning", headers=seller).json()
    assert learning["live_model"] != "org/unknown-weights"
    assert learning["silent_download"] is False
    assert learning["talks_only_to_ancap"] is True
    assert learning["reads_personal_files"] is False
    tick = client.post("/v1/system/jobs/tick")
    assert tick.status_code == 200, tick.text
    after = client.get("/v1/compute/learning", headers=seller).json()
    assert after["live_model"] != "org/unknown-weights"


def test_owner_must_opt_in_before_download_and_can_refuse(client):
    seller = _user(client)
    node_id, agent = _node(client, seller, "optin")
    path = "/v1/compute/nodes/" + node_id
    checked = client.post(
        path + "/models",
        headers=seller,
        json={"source": "ollama", "model": "qwen2.5:3b"},
    )
    assert checked.status_code == 200, checked.text
    assert checked.json()["status"] == "awaiting_consent"
    assert checked.json()["checks_passed"] is True
    assert client.post(path + "/models/claim", headers=agent).json() is None
    refused = client.post(
        path + "/model-class-consent",
        headers=seller,
        json={"source": "ollama", "model": "qwen2.5:3b", "accepted": False},
    )
    assert refused.status_code == 200, refused.text
    assert refused.json()["accepted"] is False
    loads = client.get("/v1/compute/nodes", headers=seller).json()[0]["loads"]
    assert loads[0]["status"] == "failed"
    assert client.post(path + "/models/claim", headers=agent).json() is None

    again = client.post(
        path + "/models",
        headers=seller,
        json={"source": "ollama", "model": "qwen2.5:1.5b"},
    )
    assert again.json()["status"] == "awaiting_consent"
    accepted = client.post(
        path + "/model-class-consent",
        headers=seller,
        json={"source": "ollama", "model": "qwen2.5:1.5b", "accepted": True},
    )
    assert accepted.status_code == 200, accepted.text
    assert client.post(path + "/models/claim", headers=agent).json() is None
    grant_node_consent(client, seller, model_download=True)
    claimed = client.post(path + "/models/claim", headers=agent)
    assert claimed.json()["model"] == "qwen2.5:1.5b"
    assert claimed.json()["owner_consented"] is True
    ready = client.post(
        path + "/models/" + claimed.json()["id"],
        headers=agent,
        json={"status": "ready"},
    )
    assert ready.json()["status"] == "ready"


def test_learning_tick_rolls_out_only_passed_candidate(client):
    seller = _user(client)
    node_id, _agent = _node(client, seller, "cycle")
    path = "/v1/compute/nodes/" + node_id
    checked = client.post(
        path + "/models",
        headers=seller,
        json={"source": "ollama", "model": "qwen2.5:3b"},
    )
    assert checked.json()["checks_passed"] is True
    queued = client.post(
        "/v1/compute/jobs",
        headers=seller,
        json={"request_id": str(uuid4())},
    )
    assert queued.status_code in (200, 201), queued.text
    tick = client.post("/v1/system/jobs/tick")
    assert tick.status_code == 200, tick.text
    learning = client.get("/v1/compute/learning", headers=seller).json()
    assert learning["coordinator_governed"] is True
    assert learning["rewrites_node_agent"] is False
    assert learning["self_propagating_install"] is False
    assert learning["scans_owner_files"] is False
    assert learning["live_model"] == "qwen2.5:3b"
    assert learning["quality"]["samples"] >= 0


def test_unsafe_flags_and_arbitrary_address_are_rejected(client):
    seller = _user(client)
    node_id, agent = _node(client, seller, "safe")
    path = "/v1/compute/nodes/" + node_id
    url = client.post(
        path + "/models",
        headers=seller,
        json={"source": "huggingface", "model": "https://example.com/model"},
    )
    assert url.status_code == 422
    unsafe = client.post(
        path + "/models",
        headers=seller,
        json={
            "source": "ollama",
            "model": "qwen2.5:3b",
            "reads_personal_files": True,
        },
    )
    assert unsafe.status_code == 200, unsafe.text
    assert unsafe.json()["status"] == "failed"
    assert client.post(path + "/models/claim", headers=agent).json() is None
