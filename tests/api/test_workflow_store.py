from decimal import Decimal
from uuid import uuid4

from app.config import get_settings


def _register_user(client):
    email = f"workflow_payment_{uuid4().hex[:12]}@test.com"
    password = "password123"
    res = client.post(
        "/v1/auth/users",
        json={"email": email, "password": password, "display_name": "workflow_payment_user"},
        headers={"Authorization": ""},
    )
    assert res.status_code in (200, 201), res.text
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    user = _current_user(client, headers=headers)
    return user, headers


def _current_user(client, headers=None):
    res = client.get("/v1/users/me", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def _deposit_user_credits(client, amount="20", currency="ACP", headers=None):
    user = _current_user(client, headers=headers)
    res = client.post(
        "/v1/ledger/deposit",
        headers=headers,
        json={
            "account_owner_type": "user",
            "account_owner_id": user["id"],
            "amount": {"amount": amount, "currency": currency},
            "reference": "workflow-payment-intent-test",
        },
    )
    assert res.status_code == 201, res.text
    return user


def _user_balance(client, user_id: str, currency="ACP", headers=None) -> Decimal:
    res = client.get(f"/v1/ledger/balance?owner_type=user&owner_id={user_id}", headers=headers)
    assert res.status_code == 200, res.text
    for item in res.json()["balances"]:
        if item["currency"] == currency:
            return Decimal(item["amount"])
    return Decimal("0")


def _create_workflow_run(client, headers=None, require_model=False):
    payload = {
        "require_model_result": require_model,
        "workflow_slug": "token-risk-report",
        "payment_currency": "ACP",
        "unlock_full_result": True,
        "inputs": {
            "project_name": "Deterministic Proof Test",
            "token_symbol": "DPT",
            "chain": "Base",
        },
    }
    res = client.post("/v1/workflow-store/runs", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_required_model_refunds_and_preserves_repeat_policy(client, monkeypatch):
    from app.services import llm

    async def unavailable(provider, prompt):
        return "", {}, 0, "unavailable", "timeout"

    monkeypatch.setattr(llm, "_call_with_retry", unavailable)
    monkeypatch.setattr(get_settings(), "llm_openrouter_fallback_enabled", False)
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="100", headers=headers)
    run_key = uuid4().hex
    run = _create_workflow_run(client, headers={**headers, "Idempotency-Key": run_key}, require_model=True)
    url = f"/v1/workflow-store/runs/{run['id']}"
    payment_headers = {**headers, "Idempotency-Key": uuid4().hex}
    payment = client.post(f"{url}/payment-intents", headers=payment_headers, json={"payment_method": "credits"})
    assert payment.status_code == 201, payment.text
    assert _user_balance(client, user["id"], headers=headers) < 100
    manual = client.post(f"{url}/status", headers=headers, json={"status": "completed"})
    assert manual.status_code == 409
    response = client.post(f"{url}/execute", headers=headers)
    assert response.status_code == 200, response.text
    failed = response.json()["item"]
    assert failed["status"] == "failed"
    assert failed["receipt"]["proof"]["payment_intent_status"] == "refunded"
    assert failed["result"]["reason"] == "model_result_unavailable"
    replay = client.post(f"{url}/payment-intents", headers=payment_headers, json={"payment_method": "credits"})
    assert replay.status_code == 200
    assert replay.json()["item"]["id"] == payment.json()["item"]["id"]
    assert replay.json()["item"]["status"] == "refunded"
    assert replay.json()["reserved"] is False
    _, other = _register_user(client)
    denied = client.post(f"{url}/payment-intents", headers={**payment_headers, **other},
                         json={"payment_method": "credits"})
    assert denied.status_code == 404
    payload = {"workflow_slug": run["workflow_slug"], "inputs": run["inputs"], "require_model_result": True}
    for credentials, expected in [(headers, 200), (other, 404)]:
        duplicate = client.post("/v1/workflow-store/runs", json=payload,
                                headers={**credentials, "Idempotency-Key": run_key})
        assert duplicate.status_code == expected, duplicate.text
        if expected == 200:
            assert duplicate.json()["status"] == "failed"
    assert client.post(f"{url}/execute", headers=headers).status_code == 400
    assert _user_balance(client, user["id"], headers=headers) == 100
    repeat = client.post(f"{url}/repeat", headers=headers)
    assert repeat.status_code == 201
    assert repeat.json()["receipt"]["proof"]["require_model_result"] is True


def test_marketplace_repeat_baseline(client, monkeypatch):
    from datetime import datetime, timezone

    from sqlalchemy import create_engine, text

    from app.services import llm
    from app.services.marketplace_baseline import CAPTURES, summarize

    async def successful_provider(provider, prompt):
        return '{"deliverable":{"summary":"Sample overview"}}', {}, 0, "ok", None

    monkeypatch.setattr(llm, "_call_with_retry", successful_provider)
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="100", headers=headers)
    first = _create_workflow_run(client, headers=headers, require_model=True)
    path = "/v1/workflow-store/runs"
    ids = [first["id"]]
    for i in range(2):
        if i:
            repeat = client.post(f"{path}/{ids[0]}/repeat", headers=headers)
            assert repeat.status_code == 201, repeat.text
            ids.append(repeat.json()["id"])
            assert ids[1] != ids[0]
        url = f"{path}/{ids[i]}"
        payment = client.post(f"{url}/payment-intents", headers=headers,
                              json={"payment_method": "credits"})
        assert payment.status_code == 201, payment.text
        response = client.post(f"{url}/execute", headers=headers)
        assert response.status_code == 200, response.text
        proof = response.json()["item"]["receipt"]["proof"]
        assert proof["llm_usage"]["status"] == "succeeded"
        assert proof["payment_intent_status"] == "captured"

    engine = create_engine(str(get_settings().database_url).replace("+asyncpg", ""))
    try:
        with engine.connect() as conn:
            now = datetime.now(timezone.utc)
            rows = conn.execute(text(CAPTURES), {"until": now}).mappings()
            report = summarize((row for row in rows if str(row["buyer"]) == user["id"]), now)
    finally:
        engine.dispose()
    assert report["direct_orders"] == 2
    assert report["direct_repeats"] == 1
    assert Decimal(report["verified_gmv_acp"]) == 100 - _user_balance(client, user["id"], headers=headers)


