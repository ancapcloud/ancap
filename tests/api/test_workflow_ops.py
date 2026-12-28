from uuid import uuid4
from decimal import Decimal
from app.config import get_settings
from app.services.llm import LlmExecutionResult


def register(client):
    result = client.post("/v1/auth/users", json={"email": f"ops-{uuid4().hex}@test.com", "password": "test-pass-12345", "display_name": "Operations test"}, headers={"Authorization": ""})
    assert result.status_code == 201, result.text
    headers = {"Authorization": "Bearer "+result.json()["access_token"]}
    return client.get("/v1/users/me", headers=headers).json(), headers


def create(client, headers):
    project = client.post("/v1/workflow-ops/projects", json={"name": "Test team", "context": "Brand context"}, headers=headers)
    assert project.status_code == 201, project.text
    definition = {"name": "Listing report", "project_id": project.json()["id"], "steps": [{"slug": "token-listing-pack"}], "require_review": True, "test_cases": [{"name": "Brand", "required_text": ["context"]}]}
    result = client.post("/v1/workflow-ops/automations", json=definition, headers=headers)
    assert result.status_code == 201, result.text
    return project.json(), result.json(), definition


def publish(client, headers, automation, version=1):
    response = client.post(f"/v1/workflow-ops/automations/{automation['id']}/publish", json={"version": version}, headers=headers)
    assert response.status_code == 200, response.text


def test_paid_queue_review_receipt_and_idempotency(client, monkeypatch):
    from app.services import workflow_ops
    user, headers = register(client)
    deposit = client.post("/v1/ledger/deposit", json={"account_owner_type": "user", "account_owner_id": user["id"], "amount": {"amount": "100", "currency": "ACP"}, "reference": "workflow-ops-test"}, headers=headers)
    assert deposit.status_code == 201, deposit.text
    project, automation, definition = create(client, headers)
    publish(client, headers, automation)
    body = {"idempotency_key": "manual-test-one", "max_cost_acp": "100", "inputs": {"project_name": "Queue test"}}
    response = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json=body, headers=headers)
    assert response.status_code == 202, response.text
    op_id = response.json()["id"]
    again = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json=body, headers=headers)
    assert again.json()["id"] == op_id
    changed = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={**body, "inputs": {"changed": True}}, headers=headers)
    assert changed.status_code == 409
    async def execute(*args, **kwargs):
        assert kwargs["inputs"]["project_context"]["text"] == "Brand context"
        return LlmExecutionResult({"deliverable": {"summary": "Context report"}}, None, "test", "test-model", "succeeded", False)
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", user["id"])
    get_settings.cache_clear()
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    op = client.get(f"/v1/workflow-ops/runs/{op_id}", headers=headers).json()
    assert op["state"] == "awaiting_review", op
    assert Decimal(op["cost_acp"]) > 0
    assert op["progress"]["items"][0]["quality"]["passed"]
    base_id = op["progress"]["items"][0]["run_id"]
    receipt = client.get(f"/v1/workflow-store/runs/{base_id}", headers=headers)
    assert receipt.status_code == 200
    review = client.post(f"/v1/workflow-ops/runs/{op_id}/review", json={"decision": "approve", "edited_output": {"summary": "Human-reviewed"}}, headers=headers)
    assert review.status_code == 200, review.text
    assert review.json()["progress"]["reviewed_output_hash"]
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert client.get(f"/v1/workflow-ops/runs/{op_id}", headers=headers).json()["state"] == "completed"
    metrics = client.get("/v1/workflow-ops/admin/economics", headers=headers).json()
    assert metrics["cash_revenue_eur"] is None
    assert metrics["paid_operations"] >= 1
    mutation_response = client.delete(f"/v1/workflow-ops/projects/{project['id']}", headers=headers)
    assert mutation_response.status_code == 200
    assert client.get(f"/v1/workflow-ops/runs/{op_id}", headers=headers).json()["state"] == "expired"
    get_settings.cache_clear()


