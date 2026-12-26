import json
from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.deps import require_platform_admin
from app.main import app
from app.services import splice_biology
from app.services.compute_splice import GRANT_ID
from tests.compute_consent import grant_node_consent

BASE = "/v1/compute/splice-task"
CORRECT = {
    "pre_mrna": "AUGGCUGUGAGUCCUUAGCAGUUAUGA",
    "intron": [7, 18],
    "mature_mrna": "AUGGCUCAGUUAUGA",
    "protein": "Met-Ala-Gln-Leu",
    "mutation_4_breaks_donor": False,
    "mutation_3_breaks_donor": True,
    "breaks_donor": 3,
}


def user(client, consent=True):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"splice-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Owner",
        },
    )
    assert response.status_code in (200, 201), response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    if consent:
        grant_node_consent(client, headers)
    return headers


def node(client, *, models=True, cpu=5):
    owner = user(client)
    registered = client.post(
        "/v1/compute/nodes", json={"name": "splice-pc"}, headers=owner
    )
    assert registered.status_code == 201, registered.text
    data = registered.json()
    result = {
        "id": data["id"],
        "owner": owner,
        "path": "/v1/compute/nodes/" + data["id"],
        "headers": {"X-Node-Token": data["token"], "Authorization": ""},
    }
    metrics = {
        "catalog_v2": True,
        "cpu_percent": cpu,
        "cpu_count": 4,
        "ram_total_mb": 16384,
        "ram_used_mb": 1024,
        "models": [
            {"id": "qwen2.5:3b", "source": "ollama", "name": "qwen2.5:3b"}
        ]
        if models
        else [],
    }
    beat = client.post(
        result["path"] + "/heartbeat", headers=result["headers"], json=metrics
    )
    assert beat.status_code == 204, beat.text
    return result


@pytest.fixture
def admin(client, db_cursor):
    headers = user(client)
    me = client.get("/v1/users/me", headers=headers).json()
    db_cursor.execute("UPDATE compute_nodes SET seen_at = NULL")
    db_cursor.execute(
        "UPDATE compute_splice_attempts SET status='cancelled' "
        "WHERE status IN ('queued','running')"
    )
    db_cursor.execute(
        "UPDATE compute_splice_runs SET status='no_answer' WHERE status='running'"
    )
    db_cursor.connection.commit()
    def reset_grant():
        db_cursor.execute(
            "DELETE FROM ledger_events WHERE metadata->>'grant_id'=%s "
            "OR metadata->>'test'='splice-funding'",
            (GRANT_ID,),
        )
        db_cursor.execute("UPDATE compute_splice_attempts SET paid_acp=0")
        db_cursor.execute("UPDATE compute_grants SET funded_acp=0, paid_acp=0")
        db_cursor.connection.commit()

    reset_grant()
    app.dependency_overrides[require_platform_admin] = lambda: me["id"]
    try:
        yield headers
    finally:
        reset_grant()
        app.dependency_overrides.pop(require_platform_admin, None)
        db_cursor.execute(
            "UPDATE compute_splice_attempts SET status='cancelled' "
            "WHERE status IN ('queued','running')"
        )
        db_cursor.execute(
            "UPDATE compute_splice_runs SET status='no_answer' WHERE status='running'"
        )
        db_cursor.execute("UPDATE compute_nodes SET seen_at = NULL")
        db_cursor.connection.commit()


def test_reference_biology():
    ref = splice_biology.reference()
    assert ref["pre_mrna"] == CORRECT["pre_mrna"]
    assert ref["intron"] == [7, 18]
    assert ref["intron_rna"] == "GUGAGUCCUUAG"
    assert ref["mature_mrna"] == "AUGGCUCAGUUAUGA"
    assert ref["protein"] == "Met-Ala-Gln-Leu"
    assert ref["mutations"]["4"]["breaks_donor"] is False
    assert ref["mutations"]["4"]["protein"] == "Met-Ala-Gln-Leu"
    assert ref["mutations"]["3"]["breaks_donor"] is True
    assert ref["mutations"]["3"]["if_intron_retained"]["protein"] == "Met-Ala-Met-Ser-Pro"
    assert [c["intron"] for c in ref["complete_candidates"]] == [[7, 18], [7, 21]]
    assert splice_biology.compare(json.dumps(CORRECT))["matches"]
    alternative = {
        **CORRECT,
        "intron": [7, 21],
        "mature_mrna": "AUGGCUUUAUGA",
        "protein": "MAL",
    }
    assert splice_biology.compare(json.dumps(alternative))["matches"]
    mixed = {**CORRECT, "intron": [7, 21]}
    assert not splice_biology.compare(json.dumps(mixed))["matches"]
    wrong = {**CORRECT, "mutation_4_breaks_donor": True, "breaks_donor": 4}
    assert not splice_biology.compare(json.dumps(wrong))["matches"]
    assert not splice_biology.compare("not json")["matches"]
    assert len(splice_biology.PROMPT) <= 2000