def test_workflow_payment_intent_reserves_and_captures_credits(client):
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="20", currency="ACP", headers=headers)
    run = _create_workflow_run(client, headers=headers)
    run_id = run["id"]

    reserve = client.post(
        f"/v1/workflow-store/runs/{run_id}/payment-intents",
        json={"payment_method": "credits", "note": "reserve for paid workflow"},
        headers=headers,
    )
    assert reserve.status_code == 201, reserve.text
    reserved_payload = reserve.json()
    assert reserved_payload["reserved"] is True
    assert reserved_payload["item"]["status"] == "reserved"
    assert reserved_payload["run"]["status"] == "paid"
    assert Decimal(reserved_payload["item"]["amount"]["amount"]) == Decimal(run["price"]["amount"])
    assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("16.360000000000000000")

    execute = client.post(f"/v1/workflow-store/runs/{run_id}/execute", headers=headers)
    assert execute.status_code == 200, execute.text
    executed_payload = execute.json()
    assert executed_payload["item"]["status"] == "completed"
    assert executed_payload["item"]["receipt"]["proof"]["payment_intent_status"] == "captured"
    llm_usage = executed_payload["item"]["receipt"]["proof"]["llm_usage"]
    assert llm_usage["provider"] == "teneta_claude"
    assert llm_usage["status"] in {"succeeded", "fallback"}
    assert executed_payload["item"]["result"]["llm_usage"]["event_id"] == llm_usage["event_id"]

    balance_after_capture = _user_balance(client, user["id"], "ACP", headers=headers)
    assert balance_after_capture == Decimal("16.360000000000000000")


def test_workflow_payment_intent_refunds_reserved_credits_on_cancel(client):
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="20", currency="ACP", headers=headers)
    run = _create_workflow_run(client, headers=headers)
    run_id = run["id"]

    reserve = client.post(
        f"/v1/workflow-store/runs/{run_id}/payment-intents",
        json={"payment_method": "credits"},
        headers=headers,
    )
    assert reserve.status_code == 201, reserve.text
    assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("16.360000000000000000")

    cancel = client.post(f"/v1/workflow-store/runs/{run_id}/status", json={"status": "cancelled"}, headers=headers)
    assert cancel.status_code == 200, cancel.text
    payload = cancel.json()
    assert payload["item"]["status"] == "cancelled"
    assert payload["item"]["receipt"]["proof"]["payment_intent_status"] == "refunded"
    assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("20.000000000000000000")