def test_owner_isolation_publish_rollback_limits_and_cancel(client):
    _, headers = register(client)
    _, other = register(client)
    project, automation, definition = create(client, headers)
    mutation_response = client.put(f"/v1/workflow-ops/projects/{project['id']}", json={"name": "Stolen"}, headers=other)
    assert mutation_response.status_code == 404
    mutation_response = client.post(f"/v1/workflow-ops/automations/{automation['id']}/publish", json={"version": 1}, headers=other)
    assert mutation_response.status_code == 404
    updated = client.post(f"/v1/workflow-ops/automations/{automation['id']}/versions", json={**definition, "name": "Version two"}, headers=headers)
    assert updated.status_code == 201
    publish(client, headers, automation, 2)
    publish(client, headers, automation, 1)
    mutation_response = client.put(f"/v1/workflow-ops/automations/{automation['id']}/schedule", json={"enabled": True, "interval_minutes": 1, "monthly_budget_acp": "100"}, headers=headers)
    assert mutation_response.status_code == 422
    insufficient = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "too-low-test", "max_cost_acp": "0.001"}, headers=headers)
    assert insufficient.status_code == 409
    run = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "cancel-test", "max_cost_acp": "100"}, headers=headers).json()
    assert client.get(f"/v1/workflow-ops/runs/{run['id']}", headers=other).status_code == 404
    assert client.post(f"/v1/workflow-ops/runs/{run['id']}/cancel", headers=headers).json()["state"] == "cancelled"
    invalid = client.post("/v1/workflow-ops/automations", json={**definition, "steps": [{"slug": "invented"}]}, headers=headers)
    assert invalid.status_code == 422


def test_version_export_is_explicit_owner_only_and_strips_bindings(client):
    _, owner = register(client)
    _, other = register(client)
    _, automation, definition = create(client, owner)
    root = f"/v1/workflow-ops/automations/{automation['id']}"
    second = {**definition, "name": "Second", "test_cases": [{"name": "Specific", "required_text": ["a, b"]}]}
    assert client.post(root + "/versions", json=second, headers=owner).status_code == 201
    publish(client, owner, automation, 1)
    # Old clients still export the latest draft. Asking for an older saved
    # version returns that exact definition, without moving the published one.
    assert client.get(root + "/export", headers=owner).json()["definition"]["name"] == "Second"
    for number, expected in ((1, definition), (2, second)):
        response = client.get(root + f"/export?version={number}", headers=owner)
        assert response.status_code == 200, response.text
        plan = response.json()
        assert plan["format"] == "ancap-workflow-plan/v1"
        exported = plan["definition"]
        assert exported["name"] == expected["name"]
        assert exported["test_cases"] == expected["test_cases"]
        assert exported["connection_ids"] == [] and exported["provider_connection_id"] is None
        assert all("model_offer_id" not in step for step in exported["steps"])
    assert client.get(root + "/export?version=3", headers=owner).status_code == 404
    assert client.get(root + "/export?version=0", headers=owner).status_code == 422
    assert client.get(root + "/export?version=1", headers=other).status_code == 404
    workspace = client.get("/v1/workflow-ops", headers=owner).json()
    stored = next(a for a in workspace["automations"] if a["id"] == automation["id"])
    assert stored["published_version"] == 1 and len(stored["versions"]) == 2


def test_enqueue_version_guard_preserves_exact_replay_after_publish(client):
    _, owner = register(client)
    _, automation, definition = create(client, owner)
    root = f"/v1/workflow-ops/automations/{automation['id']}"
    publish(client, owner, automation, 1)
    body = {"idempotency_key": "version-guard-first", "expected_version": 1, "max_cost_acp": "100"}
    first = client.post(root + "/runs", json=body, headers=owner)
    assert first.status_code == 202, first.text
    assert client.post(root + "/versions", json={**definition, "name": "Second"}, headers=owner).status_code == 201
    publish(client, owner, automation, 2)
    replay = client.post(root + "/runs", json=body, headers=owner)
    assert replay.status_code == 202 and replay.json()["id"] == first.json()["id"]
    stale = client.post(root + "/runs", json={**body, "idempotency_key": "version-guard-stale"}, headers=owner)
    assert stale.status_code == 409
    assert "version changed" in stale.json()["detail"]
    assert client.post(root + "/runs", json={**body, "expected_version": 2}, headers=owner).status_code == 409
    assert client.post(root + "/runs", json={**body, "expected_version": 0}, headers=owner).status_code == 422
    test = {"idempotency_key": "version-guard-test", "kind": "test", "max_cost_acp": "0", "expected_version": 1}
    assert client.post(root + "/runs", json=test, headers=owner).status_code == 409
    valid = client.post(root + "/runs", json={**test, "expected_version": 2}, headers=owner)
    assert valid.status_code == 202, valid.text
    legacy = client.post(root + "/runs", json={"idempotency_key": "version-guard-legacy", "max_cost_acp": "100"}, headers=owner)
    assert legacy.status_code == 202, legacy.text
    runs = client.get("/v1/workflow-ops", headers=owner).json()["runs"]
    assert len(runs) == 3 and all(Decimal(run["cost_acp"]) == 0 for run in runs)
    # The test database persists across tests and tick processes a global queue.
    # Cancel these exact runs without executing them, so later tests cannot
    # consume their queued work or record their provider calls.
    for run in runs:
        cancelled = client.post(f"/v1/workflow-ops/runs/{run['id']}/cancel", headers=owner)
        assert cancelled.status_code == 200 and cancelled.json()["state"] == "cancelled"


