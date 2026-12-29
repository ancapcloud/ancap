"""Standard token listing packs cannot infer unsupported project facts."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.services import llm
from app.services.workflow_execution import WORKFLOW_TEMPLATES, execute_workflow_template


def template():
    return next(t for t in WORKFLOW_TEMPLATES if t.slug == "token-listing-pack")


@pytest.mark.parametrize("inputs", [None, {}, {"token_type": " ", "chain": 12, "audience": []}])
def test_blank_inputs_are_not_replaced_by_default_token_facts(inputs):
    result = execute_workflow_template(template(), inputs)
    report = result["deliverable"]
    assert all(value is None for value in report["positioning_summary"].values())
    assert all(text.startswith("Not provided") for text in report["listing_copy"].values())
    assert all(text.startswith("Not provided") for text in report["exchange_form_answers"].values())
    assert "token_utility" in report["missing_fields"]
    assert "did not independently verify" in report["verification_scope"]
    assert "No application was submitted" in report["verification_scope"]
    assert json.loads(json.dumps(report)) == report


def test_identifiers_alone_do_not_imply_utility_or_business_model():
    report = execute_workflow_template(template(), {
        "project": "Example", "symbol": "EXM", "network": "ExampleNet",
        "token_type": "claimed token type", "token": "sample-token-reference",
    })["deliverable"]
    assert report["positioning_summary"]["project"] == "Example"
    assert report["positioning_summary"]["token_symbol"] == "EXM"
    assert report["positioning_summary"]["token_reference"] == "sample-token-reference"
    assert report["positioning_summary"]["chain"] == "ExampleNet"
    assert report["positioning_summary"]["token_utility"] is None
    assert report["exchange_form_answers"]["token_utility"].startswith("Not provided")
    assert report["exchange_form_answers"]["what_is_project"].startswith("Not provided")
    assert report["listing_copy"]["medium"].startswith("Buyer-supplied draft (unverified): ")
    assert "EXM" in report["listing_copy"]["medium"]
    assert "Token reference: sample-token-reference" in report["listing_copy"]["medium"]
    assert "incentives" not in report["listing_copy"]["long"]
    assert "crypto-native" not in report["listing_copy"]["long"]


def test_supplied_draft_text_preserved_without_inventing_other_facts():
    report = execute_workflow_template(template(), {
        "project_name": "Example", "project_overview": "Claimed scheduling service",
        "problem": "Claimed missed appointments", "solution": "Claimed calendar",
        "token_utility": "Claimed reservation access", "chain": "ExampleNet",
        "contract_address": "sample-address", "audience": "Clinics",
    })["deliverable"]
    assert report["exchange_form_answers"]["what_is_project"] == "Buyer-supplied draft (unverified): Claimed scheduling service"
    assert report["exchange_form_answers"]["token_utility"] == "Buyer-supplied draft (unverified): Claimed reservation access"
    assert report["exchange_form_answers"]["solution"] == "Buyer-supplied draft (unverified): Claimed calendar"
    assert "Contract address: sample-address" in report["listing_copy"]["long"]
    assert "market" in report["missing_fields"]
    assert "liquidity_model" in report["missing_fields"]
    assert "target_users" in report["exchange_form_answers"]


def test_listing_model_prompt_has_no_unsupported_claims_or_submission():
    prompt = llm._workflow_prompt(template(), {"project_name": "Example"})
    assert "No external source retrieval" in prompt
    assert "Do not invent token utility" in prompt
    assert "identify missing information" in prompt
    assert "Example" in prompt


def test_disabled_model_returns_input_only_draft(monkeypatch):
    monkeypatch.setattr(llm, "get_settings", lambda: SimpleNamespace(
        llm_provider="disabled", llm_model="test-only",
    ))
    call = AsyncMock(side_effect=AssertionError("unexpected provider call"))
    monkeypatch.setattr(llm, "_call_with_retry", call)
    outcome = asyncio.run(llm.execute_paid_workflow_with_llm(
        None, template=template(), inputs={}, owner_user_id=None, workflow_run_id=None,
    ))
    call.assert_not_called()
    assert outcome.fallback_used
    assert outcome.result["deliverable"]["exchange_form_answers"]["network"].startswith("Not provided")


def test_provider_cannot_override_verification_scope(monkeypatch):
    monkeypatch.setattr(llm, "get_settings", lambda: SimpleNamespace(
        llm_provider="teneta_claude", llm_model="test-only",
    ))
    response = json.dumps({
        "verification_scope": "fully verified",
        "deliverable": {"verification_scope": "fully verified", "summary": "Example"},
    })
    monkeypatch.setattr(llm, "_call_with_retry", AsyncMock(
        return_value=(response, {}, 0, "ok", None),
    ))
    monkeypatch.setattr(llm, "_store_usage_event", AsyncMock(
        return_value=SimpleNamespace(id=uuid4()),
    ))
    result = asyncio.run(llm.execute_paid_workflow_with_llm(
        None, template=template(), inputs={}, owner_user_id=None, workflow_run_id=None,
    )).result
    assert "did not independently verify" in result["verification_scope"]
    assert result["deliverable"]["verification_scope"] == result["verification_scope"]
    assert "No application was submitted" in result["verification_scope"]