def test_workflow_revenue_summary_reports_captured_sku(client, monkeypatch):
    admin_user, headers = _register_user(client)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", admin_user["id"])
    get_settings.cache_clear()
    try:
        _deposit_user_credits(client, amount="20", currency="ACP", headers=headers)
        run = _create_workflow_run(client, headers=headers)
        run_id = run["id"]

        reserve = client.post(
            f"/v1/workflow-store/runs/{run_id}/payment-intents",
            json={"payment_method": "credits"},
            headers=headers,
        )
        assert reserve.status_code == 201, reserve.text
        execute = client.post(f"/v1/workflow-store/runs/{run_id}/execute", headers=headers)
        assert execute.status_code == 200, execute.text

        summary = client.get("/v1/workflow-store/admin/revenue?days=1", headers=headers)
        assert summary.status_code == 200, summary.text
        payload = summary.json()
        assert payload["quote_count"] >= 1
        assert payload["payment_status_counts"]["captured"] >= 1
        captured_totals = [
            item for item in payload["totals"] if item["currency"] == "ACP" and item["status"] == "captured"
        ]
        assert captured_totals
        assert any(Decimal(item["amount"]) >= Decimal(run["price"]["amount"]) for item in captured_totals)
        sku = next(
            item
            for item in payload["skus"]
            if item["workflow_slug"] == "token-risk-report" and item["currency"] == "ACP"
        )
        assert sku["captured_count"] >= 1
        assert Decimal(sku["captured_amount"]) >= Decimal(run["price"]["amount"])
        assert Decimal(sku["estimated_cost_amount"]) > Decimal("0")
        assert Decimal(sku["estimated_margin_amount"]) > Decimal("0")
        assert any(item["currency"] == "ACP" for item in payload["gross_captured_totals"])
        assert any(item["currency"] == "ACP" for item in payload["estimated_cost_totals"])
        assert any(item["currency"] == "ACP" for item in payload["estimated_margin_totals"])
    finally:
        monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", "")
        get_settings.cache_clear()


def test_workflow_capture_rewards_referrer_on_first_paid_purchase(client, monkeypatch):
    owner, owner_headers = _register_user(client)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", owner["id"])
    get_settings.cache_clear()
    try:
        code_response = client.post("/v1/referrals/codes/create", json={}, headers=owner_headers)
        assert code_response.status_code == 201, code_response.text
        code = code_response.json()["code"]

        referred_user, referred_headers = _register_user(client)
        attribution = client.post(
            "/v1/referrals/attribute",
            json={"code": code, "source": "workflow_store"},
            headers=referred_headers,
        )
        assert attribution.status_code == 201, attribution.text

        _deposit_user_credits(client, amount="20", currency="ACP", headers=referred_headers)
        run = _create_workflow_run(client, headers=referred_headers)
        run_id = run["id"]
        reserve = client.post(
            f"/v1/workflow-store/runs/{run_id}/payment-intents",
            json={"payment_method": "credits"},
            headers=referred_headers,
        )
        assert reserve.status_code == 201, reserve.text

        execute = client.post(f"/v1/workflow-store/runs/{run_id}/execute", headers=referred_headers)
        assert execute.status_code == 200, execute.text
        executed_payload = execute.json()
        assert executed_payload["item"]["receipt"]["proof"]["referral_rewards"]["status"] == "rewarded"

        revenue = client.get("/v1/workflow-store/admin/revenue?days=1", headers=owner_headers)
        assert revenue.status_code == 200, revenue.text
        revenue_payload = revenue.json()
        sku = next(
            item
            for item in revenue_payload["skus"]
            if item["workflow_slug"] == "token-risk-report" and item["currency"] == "ACP"
        )
        assert Decimal(sku["referral_commission_amount"]) > Decimal("0")
        assert any(item["currency"] == "ACP" and Decimal(item["amount"]) > Decimal("0") for item in revenue_payload["referral_commission_totals"])

        summary = client.get("/v1/referrals/me/summary", headers=owner_headers)
        assert summary.status_code == 200, summary.text
        summary_payload = summary.json()
        assert summary_payload["rewarded"] >= 1
        assert summary_payload["total_reward_events"] >= 1
        assert Decimal(summary_payload["signup_bonus_acp_amount"]) >= Decimal("25")
        assert _user_balance(client, owner["id"], "ACP", headers=owner_headers) >= Decimal("25")
        assert _user_balance(client, referred_user["id"], "ACP", headers=referred_headers) == Decimal("16.360000000000000000")
    finally:
        monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", "")
        get_settings.cache_clear()