def test_connections_no_secret_echo_and_ssrf_denied(client):
    _, headers = register(client)
    _, other = register(client)
    response = client.post("/v1/workflow-ops/connections", json={"name": "Model key", "kind": "anthropic", "secret": "test-only-provider-credential", "config": {"model": "test-model"}}, headers=headers)
    assert response.status_code == 201, response.text
    assert "test-only-provider-credential" not in response.text
    assert "secret_box" not in response.text
    mutation_response = client.delete(f"/v1/workflow-ops/connections/{response.json()['id']}", headers=other)
    assert mutation_response.status_code == 404
    blocked = client.post("/v1/workflow-ops/connections", json={"name": "Unsafe", "kind": "webhook", "config": {"url": "http://127.0.0.1:5432/"}}, headers=headers)
    assert blocked.status_code == 422
    blocked_tls = client.post("/v1/workflow-ops/connections", json={"name": "Unsafe TLS", "kind": "webhook", "config": {"url": "https://127.0.0.1/"}}, headers=headers)
    assert blocked_tls.status_code == 422


def test_trial_once_nontransferable_and_degraded_visible(client, monkeypatch):
    from app.services import workflow_ops
    _, headers = register(client)
    calls = []
    async def execute(*args, **kwargs):
        calls.append(True)
        return LlmExecutionResult({"deliverable": {"summary": "Template only"}}, None, "disabled", "none", "degraded", True)
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    body = {"project_name": "Trial Project", "description": "This is our test project description"}
    first = client.post("/v1/workflow-ops/trial", json=body, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["state"] == "degraded"
    assert first.json()["progress"]["voucher"]["transferable"] is False
    assert Decimal(first.json()["cost_acp"]) == 0
    again = client.post("/v1/workflow-ops/trial", json=body, headers=headers)
    assert again.json()["id"] == first.json()["id"]
    assert len(calls) == 1


def test_unauthenticated_and_admin_gates(client):
    assert client.get("/v1/workflow-ops", headers={"Authorization": ""}).status_code == 401
    assert client.get("/v1/workflow-ops/admin/economics", headers={"Authorization": ""}).status_code == 401
    _, headers = register(client)
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code in (403, 503)


def funded_setup(client, monkeypatch, *, review=True):
    from app.services import workflow_ops
    user, headers = register(client)
    response = client.post("/v1/ledger/deposit", json={"account_owner_type": "user", "account_owner_id": user["id"], "amount": {"amount": "1000", "currency": "ACP"}, "reference": "operations-test-fixture"}, headers=headers)
    assert response.status_code == 201
    project, automation, definition = create(client, headers)
    calls = []
    async def execute(*args, **kwargs):
        calls.append(kwargs)
        return LlmExecutionResult({"deliverable": {"summary": "Context evidence"}}, None, "test", "model", "succeeded", False)
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", user["id"])
    get_settings.cache_clear()
    return user, headers, project, automation, definition, calls


def db_edit(model, row_id, update):
    import asyncio
    from app.db.session import SessionLocal
    async def task():
        async with SessionLocal() as session:
            row = await session.get(model, row_id)
            update(row)
            await session.commit()
    asyncio.run(task())


def test_members_view_edit_revoke_and_cannot_spend_owners_credits(client, monkeypatch):
    _, headers, project, automation, definition, _ = funded_setup(client, monkeypatch)
    member, member_headers = register(client)
    path = f"/v1/workflow-ops/projects/{project['id']}/members"
    mutation_response = client.post(path, json={"email": member["email"], "role": "viewer"}, headers=headers)
    assert mutation_response.status_code == 200
    visible = client.get("/v1/workflow-ops", headers=member_headers).json()
    assert any(p["id"] == project["id"] for p in visible["projects"])
    mutation_response = client.put(f"/v1/workflow-ops/projects/{project['id']}", json={"name": "No"}, headers=member_headers)
    assert mutation_response.status_code == 404
    mutation_response = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "member-cannot-spend", "max_cost_acp": "100"}, headers=member_headers)
    assert mutation_response.status_code == 404
    mutation_response = client.post(path, json={"email": member["email"], "role": "editor"}, headers=headers)
    assert mutation_response.status_code == 200
    mutation_response = client.put(f"/v1/workflow-ops/projects/{project['id']}", json={"name": "Shared", "context": "Shared context"}, headers=member_headers)
    assert mutation_response.status_code == 200
    mutation_response = client.delete(f"/v1/workflow-ops/projects/{project['id']}", headers=member_headers)
    assert mutation_response.status_code == 404
    mutation_response = client.post(path, json={"email": member["email"], "role": "remove"}, headers=headers)
    assert mutation_response.status_code == 200
    assert not any(p["id"] == project["id"] for p in client.get("/v1/workflow-ops", headers=member_headers).json()["projects"])