def test_splice_routes_require_admin(client):
    headers = user(client)
    assert client.get(BASE, headers={"Authorization": ""}).status_code in (401, 403)
    for suffix in ("/runs", "/fund", f"/attempts/{uuid4()}/settle"):
        response = client.post(
            BASE + suffix,
            headers=headers,
            json={"amount_acp": "1"} if suffix.endswith("settle") else None,
        )
        assert response.status_code in (403, 503), response.text


def test_grant_and_no_suitable_node_are_recorded(client, admin, db_cursor):
    node(client, models=False)
    node(client, cpu=95)
    offline = node(client)
    db_cursor.execute(
        "UPDATE compute_nodes SET seen_at = NOW() - INTERVAL '10 minutes' WHERE id=%s",
        (offline["id"],),
    )
    db_cursor.connection.commit()
    withdrawn = node(client)
    assert (
        client.post(
            "/v1/compute/node-consent/withdraw", headers=withdrawn["owner"]
        ).status_code
        == 200
    )
    db_cursor.execute("SELECT count(*) FROM ledger_events")
    before = db_cursor.fetchone()[0]

    response = client.post(BASE + "/runs", headers=admin)
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "no_suitable_node"
    assert run["attempts"] == []

    data = client.get(BASE, headers=admin).json()
    grant = data["grant"]
    assert grant["sponsor"] == "ANCAP"
    assert grant["task_id"] == splice_biology.TASK_ID
    assert Decimal(grant["budget_acp"]) == Decimal("100000")
    assert Decimal(grant["budget_eur"]) == Decimal("1000")
    assert Decimal(grant["paid_acp"]) == 0
    assert grant["public_chat_free"] is True
    assert any(r["id"] == run["id"] for r in data["runs"])
    db_cursor.execute("SELECT count(*) FROM compute_grants")
    assert db_cursor.fetchone()[0] == 1
    db_cursor.execute("SELECT count(*) FROM ledger_events")
    assert db_cursor.fetchone()[0] == before


def test_nodes_receive_questions_and_answers_are_compared(client, admin, db_cursor):
    first = node(client)
    second = node(client)
    response = client.post(BASE + "/runs", headers=admin)
    assert response.status_code == 201, response.text
    run = response.json()
    assert {a["node_id"] for a in run["attempts"]} == {first["id"], second["id"]}
    assert client.post(BASE + "/runs", headers=admin).status_code == 409

    works = []
    for current in (first, second):
        work = client.post(current["path"] + "/work", headers=current["headers"])
        assert work.status_code == 200, work.text
        body = work.json()
        assert body["kind"] == "local"
        assert body["model"] == "qwen2.5:3b"
        assert body["text"] == splice_biology.PROMPT
        assert "Met-Ala-Gln-Leu" not in body["text"]
        works.append(body)

    stolen = client.post(
        second["path"] + "/work/" + works[0]["id"],
        headers=second["headers"],
        json={
            "lease_id": works[0]["lease_id"],
            "answer": json.dumps(CORRECT),
            "device": works[0]["device"],
        },
    )
    assert stolen.status_code >= 400

    payload = {
        "lease_id": works[0]["lease_id"],
        "answer": json.dumps(CORRECT),
        "device": works[0]["device"],
    }
    good = client.post(
        first["path"] + "/work/" + works[0]["id"],
        headers=first["headers"],
        json=payload,
    )
    assert good.status_code == 200, good.text
    assert good.json()["status"] == "verified"
    repeat = client.post(
        first["path"] + "/work/" + works[0]["id"],
        headers=first["headers"],
        json=payload,
    )
    assert repeat.json()["status"] == "verified"

    wrong_answer = json.dumps({**CORRECT, "breaks_donor": 4})
    bad = client.post(
        second["path"] + "/work/" + works[1]["id"],
        headers=second["headers"],
        json={
            "lease_id": works[1]["lease_id"],
            "answer": wrong_answer,
            "device": works[1]["device"],
        },
    )
    assert bad.status_code == 200, bad.text
    assert bad.json()["status"] == "mismatch"

    data = client.get(BASE, headers=admin).json()
    saved = next(r for r in data["runs"] if r["id"] == run["id"])
    assert saved["status"] == "verified"
    attempts = {a["node_id"]: a for a in saved["attempts"]}
    assert attempts[second["id"]]["answer"] == wrong_answer
    assert attempts[second["id"]]["comparison"]["fields"]["breaks_donor"] is False
    assert Decimal(data["grant"]["paid_acp"]) == 0

    denied = client.post(
        BASE + f"/attempts/{works[1]['id']}/settle",
        headers=admin,
        json={"amount_acp": "10"},
    )
    assert denied.status_code == 409
    unfunded = client.post(
        BASE + f"/attempts/{works[0]['id']}/settle",
        headers=admin,
        json={"amount_acp": "10"},
    )
    assert unfunded.status_code == 402
    assert client.post(BASE + "/fund", headers=admin).status_code == 402