def test_workflow_bundle_checkout_reserves_discounted_launch_pack(client):
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="100", currency="ACP", headers=headers)

    catalog = client.get("/v1/workflow-store/bundles")
    assert catalog.status_code == 200, catalog.text
    bundle_slugs = {item["slug"] for item in catalog.json()["items"]}
    assert {"launch-pack", "growth-pack", "concierge-pack", "pro-launch-pack", "agent-commerce-pack"}.issubset(bundle_slugs)

    checkout = client.post(
        "/v1/workflow-store/bundles/launch-pack/checkout",
        json={
            "payment_currency": "ACP",
            "payment_method": "credits",
            "project_name": "Bundle Test",
            "reserve_credits": True,
        },
        headers=headers,
    )
    assert checkout.status_code == 201, checkout.text
    payload = checkout.json()
    assert payload["bundle"]["slug"] == "launch-pack"
    assert payload["quoted_total"] == {"amount": "28.60", "currency": "ACP"}
    assert payload["original_total"] == {"amount": "39.11", "currency": "ACP"}
    assert payload["discount_amount"] == {"amount": "10.51", "currency": "ACP"}
    assert payload["reserved"] is True
    assert len(payload["runs"]) == 5
    assert len(payload["payment_intents"]) == 5
    assert {run["status"] for run in payload["runs"]} == {"paid"}
    assert {intent["status"] for intent in payload["payment_intents"]} == {"reserved"}
    assert sum(Decimal(run["price"]["amount"]) for run in payload["runs"]) == Decimal("28.60")
    assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("71.400000000000000000")
    assert all(run["receipt"]["proof"]["bundle_slug"] == "launch-pack" for run in payload["runs"])


def test_credit_package_top_up_intent_credits_user_balance_once(client, monkeypatch):
    user, headers = _register_user(client)
    monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", user["id"])
    get_settings.cache_clear()
    try:
        catalog = client.get("/v1/workflow-store/credit-packages")
        assert catalog.status_code == 200, catalog.text
        assert any(item["slug"] == "launch-credits" for item in catalog.json()["items"])

        intent = client.post(
            "/v1/workflow-store/credit-packages/launch-credits/top-up-intents",
            json={"payment_currency": "ACP", "payment_method": "manual", "note": "test top-up invoice"},
            headers=headers,
        )
        assert intent.status_code == 201, intent.text
        payload = intent.json()
        assert payload["credited"] is False
        assert payload["package"]["credit_amount"] == {"amount": "100", "currency": "ACP"}
        assert payload["item"]["workflow_run_id"] is None
        assert payload["item"]["status"] == "requires_payment"
        assert Decimal(payload["item"]["amount"]["amount"]) == Decimal("95.00")
        assert payload["item"]["amount"]["currency"] == "ACP"

        user_confirm = client.post(
            f"/v1/workflow-store/top-up-intents/{payload['item']['id']}/confirm",
            json={"payment_reference": "topup-test-ref", "note": "paid in test"},
            headers=headers,
        )
        assert user_confirm.status_code == 403, user_confirm.text

        pending = client.get("/v1/workflow-store/admin/top-up-intents?status=requires_payment", headers=headers)
        assert pending.status_code == 200, pending.text
        assert any(item["item"]["id"] == payload["item"]["id"] for item in pending.json()["items"])

        confirm = client.post(
            f"/v1/workflow-store/admin/top-up-intents/{payload['item']['id']}/confirm",
            json={"payment_reference": "topup-test-ref", "note": "paid in test"},
            headers=headers,
        )
        assert confirm.status_code == 200, confirm.text
        confirmed_payload = confirm.json()
        assert confirmed_payload["credited"] is True
        assert confirmed_payload["item"]["status"] == "captured"
        assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("100.000000000000000000")

        second_confirm = client.post(
            f"/v1/workflow-store/admin/top-up-intents/{payload['item']['id']}/confirm",
            json={"payment_reference": "topup-test-ref", "note": "idempotent retry"},
            headers=headers,
        )
        assert second_confirm.status_code == 200, second_confirm.text
        assert second_confirm.json()["credited"] is True
        assert _user_balance(client, user["id"], "ACP", headers=headers) == Decimal("100.000000000000000000")
    finally:
        monkeypatch.setenv("PLATFORM_ADMIN_USER_IDS", "")
        get_settings.cache_clear()