def test_batch_charges_per_finished_row_and_cancel_stops_remaining(client, monkeypatch):
    _, headers, _, automation, _, calls = funded_setup(client, monkeypatch)
    publish(client, headers, automation)
    queued = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "batch-cancel-test", "max_cost_acp": "100", "kind": "batch", "rows": [{"project_name": "One"}, {"project_name": "Two"}, {"project_name": "Three"}]}, headers=headers)
    assert queued.status_code == 202, queued.text
    op_id = queued.json()["id"]
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    partial = client.get(f"/v1/workflow-ops/runs/{op_id}", headers=headers).json()
    assert partial["state"] == "queued"
    assert len(partial["progress"]["items"]) == 2
    mutation_response = client.post(f"/v1/workflow-ops/runs/{op_id}/cancel", headers=headers)
    assert mutation_response.status_code == 200
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert len(calls) == 2
    assert client.get(f"/v1/workflow-ops/runs/{op_id}", headers=headers).json()["cost_acp"] == partial["cost_acp"]


def test_fallback_refunds_current_step_and_never_delivers(client, monkeypatch):
    from app.services import workflow_ops
    _, headers, _, automation, _, _ = funded_setup(client, monkeypatch)
    async def degraded(*args, **kwargs):
        return LlmExecutionResult({"deliverable": {"summary": "Template"}}, None, "disabled", "none", "failed", True)
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", degraded)
    publish(client, headers, automation)
    queued = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "fallback-refund-test", "max_cost_acp": "100"}, headers=headers).json()
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    result = client.get(f"/v1/workflow-ops/runs/{queued['id']}", headers=headers).json()
    assert result["state"] == "failed"
    assert Decimal(result["cost_acp"]) == 0
    assert not result["progress"]["deliveries"]
    base_id = result["progress"]["items"][0]["run_id"]
    trail = client.get(f"/v1/workflow-store/runs/{base_id}/evidence-export", headers=headers)
    assert trail.status_code == 200
    assert "refunded" in trail.text


