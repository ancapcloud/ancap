import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.deps import require_platform_admin
from app.main import app
from app.services import pc_provider, splice_biology
from app.services.compute_splice import GRANT_ID
from tests.compute_consent import grant_node_consent

BASE = "/v1/compute/splice-task"
FIRST = {
    "intron": [7, 18],
    "mature_mrna": "AUGGCUCAGUUAUGA",
    "protein": "Met-Ala-Gln-Leu",
}
SECOND = {
    "intron": [7, 21],
    "mature_mrna": "AUGGCUUUAUGA",
    "protein": "MAL",
}
CORRECT = {
    "pre_mrna": "AUGGCUGUGAGUCCUUAGCAGUUAUGA",
    "splicing": [FIRST, SECOND],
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


def node(client, *, models=True, cpu=5, db_cursor=None):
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
    if db_cursor is not None:
        proof = {
            "cores": 4,
            "ram": 16384,
            "gpus": None,
            "latency_ms": 1,
            "until": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        }
        db_cursor.execute(
            "UPDATE compute_nodes SET benchmark=%s::jsonb WHERE id=%s "
            "RETURNING owner_id",
            (json.dumps(proof), result["id"]),
        )
        result["owner_id"] = str(db_cursor.fetchone()[0])
        db_cursor.connection.commit()
    return result


@pytest.fixture(autouse=True)
def provider_broker(monkeypatch):
    """In-memory provider reservations; backend CI does not run Redis."""

    class Broker:
        def __init__(self):
            self.values = {}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def set(self, key, value, ex=None):
            self.values[key] = value

        async def exists(self, *keys):
            return sum(key in self.values for key in keys)

    broker = Broker()
    monkeypatch.setattr(pc_provider, "broker", lambda: broker)
    return broker


@pytest.fixture
def fleet(client, admin, db_cursor):
    """Five reserved nodes and one spare node without a model for customer work."""
    reserved = [node(client, db_cursor=db_cursor) for _ in range(5)]
    spare = node(client, models=False, db_cursor=db_cursor)
    db_cursor.execute("UPDATE compute_nodes SET reserve_purpose=NULL")
    for reserved_node, purpose in zip(
        reserved, ("health", "queue", "fallback", "reroute", "burst")
    ):
        db_cursor.execute(
            "UPDATE compute_nodes SET reserve_purpose=%s WHERE id=%s",
            (purpose, reserved_node["id"]),
        )
    db_cursor.connection.commit()
    return {"reserved": reserved, "spare": spare}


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
    assert [
        (p["intron"], p["mature_mrna"], p["protein"])
        for p in ref["mutations"]["4"]["splicing"]
    ] == [
        ([7, 18], "AUGGCUCAGUUAUGA", "Met-Ala-Gln-Leu"),
        ([7, 21], "AUGGCUUUAUGA", "Met-Ala-Leu"),
    ]
    assert splice_biology.compare(
        json.dumps({**CORRECT, "splicing": [SECOND, FIRST]})
    )["matched_introns"] == [[7, 18], [7, 21]]
    wrong = {**CORRECT, "mutation_4_breaks_donor": True, "breaks_donor": 4}
    assert not splice_biology.compare(json.dumps(wrong))["matches"]
    assert not splice_biology.compare("not json")["matches"]
    assert len(splice_biology.PROMPT) <= 2000


@pytest.mark.parametrize(
    "answer",
    [
        {**CORRECT, "splicing": [FIRST]},
        {**CORRECT, "splicing": [SECOND]},
        {**CORRECT, "splicing": [FIRST, FIRST]},
        {
            **CORRECT,
            "splicing": [
                {**FIRST, "mature_mrna": SECOND["mature_mrna"]},
                {**SECOND, "mature_mrna": FIRST["mature_mrna"]},
            ],
        },
        {
            **CORRECT,
            "splicing": [{**FIRST, "protein": SECOND["protein"]}, SECOND],
        },
        {**CORRECT, "mature_mrna": SECOND["mature_mrna"]},
        {
            "pre_mrna": CORRECT["pre_mrna"],
            **FIRST,
            "mutation_4_breaks_donor": False,
            "mutation_3_breaks_donor": True,
            "breaks_donor": 3,
        },
    ],
)
def test_checker_rejects_incomplete_or_inconsistent_splicing(answer):
    result = splice_biology.compare(json.dumps(answer))
    assert result["matches"] is False
    assert result["errors"]


def test_checker_rejects_duplicate_json_keys():
    encoded = json.dumps(CORRECT)
    duplicate = encoded.replace(
        '"mature_mrna": "AUGGCUUUAUGA"',
        '"mature_mrna": "AUGGCUCAGUUAUGA", "mature_mrna": "AUGGCUUUAUGA"',
    )
    assert duplicate != encoded
    result = splice_biology.compare(duplicate)
    assert result["matches"] is False
    assert result["parsed"] is False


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


def test_grant_and_no_suitable_node_are_recorded(client, admin, db_cursor, fleet):
    node(client, models=False, db_cursor=db_cursor)
    node(client, cpu=95, db_cursor=db_cursor)
    offline = node(client, db_cursor=db_cursor)
    db_cursor.execute(
        "UPDATE compute_nodes SET seen_at = NOW() - INTERVAL '10 minutes' WHERE id=%s",
        (offline["id"],),
    )
    db_cursor.connection.commit()
    withdrawn = node(client, db_cursor=db_cursor)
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


def test_nodes_receive_questions_and_answers_are_compared(client, admin, db_cursor, fleet):
    first = node(client, db_cursor=db_cursor)
    second = node(client, db_cursor=db_cursor)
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


def test_expired_and_withdrawn_attempts_record_no_answer(client, admin, db_cursor, fleet):
    expired = node(client, db_cursor=db_cursor)
    withdrawn = node(client, db_cursor=db_cursor)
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


def test_funded_grant_pays_only_verified_answer_once(client, admin, db_cursor, fleet):
    current = node(client, db_cursor=db_cursor)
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


def test_run_preserves_health_reserve_and_customer_capacity(
    client, admin, db_cursor, fleet
):
    first = node(client, db_cursor=db_cursor)
    second = node(client, db_cursor=db_cursor)
    db_cursor.execute(
        "UPDATE compute_nodes SET seen_at=NULL WHERE id=%s",
        (fleet["spare"]["id"],),
    )
    db_cursor.connection.commit()

    run = client.post(BASE + "/runs", headers=admin).json()
    assigned = {a["node_id"] for a in run["attempts"]}
    assert len(assigned) == 1
    assert assigned < {first["id"], second["id"]}
    remaining = first if second["id"] in assigned else second
    assert remaining["id"] not in assigned

    reserve = client.get("/v1/compute/health-reserve", headers=admin)
    assert reserve.status_code == 200, reserve.text
    assert reserve.json()["status"] == "sufficient"
    assert reserve.json()["reserved"] == 5
    assert reserve.json()["remainder"] == 1

    worker = next(n for n in (first, second) if n["id"] in assigned)
    db_cursor.execute(
        "UPDATE compute_nodes SET seen_at=NULL WHERE id=%s",
        (fleet["reserved"][0]["id"],),
    )
    db_cursor.connection.commit()
    work = client.post(worker["path"] + "/work", headers=worker["headers"])
    assert work.status_code == 200, work.text
    assert not work.json() or work.json().get("text") != splice_biology.PROMPT
    saved = client.get(BASE, headers=admin).json()["runs"]
    saved_run = next(r for r in saved if r["id"] == run["id"])
    assert saved_run["attempts"][0]["status"] == "cancelled"


def test_thin_reserve_records_no_suitable_node(client, admin, db_cursor):
    node(client, db_cursor=db_cursor)
    node(client, db_cursor=db_cursor)
    run = client.post(BASE + "/runs", headers=admin).json()
    assert run["status"] == "no_suitable_node"
    assert run["attempts"] == []


@pytest.mark.parametrize("model", [pc_provider.MODEL, pc_provider.CPU_MODEL])
def test_provider_requests_exclude_busy_nodes(
    client, admin, db_cursor, fleet, model, provider_broker
):
    busy = node(client, db_cursor=db_cursor)
    later = node(client, db_cursor=db_cursor)
    broker = provider_broker

    def key(n):
        return pc_provider.Worker(n["id"], n["owner_id"], model).key

    broker.set(key(busy), str(uuid4()), ex=60)
    run = client.post(BASE + "/runs", headers=admin).json()
    assert [a["node_id"] for a in run["attempts"]] == [later["id"]]

    # A customer request can arrive after the grant task was queued.
    broker.set(key(later), str(uuid4()), ex=60)
    work = client.post(later["path"] + "/work", headers=later["headers"])
    assert work.status_code == 200, work.text
    assert not work.json() or work.json().get("text") != splice_biology.PROMPT
    saved = client.get(BASE, headers=admin).json()["runs"]
    saved_run = next(r for r in saved if r["id"] == run["id"])
    assert saved_run["attempts"][0]["status"] == "cancelled"
    assert saved_run["attempts"][0]["answer"] is None


def test_unavailable_provider_state_prevents_assignment(
    client, admin, db_cursor, fleet, monkeypatch
):
    node(client, db_cursor=db_cursor)

    def unavailable():
        raise ValueError("Redis is not configured")

    monkeypatch.setattr(pc_provider, "broker", unavailable)
    response = client.post(BASE + "/runs", headers=admin)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "no_suitable_node"
    assert response.json()["attempts"] == []