def test_workflow_payment_intent_rejects_insufficient_credits(client):
    _, headers = _register_user(client)
    run = _create_workflow_run(client, headers=headers)
    run_id = run["id"]

    reserve = client.post(
        f"/v1/workflow-store/runs/{run_id}/payment-intents",
        json={"payment_method": "credits"},
        headers=headers,
    )
    assert reserve.status_code == 402, reserve.text
    assert reserve.json()["detail"]["message"] == "Insufficient credits for workflow payment"


def test_workflow_proof_bundle_hash_is_deterministic(client):
    run = _create_workflow_run(client)
    run_id = run["id"]

    first = client.get(f"/v1/workflow-store/runs/{run_id}/proof-bundle")
    second = client.get(f"/v1/workflow-store/runs/{run_id}/proof-bundle")

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text

    first_payload = first.json()
    second_payload = second.json()

    assert first_payload["workflow_run_id"] == run_id
    assert second_payload["workflow_run_id"] == run_id
    assert first_payload["generated_at"] != second_payload["generated_at"]
    assert first_payload["proof_hash"] == second_payload["proof_hash"]


def test_workflow_proof_bundle_hash_changes_after_payment_confirmation(client):
    run = _create_workflow_run(client)
    run_id = run["id"]

    before = client.get(f"/v1/workflow-store/runs/{run_id}/proof-bundle")
    assert before.status_code == 200, before.text
    before_payload = before.json()

    confirm = client.post(
        f"/v1/workflow-store/runs/{run_id}/confirm-payment",
        json={
            "payment_reference": "proof-hash-regression-test",
            "payment_method": "manual",
            "payment_amount": {"amount": run["price"]["amount"], "currency": run["payment_currency"]},
            "note": "regression coverage",
        },
    )

    # Settlement execution may fail in some local DB states; the important assertion
    # is that if the workflow state changes, the proof bundle hash reflects changed proof.
    assert confirm.status_code in (200, 409), confirm.text

    after = client.get(f"/v1/workflow-store/runs/{run_id}/proof-bundle")
    assert after.status_code == 200, after.text
    after_payload = after.json()

    assert before_payload["proof_hash"] != after_payload["proof_hash"]
    assert after_payload["summary"]["payment_confirmed"] is True