def test_step_offer_scope_and_revocation(client, monkeypatch):
    from app.services import ai_providers, workflow_ops
    from app.services.llm import workflow_provider_credentials

    _, owner, _, automation, definition, _ = funded_setup(client, monkeypatch)
    _, buyer = register(client)
    _, other, draft = create(client, buyer)
    key = "test-only-step-credential"
    conn = client.post("/v1/workflow-ops/connections", headers=owner, json={
        "kind": "anthropic", "name": "Step", "secret": key, "config": {"model": "step-model"}
    }).json()
    offer = client.post("/v1/ai-providers", headers=owner, json={
        "connection_id": conn["id"], "price_eur": "0.12"
    }).json()
    url = "/v1/ai-providers/" + offer["id"]
    mine = "/v1/workflow-ops/automations/" + automation["id"]
    theirs = "/v1/workflow-ops/automations/" + other["id"]
    step = {"slug": "token-listing-pack", "model_offer_id": offer["id"]}
    definition["steps"] = [step, {"slug": "token-listing-pack"}]
    draft["steps"] = [step]
    assert client.post(mine + "/versions", headers=owner, json=definition).status_code == 409

    async def probe(*args):
        return True

    monkeypatch.setattr(ai_providers, "probe", probe)
    consent = {"confirm_provider_call": True}
    assert client.post(url + "/checks", headers=owner, json=consent).status_code == 200
    assert client.post(theirs + "/versions", headers=buyer, json=draft).status_code == 409
    assert client.post(mine + "/versions", headers=owner, json=definition).status_code == 201
    assert offer["id"] not in client.get(mine + "/export", headers=owner).text
    publish(client, owner, automation, 2)
    consent["publish_on_success"] = True
    assert client.post(url + "/checks", headers=owner, json=consent).status_code == 200
    assert client.post(theirs + "/versions", headers=buyer, json=draft).status_code == 201
    assert client.post(theirs + "/publish", headers=buyer, json={"version": 2}).status_code == 409
    job = {"idempotency_key": "step-offer-test-01", "max_cost_acp": "100"}
    assert client.post(theirs + "/runs", headers=buyer, json={**job, "kind": "test"}).status_code == 409
    observed = []

    async def execute(*args, **kwargs):
        observed.append(workflow_provider_credentials.get())
        return LlmExecutionResult({"deliverable": {"summary": "Context evidence"}}, None, "test", "model", "succeeded", False)

    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    result = client.post(mine + "/runs", headers=owner, json=job)
    assert result.status_code == 202, result.text
    for _ in range(2):
        assert client.post("/v1/workflow-ops/tick", headers=owner).status_code == 200
    assert observed == [{"provider": "teneta_claude", "api_key": key, "model": "step-model"}, None]
    job["idempotency_key"] = "step-offer-queued"
    queued = client.post(mine + "/runs", headers=owner, json=job)
    assert queued.status_code == 202, queued.text
    removed = client.delete(url, headers=owner)
    assert removed.status_code == 204
    assert client.post("/v1/workflow-ops/tick", headers=owner).status_code == 200
    failed = client.get("/v1/workflow-ops/runs/" + queued.json()["id"], headers=owner).json()
    assert failed["state"] == "failed"
    assert Decimal(failed["cost_acp"]) == 0
    assert len(observed) == 2
    job["idempotency_key"] = "step-offer-test-02"
    assert client.post(mine + "/runs", headers=owner, json=job).status_code == 409
    get_settings.cache_clear()


def test_byok_request_local_and_delivery_only_after_review(client, monkeypatch):
    from app.services import workflow_ops
    from app.services.llm import workflow_provider_credentials
    _, headers, _, automation, definition, _ = funded_setup(client, monkeypatch)
    key = "test-only-private-provider-token"
    byok = client.post("/v1/workflow-ops/connections", json={"name": "Own model", "kind": "anthropic", "secret": key, "config": {"model": "test-model"}}, headers=headers).json()
    telegram = client.post("/v1/workflow-ops/connections", json={"name": "Team channel", "kind": "telegram", "secret": "123456:test_only_not_a_real_bot_token", "config": {"chat_id": "12345"}, "allow_delivery": True}, headers=headers)
    assert telegram.status_code == 201, telegram.text
    revision = client.post(f"/v1/workflow-ops/automations/{automation['id']}/versions", json={**definition, "provider_connection_id": byok["id"], "connection_ids": [telegram.json()["id"]]}, headers=headers)
    assert revision.status_code == 201, revision.text
    publish(client, headers, automation, 2)
    observed = []
    async def execute(*args, **kwargs):
        observed.append(dict(workflow_provider_credentials.get()))
        return LlmExecutionResult({"deliverable": {"summary": "Context evidence"}}, None, "teneta_claude", "test-model", "succeeded", False)
    deliveries = []
    async def fake_deliver(connection, operation, output):
        assert operation.progress_json["deliveries"][0]["state"] == "attempting"
        deliveries.append(output)
        return {"connection_id": str(connection.id), "state": "delivered", "http_status": 200}
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    monkeypatch.setattr(workflow_ops, "deliver", fake_deliver)
    queued = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "byok-review-test", "max_cost_acp": "100"}, headers=headers).json()
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert observed[0]["api_key"] == key
    assert workflow_provider_credentials.get() is None
    assert not deliveries
    mutation_response = client.post(f"/v1/workflow-ops/runs/{queued['id']}/review", json={"decision": "approve"}, headers=headers)
    assert mutation_response.status_code == 200
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert len(deliveries) == 1
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert len(deliveries) == 1
    result = client.get(f"/v1/workflow-ops/runs/{queued['id']}", headers=headers)
    assert key not in result.text
    assert result.json()["progress"]["deliveries"][0]["state"] == "delivered"