def test_expired_and_withdrawn_attempts_record_no_answer(client, admin, db_cursor):
    expired = node(client)
    withdrawn = node(client)
    run = client.post(BASE + "/runs", headers=admin).json()
    db_cursor.execute(
        "UPDATE compute_splice_attempts SET deadline=NOW() - INTERVAL '1 second' "
        "WHERE run_id=%s AND node_id=%s",
        (run["id"], expired["id"]),
    )
    db_cursor.connection.commit()

    work = client.post(withdrawn["path"] + "/work", headers=withdrawn["headers"]).json()
    assert work["kind"] == "local"
    client.post("/v1/compute/node-consent/withdraw", headers=withdrawn["owner"])
    submitted = client.post(
        withdrawn["path"] + "/work/" + work["id"],
        headers=withdrawn["headers"],
        json={
            "lease_id": work["lease_id"],
            "answer": json.dumps(CORRECT),
            "device": work["device"],
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "cancelled"

    data = client.get(BASE, headers=admin).json()
    saved = next(r for r in data["runs"] if r["id"] == run["id"])
    states = {a["node_id"]: a for a in saved["attempts"]}
    assert states[expired["id"]]["status"] == "expired"
    assert all(a["answer"] is None for a in saved["attempts"])
    assert saved["status"] == "no_answer"


def test_funded_grant_pays_only_verified_answer_once(client, admin, db_cursor):
    current = node(client)
    run = client.post(BASE + "/runs", headers=admin).json()
    work = client.post(current["path"] + "/work", headers=current["headers"]).json()
    response = client.post(
        current["path"] + "/work/" + work["id"],
        headers=current["headers"],
        json={
            "lease_id": work["lease_id"],
            "answer": json.dumps(CORRECT),
            "device": work["device"],
        },
    )
    assert response.json()["status"] == "verified"

    platform = "00000000-0000-0000-0000-000000000001"
    db_cursor.execute(
        "INSERT INTO accounts (id, owner_type, owner_id, account_kind, created_at) "
        "VALUES (%s, 'system', %s, 'fees', NOW()) "
        "ON CONFLICT (owner_type, owner_id) DO NOTHING",
        (str(uuid4()), platform),
    )
    db_cursor.execute(
        "SELECT id FROM accounts WHERE owner_type='system' AND owner_id=%s",
        (platform,),
    )
    account = db_cursor.fetchone()[0]
    # Test-only funds; the application itself never creates grant funds.
    db_cursor.execute(
        "INSERT INTO ledger_events (id, ts, type, amount_currency, amount_value, dst_account_id, metadata) "
        "VALUES (%s, NOW(), 'deposit', 'ACP', 100000, %s, '{\"test\":\"splice-funding\"}'::jsonb)",
        (str(uuid4()), account),
    )
    db_cursor.connection.commit()

    funded = client.post(BASE + "/fund", headers=admin)
    assert funded.status_code == 200, funded.text
    assert funded.json()["funding_status"] == "funded"
    again = client.post(BASE + "/fund", headers=admin)
    assert again.json()["funded_acp"] == "100000.00"

    path = BASE + f"/attempts/{work['id']}/settle"
    paid = client.post(path, headers=admin, json={"amount_acp": "10"})
    assert paid.status_code == 200, paid.text
    assert paid.json()["paid_acp"] == "10.00"
    assert client.post(path, headers=admin, json={"amount_acp": "10"}).status_code == 200
    assert client.post(path, headers=admin, json={"amount_acp": "11"}).status_code == 409
    grant = client.get(BASE, headers=admin).json()["grant"]
    assert grant["paid_acp"] == "10.00"
    db_cursor.execute(
        "SELECT count(*) FROM ledger_events WHERE metadata->>'attempt_id'=%s",
        (work["id"],),
    )
    assert db_cursor.fetchone()[0] == 2
    assert run["id"]