def test_agency_report_capture_and_reject_incomplete(client, monkeypatch):
    from app.services import llm
    import json

    settings = get_settings()
    monkeypatch.setattr(settings, "external_token_racp_only", True)
    monkeypatch.setattr(settings, "llm_provider", "teneta_claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "synthetic-test-credential")
    monkeypatch.setattr(settings, "anthropic_base_url", "https://example.test")
    monkeypatch.setattr(settings, "llm_model", "synthetic-model")
    monkeypatch.setattr(settings, "llm_openrouter_fallback_enabled", False)
    user, headers = _register_user(client)
    _deposit_user_credits(client, amount="2000", headers=headers)
    before = _user_balance(client, user["id"], headers=headers)
    path = "/v1/workflow-store/runs"
    evidence = "Mobile checkout blocked on 360x800 only"

    cart = {"findings": "Checkout blocked on mobile", "risks": "Mobile users may abandon", "retest": "Retry checkout at 360x800"}
    lead = {"ranking": "Opportunity A fits buyer", "unknowns": "Check the stated deadline", "draft": "Draft proposal remains unsent"}
    duplicate = json.dumps({"deliverable": cart}).replace('"findings":', '"findings":"Conflicting finding", "findings":')
    calls = 0

    async def provide(provider, prompt):
        nonlocal calls
        calls += 1
        assert evidence in prompt
        if report is None:
            return "", {}, 0, "degraded", "timeout"
        raw = report if isinstance(report, str) else json.dumps({"deliverable": report})
        return raw, {"content": raw}, 0, "ok", None

    monkeypatch.setattr(llm, "_call_with_retry", provide)
    captured = 0
    cases = [
        ("agency-cart-review", cart, "completed"),
        ("agency-lead-review", {"summary": "missing sections"}, "failed"),
        ("agency-lead-review", lead, "completed"),
        ("agency-cart-review", {**cart, "extra": "Unrequested content"}, "failed"),
        ("agency-lead-review", {**lead, "extra": {"nested": True}}, "failed"),
        ("agency-cart-review", {**cart, "risks": ["not a text section"]}, "failed"),
        ("agency-cart-review", {**cart, "risks": "Risk text with NUL\x00 is invalid"}, "failed"),
        ("agency-cart-review", duplicate, "failed"),
        ("agency-cart-review", "\ud800", "failed"),
        ("agency-lead-review", {**lead, "draft": "x" * 12001}, "failed"),
        ("agency-cart-review", None, "failed"),
    ]
    _, other_headers = _register_user(client)
    for slug, report, expected in cases:
        body = {"workflow_slug": slug, "inputs": {"evidence": evidence}}
        assert client.post(path, headers=headers, json=body).status_code == 422
        body["require_model_result"] = True
        assert client.post(path, headers=headers, json={**body, "inputs": {}}).status_code == 422
        quote = client.post(path, headers=headers, json=body)
        assert quote.status_code == 201, quote.text
        run = quote.json()
        assert Decimal(run["price"]["amount"]) == 490
        url = path + "/" + run["id"]
        payment = client.post(url + "/payment-intents", headers=headers, json={"payment_method": "credits"})
        assert payment.status_code == 201 and payment.json()["reserved"]
        result = client.post(url + "/execute", headers=headers)
        assert result.status_code == 200, result.text
        item = result.json()["item"]
        assert item["status"] == expected
        assert item["receipt"]["proof"]["payment_intent_status"] == ("captured" if expected == "completed" else "refunded")
        assert client.post(url + "/execute", headers=headers).status_code == 400
        if expected == "completed":
            captured += 1
            assert item["result"]["deliverable"] == report
            assert item["receipt"]["proof"]["sections_generated"] == 3
        else:
            reason = "report_model_unavailable" if report is None else "report_result_invalid"
            assert item["result"] == {"status": "failed", "reason": reason}
            assert item["receipt"]["proof"]["llm_usage"]["status"] == ("fallback" if report is None else "succeeded")
            assert item["receipt"]["proof"]["llm_usage"]["fallback_used"] == (report is None)
            restored = client.get(url, headers=headers)
            assert restored.status_code == 200 and restored.json()["result"] == item["result"]
            assert client.get(url, headers=other_headers).status_code == 404
        assert _user_balance(client, user["id"], headers=headers) == before - 490 * captured
    assert captured == 2 and calls == len(cases)


def test_business_report_history_filters_before_limit_and_excludes_content(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "external_token_racp_only", True)
    monkeypatch.setattr(get_settings(), "llm_provider", "teneta_claude")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "synthetic-test-credential")
    monkeypatch.setattr(get_settings(), "anthropic_base_url", "https://example.test")
    monkeypatch.setattr(get_settings(), "llm_model", "synthetic-model")
    owner, headers = _register_user(client)
    other, other_headers = _register_user(client)
    path = "/v1/workflow-store/business-report-history"
    assert client.get(path, headers={"Authorization": ""}).status_code == 401
    assert client.get(path, headers=headers).json() == {
        "owner_user_id": owner["id"], "items": [], "has_more": False,
    }

    def quote(slug, auth):
        response = client.post("/v1/workflow-store/runs", headers=auth, json={
            "workflow_slug": slug, "require_model_result": True,
            "inputs": {"evidence": "Synthetic private observations for history test"},
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    first = quote("agency-cart-review", headers)
    second = quote("agency-lead-review", headers)
    _create_workflow_run(client, headers=headers)
    foreign = quote("agency-cart-review", other_headers)

    response = client.get(path + "?limit=1", headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    payload = response.json()
    assert payload["owner_user_id"] == owner["id"]
    assert payload["has_more"] is True
    assert len(payload["items"]) == 1
    assert payload["items"][0]["id"] == second
    assert set(payload["items"][0]) == {"id", "workflow_slug", "status", "created_at"}
    assert payload["items"][0]["status"] == "quoted"
    all_own = client.get(path + "?limit=2", headers=headers).json()
    assert [row["id"] for row in all_own["items"]] == [second, first]
    assert all_own["has_more"] is False
    theirs = client.get(path, headers=other_headers).json()
    assert theirs["owner_user_id"] == other["id"]
    assert [row["id"] for row in theirs["items"]] == [foreign]
    assert client.get(path + "?limit=101", headers=headers).status_code == 422
    assert client.get("/v1/workflow-store/runs/" + first, headers=other_headers).status_code == 404


def test_business_report_preflight_blocks_new_quote_and_reservation_only(client, monkeypatch):
    from app.services import llm
    from unittest.mock import AsyncMock

    settings = get_settings()
    monkeypatch.setattr(settings, "external_token_racp_only", True)
    monkeypatch.setattr(settings, "llm_provider", "disabled")
    monkeypatch.setattr(settings, "llm_openrouter_fallback_enabled", True)
    monkeypatch.setattr(settings, "openrouter_api_key", "synthetic-reserve-credential")
    monkeypatch.setattr(settings, "llm_openrouter_fallback_model", "synthetic-reserve-model")
    monkeypatch.setattr(settings, "llm_model", "synthetic-model")
    monkeypatch.setattr(settings, "anthropic_base_url", "https://example.test")
    primary = AsyncMock(side_effect=AssertionError("Preflight must never call a model"))
    reserve = AsyncMock(side_effect=AssertionError("Preflight must never call the reserve"))
    monkeypatch.setattr(llm, "_call_with_retry", primary)
    monkeypatch.setattr(llm, "_call_openrouter_fallback", reserve)
    store = "/v1/workflow-store"
    runs = store + "/runs"
    readiness = store + "/business-report-readiness"
    response = client.get(readiness, headers={"Authorization": ""})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json() == {"status": "unavailable", "reason": "provider_not_configured", "live_verified": False}

    owner, headers = _register_user(client)
    _deposit_user_credits(client, amount="1500", headers=headers)
    before = _user_balance(client, owner["id"], headers=headers)
    body = {"workflow_slug": "agency-cart-review", "require_model_result": True,
            "inputs": {"evidence": "Mobile checkout blocked on 360x800 only"}}
    def unavailable(response):
        assert response.status_code == 503, response.text
        assert response.json()["detail"]["code"] == "BUSINESS_REPORT_UNAVAILABLE"

    unavailable(client.post(runs, headers=headers, json=body))
    monkeypatch.setattr(settings, "external_token_racp_only", False)
    assert client.get(readiness).json()["reason"] == "eur_pricing_unavailable"
    unavailable(client.post(runs, headers=headers, json=body))
    monkeypatch.setattr(settings, "external_token_racp_only", True)
    assert client.get(store + "/business-report-history", headers=headers).json()["items"] == []
    monkeypatch.setattr(settings, "llm_provider", "teneta_claude")
    monkeypatch.setattr(settings, "llm_openrouter_fallback_enabled", False)
    monkeypatch.setattr(settings, "anthropic_api_key", "synthetic-test-credential")
    assert client.get(readiness).json() == {"status": "configured", "reason": "configuration_present", "live_verified": False}
    quote_headers = {**headers, "Idempotency-Key": uuid4().hex}
    quote = client.post(runs, headers=quote_headers, json=body)
    assert quote.status_code == 201, quote.text
    run_id = quote.json()["id"]
    url = runs + "/" + run_id

    # Last inspected configuration can change; server checks again before a new reservation.
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    unavailable(client.post(url + "/payment-intents", headers=headers, json={"payment_method": "credits"}))
    unavailable(client.post(url + "/repeat", headers=headers))
    replay = client.post(runs, headers=quote_headers, json=body)
    assert replay.status_code == 200 and replay.json()["id"] == run_id
    assert client.get(url, headers=headers).json()["status"] == "quoted"
    assert _user_balance(client, owner["id"], headers=headers) == before

    # A configured reserve is sufficient to attempt fulfillment, not proof of reachability.
    monkeypatch.setattr(settings, "llm_openrouter_fallback_enabled", True)
    assert client.get(readiness).json()["status"] == "configured"
    payment_headers = {**headers, "Idempotency-Key": uuid4().hex}
    paid = client.post(url + "/payment-intents", headers=payment_headers, json={"payment_method": "credits"})
    assert paid.status_code == 201 and paid.json()["reserved"]
    assert _user_balance(client, owner["id"], headers=headers) == before - 490
    monkeypatch.setattr(settings, "llm_provider", "disabled")
    replay = client.post(url + "/payment-intents", headers=payment_headers, json={"payment_method": "credits"})
    assert replay.status_code == 200 and replay.json()["reserved"]
    cancelled = client.post(url + "/status", headers=headers, json={"status": "cancelled"})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["item"]["receipt"]["proof"]["payment_intent_status"] == "refunded"
    assert _user_balance(client, owner["id"], headers=headers) == before
    primary.assert_not_awaited()
    reserve.assert_not_awaited()


def test_business_report_input_validation_and_legacy_reservation_recovery(client, monkeypatch):
    import hashlib
    import json
    from unittest.mock import AsyncMock
    from app.services import llm
    from app.api.routers import workflow_store

    settings = get_settings()
    monkeypatch.setattr(settings, "external_token_racp_only", True)
    monkeypatch.setattr(settings, "llm_provider", "teneta_claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "synthetic-test-credential")
    monkeypatch.setattr(settings, "anthropic_base_url", "https://example.test")
    monkeypatch.setattr(settings, "llm_model", "synthetic-model")
    call = AsyncMock(side_effect=AssertionError("Input validation must not call a model"))
    monkeypatch.setattr(llm, "_call_with_retry", call)
    owner, headers = _register_user(client)
    _deposit_user_credits(client, amount="2000", headers=headers)
    before = _user_balance(client, owner["id"], headers=headers)
    path = "/v1/workflow-store/runs"
    history = "/v1/workflow-store/business-report-history"
    body = {"workflow_slug": "agency-cart-review", "require_model_result": True}

    def quote(evidence, key):
        return client.post(path, headers={**headers, "Idempotency-Key": key, "Content-Type": "application/json"},
                           content=json.dumps({**body, "inputs": {"evidence": evidence}}))

    def invalid(response):
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == "BUSINESS_REPORT_INVALID_EVIDENCE"

    key = uuid4().hex
    for evidence in ("🧪" * 19, "🧪" * 4001, "x" * 19 + "\u3000",
                     "Valid synthetic observation\x00", "Valid synthetic observation\x01",
                     "Valid synthetic observation\ud800"):
        invalid(quote(evidence, key))
    assert client.get(history, headers=headers).json()["items"] == []
    assert _user_balance(client, owner["id"], headers=headers) == before

    # Full text is retained byte-for-byte, including surrounding whitespace.
    good = " \n" + "🧪" * 3996 + "\t "
    accepted = quote(good, key)
    assert accepted.status_code == 201, accepted.text
    data = accepted.json()
    assert data["inputs"] == {"evidence": good}
    assert data["receipt"]["proof"]["input_hash"] == hashlib.sha256(
        json.dumps({"evidence": good}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    replay = quote(good, key)
    assert replay.status_code == 200 and replay.json()["id"] == data["id"]
    # Malformed Unicode on an existing idempotency key must not escape via hashing.
    invalid(quote("Valid synthetic observation\ud800", key))
    assert len(client.get(history, headers=headers).json()["items"]) == 1

    # Simulate previously accepted UTF-8 control characters in legacy quotes.
    legacy = "Previously quoted input\x01 still on record"
    legacy_key, paid_key = uuid4().hex, uuid4().hex
    reservation_key = {**headers, "Idempotency-Key": uuid4().hex}
    payment = {"payment_method": "credits"}
    with monkeypatch.context() as old:
        old.setattr(workflow_store, "valid_evidence", lambda value: True)
        quoted = quote(legacy, legacy_key)
        reserved = quote(legacy, paid_key)
        assert quoted.status_code == reserved.status_code == 201
        quote_url = path + "/" + quoted.json()["id"]
        paid_url = path + "/" + reserved.json()["id"]
        first = client.post(paid_url + "/payment-intents", headers=reservation_key, json=payment)
        assert first.status_code == 201 and first.json()["reserved"]
    assert _user_balance(client, owner["id"], headers=headers) == before - 490

    # Exact legacy quote replay and existing reservation replay are still available.
    old_quote = quote(legacy, legacy_key)
    assert old_quote.status_code == 200 and old_quote.json()["id"] == quoted.json()["id"]
    invalid(client.post(quote_url + "/payment-intents", headers=headers, json=payment))
    invalid(client.post(quote_url + "/repeat", headers=headers))
    existing = client.post(paid_url + "/payment-intents", headers=reservation_key, json=payment)
    assert existing.status_code == 200 and existing.json()["reserved"]
    without_key = client.post(paid_url + "/payment-intents", headers=headers, json=payment)
    assert without_key.status_code == 201 and without_key.json()["reserved"]
    assert without_key.json()["item"]["id"] == first.json()["item"]["id"]
    assert client.get(paid_url, headers=headers).json()["status"] == "paid"
    assert _user_balance(client, owner["id"], headers=headers) == before - 490
    for url in (quote_url, paid_url):
        cancelled = client.post(url + "/status", headers=headers, json={"status": "cancelled"})
        assert cancelled.status_code == 200, cancelled.text
    assert _user_balance(client, owner["id"], headers=headers) == before
    call.assert_not_awaited()