def test_schedule_version_guard_publish_pause_and_atomic_pause(client):
    _, headers = register(client)
    _, other = register(client)
    _, automation, definition = create(client, headers)
    base = f"/v1/workflow-ops/automations/{automation['id']}"
    settings = {"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10"}
    assert client.put(base+"/schedule", json={**settings, "expected_version": 1}, headers=headers).status_code == 409
    publish(client, headers, automation)
    assert client.post(base+"/versions", json={**definition, "name": "Version two"}, headers=headers).status_code == 201
    assert client.put(base+"/schedule", json={**settings, "expected_version": 0}, headers=headers).status_code == 422
    enabled = client.put(base+"/schedule", json={**settings, "expected_version": 1}, headers=headers)
    assert enabled.status_code == 200 and enabled.json()["enabled"] and enabled.json()["next_run_at"]
    # Re-publishing the same version does not change the authorized schedule.
    same = client.post(base+"/publish", json={"version": 1}, headers=headers).json()
    assert same["enabled"] and same["next_run_at"] == enabled.json()["next_run_at"]
    changed = client.post(base+"/publish", json={"version": 2}, headers=headers).json()
    assert changed["published_version"] == 2 and not changed["enabled"] and changed["next_run_at"] is None
    assert Decimal(changed["monthly_budget_acp"]) == 10 and changed["interval_minutes"] == 60
    assert client.put(base+"/schedule", json={**settings, "expected_version": 1}, headers=headers).status_code == 409
    # Guarded re-enable; legacy caller still works after a later explicit pause.
    assert client.put(base+"/schedule", json={**settings, "expected_version": 2}, headers=headers).json()["enabled"]
    assert client.post(base+"/pause", headers=other).status_code == 404
    paused = client.post(base+"/pause", headers=headers).json()
    assert not paused["enabled"] and paused["next_run_at"] is None
    assert Decimal(paused["monthly_budget_acp"]) == 10 and paused["interval_minutes"] == 60
    assert client.post(base+"/pause", headers=headers).json()["next_run_at"] is None
    assert client.put(base+"/schedule", json=settings, headers=headers).json()["enabled"]
    rolled_back = client.post(base+"/publish", json={"version": 1}, headers=headers).json()
    assert not rolled_back["enabled"] and rolled_back["next_run_at"] is None
    assert Decimal(rolled_back["spent_acp"]) == 0
    workspace = client.get("/v1/workflow-ops", headers=headers).json()
    assert not [r for r in workspace["runs"] if r["automation_id"] == automation["id"]]


