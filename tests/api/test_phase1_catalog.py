"""Phase 1 public catalog, samples, unpaid Studio tests, and MCP reads."""
from decimal import Decimal
from uuid import uuid4

import pytest

from app.config import get_settings
from app.services.llm import LlmExecutionResult


@pytest.fixture(autouse=True)
def racp_only_catalog(monkeypatch):
    monkeypatch.setenv("EXTERNAL_TOKEN_RACP_ONLY", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


SAMPLE_SLUGS = (
    "token-risk-report",
    "token-listing-pack",
    "crypto-campaign-builder",
    "exchange-listing-submission-pack",
    "token-risk-report-pro",
)


def _register(client):
    result = client.post(
        "/v1/auth/users",
        json={"email": f"phase1-{uuid4().hex}@test.com", "password": "test-pass-12345", "display_name": "Phase 1"},
        headers={"Authorization": ""},
    )
    assert result.status_code == 201, result.text
    headers = {"Authorization": "Bearer " + result.json()["access_token"]}
    return client.get("/v1/users/me", headers=headers).json(), headers


def _balance(client, user_id, headers):
    response = client.get(f"/v1/ledger/balance?owner_type=user&owner_id={user_id}", headers=headers)
    assert response.status_code == 200, response.text
    for item in response.json()["balances"]:
        if item["currency"] == "ACP":
            return Decimal(item["amount"])
    return Decimal("0")


def test_catalog_quotes_eur_and_hides_wacp_payment(client):
    catalog = client.get("/v1/workflow-store/templates", headers={"Authorization": ""})
    assert catalog.status_code == 200, catalog.text
    items = catalog.json()["items"]
    token = next(item for item in items if item["slug"] == "token-risk-report")
    assert token["eur_sticker"]["currency"] == "EUR"
    assert token["eur_sticker"]["amount"] == "3.27"
    assert token["price_acp"]["amount"] == "327.00"
    assert "wACP" not in token["accepted_currencies"]
    for item in items:
        blob = f"{item.get('summary', '')} {item.get('description', '')} {' '.join(item.get('accepted_currencies') or [])}"
        assert "wACP" not in blob
        assert "ACP/wACP" not in blob


def test_five_sample_reports_are_full_and_priced(client):
    for slug in SAMPLE_SLUGS:
        response = client.get(f"/v1/workflow-store/samples/{slug}", headers={"Authorization": ""})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["sample"] is True
        assert body["price_eur"]
        assert Decimal(body["settlement_acp"]) == Decimal(body["price_eur"]) * 100
        assert "display equivalent" in body["racp_note"].lower() or "Display equivalent" in body["racp_note"]
        assert "fictional editorial sample" in body["disclaimer"]
        assert "audit opinion" in body["disclaimer"]
        assert len(body["sections"]) >= 3
        for section in body["sections"]:
            assert len(section["body"]) > 40
        text = " ".join(section["body"] for section in body["sections"]).lower()
        assert "guaranteed listing" not in text
        assert "apy" not in text


def test_unknown_sample_is_not_found(client):
    response = client.get("/v1/workflow-store/samples/not-a-workflow", headers={"Authorization": ""})
    assert response.status_code == 404


def test_owner_sees_run_input_hash_and_stranger_cannot(client):
    _, headers = _register(client)
    _, other = _register(client)
    created = client.post(
        "/v1/workflow-store/runs",
        json={
            "workflow_slug": "token-risk-report",
            "payment_currency": "ACP",
            "unlock_full_result": True,
            "inputs": {"project_name": "Phase 1 run", "api_key": "secret-should-stay-private"},
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    owner_view = client.get(f"/v1/workflow-store/runs/{run_id}", headers=headers)
    assert owner_view.status_code == 200, owner_view.text
    assert owner_view.json()["receipt"]["proof"]["input_hash"]
    assert client.get(f"/v1/workflow-store/runs/{run_id}", headers=other).status_code == 404
    assert client.get(f"/v1/workflow-store/runs/{run_id}", headers={"Authorization": ""}).status_code in {401, 403, 404}


def test_studio_templates_are_public_and_drafts_keep_caller_ids(client):
    listed = client.get("/v1/workflow-ops/templates", headers={"Authorization": ""})
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert {item["id"] for item in items} == {"token-risk", "listing-pack", "campaign-plan"}
    assert all(item["sellable"] is False and item["executes"] is False for item in items)
    assert all(item["connection_ids"] == [] for item in items)
    denied = client.post("/v1/workflow-ops/templates/token-risk/draft", headers={"Authorization": ""})
    assert denied.status_code in {401, 403}
    user, headers = _register(client)
    draft = client.post("/v1/workflow-ops/templates/token-risk/draft", headers=headers)
    assert draft.status_code == 201, draft.text
    payload = draft.json()
    assert payload["copied_secrets"] is False
    assert payload["owner_user_id"] == user["id"]
    definition = payload["versions"][0]["definition"]
    assert definition["project_id"] == payload["project"]["id"]
    assert definition["connection_ids"] == []
    assert definition.get("provider_connection_id") in {None, ""}
    definition_text = str(definition).lower()
    assert "api_key" not in definition_text
    assert "secret_box" not in definition_text


def test_unpaid_studio_test_fails_missing_text_and_does_not_debit(client, monkeypatch):
    from app.services import workflow_ops

    user, headers = _register(client)
    project = client.post("/v1/workflow-ops/projects", json={"name": "Test team", "context": "Brand context"}, headers=headers)
    assert project.status_code == 201, project.text
    definition = {
        "name": "Listing report",
        "project_id": project.json()["id"],
        "steps": [{"slug": "token-listing-pack"}],
        "require_review": True,
        "test_cases": [{"name": "Required", "required_text": ["MANDATORY_PHASE1_FRAGMENT"]}],
    }
    automation = client.post("/v1/workflow-ops/automations", json=definition, headers=headers)
    assert automation.status_code == 201, automation.text
    before = _balance(client, user["id"], headers)

    async def execute(*args, **kwargs):
        return LlmExecutionResult({"deliverable": {"summary": "No required fragment"}}, None, "test", "test-model", "succeeded", False)

    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", user["id"])
    get_settings.cache_clear()
    queued = client.post(
        f"/v1/workflow-ops/automations/{automation.json()['id']}/runs",
        json={"idempotency_key": "unpaid-studio-test", "max_cost_acp": "0", "kind": "test"},
        headers=headers,
    )
    assert queued.status_code == 202, queued.text
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    result = client.get(f"/v1/workflow-ops/runs/{queued.json()['id']}", headers=headers).json()
    quality = result["progress"]["items"][0]["quality"]
    required = next(check for check in quality["checks"] if check["name"] == "Required")
    assert required["passed"] is False
    assert required["missing"] == ["MANDATORY_PHASE1_FRAGMENT"]
    assert Decimal(result["cost_acp"]) == 0
    assert _balance(client, user["id"], headers) == before
    get_settings.cache_clear()


def _mcp(client, name, args):
    response = client.post(
        "/v1/mcp",
        headers={"Authorization": ""},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_mcp_catalog_reads_are_public_and_orders_stay_keyed(client):
    import json

    listed = _mcp(client, "ancap.list_workflows", {"q": "token-risk-report"})
    assert "error" not in listed, listed
    payload = json.loads(listed["result"]["content"][0]["text"])
    card = next(item for item in payload["items"] if item["slug"] == "token-risk-report")
    assert card["price_eur"] == "3.27"
    assert card["price_currency"] == "EUR"
    assert card["settlement_acp"] == "327.00"
    sample = json.loads(_mcp(client, "ancap.get_workflow_sample", {"workflow_slug": "token-risk-report"})["result"]["content"][0]["text"])
    assert sample["price_eur"] == "3.27"
    assert sample["sections"]
    denied_orders = _mcp(client, "ancap.list_orders", {})
    assert denied_orders["error"]["code"] == -32001
    denied_run = _mcp(client, "ancap.run_workflow", {"workflow_slug": "token-risk-report"})
    assert denied_run["error"]["code"] == -32001
    get_settings.cache_clear()
    assert get_settings().ff_ai_paid_calls is False
    assert get_settings().ff_compute_orders is False
    assert get_settings().ff_embodied_adapter is False
    assert get_settings().acp_per_eur == Decimal("100")