def test_schedule_due_idempotency_spending_cap_and_expired_content(client, monkeypatch):
    from datetime import timedelta
    from app.db.models import WorkflowAutomation, WorkflowOperationRun
    from app.services.workflow_ops_support import now
    _, headers, _, automation, _, calls = funded_setup(client, monkeypatch)
    publish(client, headers, automation)
    response = client.put(f"/v1/workflow-ops/automations/{automation['id']}/schedule", json={"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10"}, headers=headers)
    assert response.status_code == 200
    db_edit(WorkflowAutomation, automation["id"], lambda row: setattr(row, "next_run_at", now()-timedelta(seconds=1)))
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert len(calls) == 1
    after_first = client.get("/v1/workflow-ops", headers=headers).json()
    first_state = next(a for a in after_first["automations"] if a["id"] == automation["id"])
    if Decimal(first_state["spent_acp"]) == 10:
        assert not first_state["enabled"] and first_state["next_run_at"] is None
        # Even an explicit restart in the exhausted month must not queue work.
        assert client.put(f"/v1/workflow-ops/automations/{automation['id']}/schedule", json={"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10", "expected_version": 1}, headers=headers).status_code == 200
    db_edit(WorkflowAutomation, automation["id"], lambda row: setattr(row, "next_run_at", now()-timedelta(minutes=2)))
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    assert len(calls) == 1, "Budget must stop a second model call"
    workspace = client.get("/v1/workflow-ops", headers=headers).json()
    runs = [r for r in workspace["runs"] if r["automation_id"] == automation["id"]]
    assert len(runs) == 1, "Do not enqueue another unaffordable operation"
    first = runs[0]
    assert Decimal(first["cost_acp"]) > 0
    paused = next(a for a in workspace["automations"] if a["id"] == automation["id"])
    assert not paused["enabled"] and paused["next_run_at"] is None
    assert Decimal(paused["monthly_budget_acp"]) == 10
    assert Decimal(paused["spent_acp"]) == Decimal(first["cost_acp"])
    # Simulate the following month without changing wall-clock expiry.
    # An exhausted schedule must not automatically resume.
    def old_budget_month(row):
        row.budget_month = "2000-01"
    db_edit(WorkflowAutomation, automation["id"], old_budget_month)
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    assert len(calls) == 1
    # Owner explicitly re-enables; old monthly spend doesn't consume new cap.
    assert client.put(f"/v1/workflow-ops/automations/{automation['id']}/schedule", json={"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10", "expected_version": 1}, headers=headers).status_code == 200
    db_edit(WorkflowAutomation, automation["id"], lambda row: setattr(row, "next_run_at", now()-timedelta(minutes=10)))
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    assert len(calls) == 2
    new_workspace = client.get("/v1/workflow-ops", headers=headers).json()
    new_state = next(a for a in new_workspace["automations"] if a["id"] == automation["id"])
    assert new_state["budget_month"] == now().strftime("%Y-%m")
    assert Decimal(new_state["spent_acp"]) == Decimal(first["cost_acp"])
    assert client.post(f"/v1/workflow-ops/automations/{automation['id']}/pause", headers=headers).status_code == 200
    db_edit(WorkflowOperationRun, first["id"], lambda row: setattr(row, "expires_at", now()-timedelta(seconds=1)))
    mutation_response = client.post("/v1/workflow-ops/tick", headers=headers)
    assert mutation_response.status_code == 200
    expired = client.get(f"/v1/workflow-ops/runs/{first['id']}", headers=headers).json()
    assert expired["state"] == "expired"
    assert "items" not in expired["progress"]


def test_schedule_insufficient_remaining_quote_pauses_without_queue(client, monkeypatch):
    from datetime import timedelta
    from app.db.models import WorkflowAutomation
    from app.services.workflow_ops_support import now
    _, headers, _, automation, _, calls = funded_setup(client, monkeypatch)
    publish(client, headers, automation)
    root = f"/v1/workflow-ops/automations/{automation['id']}"
    assert client.put(root + "/schedule", json={"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10"}, headers=headers).status_code == 200

    def nearly_exhausted(row):
        row.spent_acp = Decimal("9.99")
        row.budget_month = now().strftime("%Y-%m")
        row.next_run_at = now()-timedelta(minutes=1)
    db_edit(WorkflowAutomation, automation["id"], nearly_exhausted)
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    assert calls == []
    workspace = client.get("/v1/workflow-ops", headers=headers).json()
    assert not [r for r in workspace["runs"] if r["automation_id"] == automation["id"]]
    paused = next(a for a in workspace["automations"] if a["id"] == automation["id"])
    assert not paused["enabled"] and paused["next_run_at"] is None
    assert Decimal(paused["monthly_budget_acp"]) == 10
    assert Decimal(paused["spent_acp"]) == Decimal("9.99")



def test_already_queued_scheduled_step_rechecks_monthly_budget(client, monkeypatch):
    from app.db.models import WorkflowAutomation, WorkflowOperationRun
    from app.services.workflow_ops_support import now
    _, headers, _, automation, _, calls = funded_setup(client, monkeypatch)
    publish(client, headers, automation)
    root = f"/v1/workflow-ops/automations/{automation['id']}"
    assert client.put(root + "/schedule", json={"enabled": True, "interval_minutes": 60, "monthly_budget_acp": "10"}, headers=headers).status_code == 200
    queued = client.post(root + "/runs", json={"idempotency_key": "queued-schedule-budget-test", "max_cost_acp": "10"}, headers=headers)
    assert queued.status_code == 202, queued.text
    # Simulate a previously accepted scheduled snapshot while another work
    # item has consumed its monthly allowance. No model calls to seed spend.
    def mark_scheduled(row):
        row.snapshot_json = {**row.snapshot_json, "scheduled": True}
    def exhaust(row):
        row.spent_acp = Decimal("10")
        row.budget_month = now().strftime("%Y-%m")
    db_edit(WorkflowOperationRun, queued.json()["id"], mark_scheduled)
    db_edit(WorkflowAutomation, automation["id"], exhaust)
    assert client.post("/v1/workflow-ops/tick", headers=headers).status_code == 200
    result = client.get(f"/v1/workflow-ops/runs/{queued.json()['id']}", headers=headers).json()
    assert result["state"] == "failed"
    assert result["progress"]["error"] == "Monthly schedule spending limit reached"
    assert Decimal(result["cost_acp"]) == 0 and not result["progress"]["items"]
    assert calls == []
    workspace = client.get("/v1/workflow-ops", headers=headers).json()
    paused = next(a for a in workspace["automations"] if a["id"] == automation["id"])
    assert not paused["enabled"] and paused["next_run_at"] is None
    assert Decimal(paused["monthly_budget_acp"]) == Decimal(paused["spent_acp"]) == 10

def test_first_step_quality_failure_requires_review_even_if_last_passes(client, monkeypatch):
    from app.services import workflow_ops
    _, headers, _, automation, definition, _ = funded_setup(client, monkeypatch)
    revision = {**definition, "require_review": False, "steps": [{"slug": "token-listing-pack"}] * 2}
    mutation_response = client.post(f"/v1/workflow-ops/automations/{automation['id']}/versions", json=revision, headers=headers)
    assert mutation_response.status_code == 201
    publish(client, headers, automation, 2)
    calls = []
    async def execute(*args, **kwargs):
        calls.append(True)
        summary = "Missing criterion" if len(calls) == 1 else "Context evidence"
        return LlmExecutionResult({"deliverable": {"summary": summary}}, None, "test", "model", "succeeded", False)
    monkeypatch.setattr(workflow_ops, "execute_paid_workflow_with_llm", execute)
    queued = client.post(f"/v1/workflow-ops/automations/{automation['id']}/runs", json={"idempotency_key": "chain-quality-test", "max_cost_acp": "100"}, headers=headers).json()
    client.post("/v1/workflow-ops/tick", headers=headers)
    result = client.get(f"/v1/workflow-ops/runs/{queued['id']}", headers=headers).json()
    assert len(calls) == 2
    assert result["state"] == "awaiting_review"
    assert not result["progress"]["items"][0]["quality"]["passed"]
    assert result["progress"]["items"][1]["quality"]["passed"]


def test_studio_submission_lookup_is_read_only_exact_owner_scoped(client):
    user, owner = register(client)
    _, other = register(client)
    _, automation, definition = create(client, owner)
    root = f"/v1/workflow-ops/automations/{automation['id']}"
    publish(client, owner, automation)
    key = str(uuid4())
    body = {"idempotency_key": key, "expected_version": 1, "kind": "batch",
            "rows": [{"project_name": "private first"}, {"project_name": "private second"}],
            "max_cost_acp": "100"}
    queued = client.post(root + "/runs", json=body, headers=owner)
    assert queued.status_code == 202, queued.text
    original = queued.json()
    assert original["request_id"] == key and original["version"] == 1 and original["rows"] == 2
    lookup = root + "/runs/by-request/" + key
    assert client.get(lookup, headers=other).status_code == 404
    assert client.get(root + "/runs/by-request/" + str(uuid4()), headers=owner).status_code == 404
    assert client.get(f"/v1/workflow-ops/automations/{uuid4()}/runs/by-request/{key}", headers=owner).status_code == 404
    assert client.post(root + "/versions", json={**definition, "name": "Second"}, headers=owner).status_code == 201
    publish(client, owner, automation, 2)
    result = client.get(lookup, headers=owner)
    assert result.status_code == 200 and result.headers["cache-control"] == "private, no-store"
    found = result.json()
    assert set(found) == {"id", "request_id", "owner_user_id", "automation_id", "kind", "state", "version", "rows", "max_cost_acp"}
    assert found["id"] == original["id"] and found["request_id"] == key
    assert found["automation_id"] == automation["id"] and found["owner_user_id"] == user["id"]
    assert found["kind"] == "batch" and found["version"] == 1 and found["rows"] == 2
    assert found["state"] == "queued" and Decimal(found["max_cost_acp"]) == 100
    assert "private first" not in result.text
    runs = client.get("/v1/workflow-ops", headers=owner).json()["runs"]
    assert len(runs) == 1 and Decimal(runs[0]["cost_acp"]) == 0
    assert "request_id" not in runs[0]
    assert client.post(f"/v1/workflow-ops/runs/{original['id']}/cancel", headers=owner).status_code == 200
    assert client.get(lookup, headers=owner).json()["state"] == "cancelled"
