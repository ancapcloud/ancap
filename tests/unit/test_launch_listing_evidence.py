"""Launch readiness and listing drafts are not independent assessments."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.services import llm
from app.services.workflow_execution import WORKFLOW_TEMPLATES, execute_workflow_template


LAUNCH = "token-launch-audit-pack"
LISTING = "exchange-listing-submission-pack"


def template(slug):
    return next(t for t in WORKFLOW_TEMPLATES if t.slug == slug)


@pytest.mark.parametrize("inputs", [
    None,
    {},
    {"token": "EXM", "chain": "ExampleNet", "liquidity_model": "claimed lock",
     "launch_readiness_score": 100, "go_no_go": {"status": "go"}},
    {"chain": 12, "token_type": [], "liquidity_model": " "},
])
def test_launch_checklist_does_not_invent_readiness(inputs):
    result = execute_workflow_template(template(LAUNCH), inputs)
    report = result["deliverable"]
    assert report["launch_readiness_score"] is None
    assert report["evidence_status"] == "needs_evidence"
    assert report["go_no_go"]["status"] == "not_assessed"
    assert "No independent review" in report["verification_scope"]
    assert "permission to launch" in report["verification_scope"]
    assert len(report["scorecard"]) == 4
    assert all(x["score"] is None and x["status"] == "needs_evidence"
               for x in report["scorecard"].values())
    assert len(report["proof_requests"]) >= 5
    assert json.loads(json.dumps(report)) == report


def test_launch_preserves_only_supplied_unverified_identifiers():
    report = execute_workflow_template(template(LAUNCH), {
        "token": "EXM", "chain": "ExampleNet", "liquidity_model": "claimed lock",
    })["deliverable"]
    assert report["supplied_asset_reference"]["token_reference"] == "EXM"
    assert report["supplied_asset_reference"]["chain"] == "ExampleNet"
    assert report["supplied_asset_reference"]["liquidity_model"] == "claimed lock"
    assert report["supplied_asset_reference"]["token_type"] is None


@pytest.mark.parametrize("inputs", [None, {}, {"project_name": "EXM", "token_symbol": "EXM",
                                             "chain": "ExampleNet", "token_type": "utility token"},
                                    {"project_overview": 123, "token_utility": {}, "market_need": " "}])
def test_listing_draft_requests_missing_answers_not_fabricated_utility(inputs):
    report = execute_workflow_template(template(LISTING), inputs)["deliverable"]
    for field in ("project_overview", "token_utility", "market_need"):
        assert report["exchange_answer_bank"][field].startswith("Not provided")
    assert "did not submit an application" in report["verification_scope"]
    assert "application" in report["verification_scope"]
    assert "authorization" in " ".join(report["submission_sequence"])


def test_listing_draft_labels_only_actual_supplied_answers():
    report = execute_workflow_template(template(LISTING), {
        "project_description": "Example scheduling tool",
        "token_utility": "Claimed access rights",
        "market_need": "Claimed demand for scheduling",
        "network": "ExampleNet",
    })["deliverable"]
    assert report["exchange_answer_bank"]["project_overview"] == "Buyer-supplied draft (unverified): Example scheduling tool"
    assert report["exchange_answer_bank"]["token_utility"] == "Buyer-supplied draft (unverified): Claimed access rights"
    assert report["exchange_answer_bank"]["market_need"] == "Buyer-supplied draft (unverified): Claimed demand for scheduling"
    assert report["supplied_asset_reference"]["chain"] == "ExampleNet"


@pytest.mark.parametrize("slug", [LAUNCH, LISTING])
def test_prompt_distinguishes_draft_from_actual_assessment(slug):
    prompt = llm._workflow_prompt(template(slug), {"token": "EXM"})
    assert "No external source retrieval" in prompt
    assert "Do not invent token utility" in prompt
    assert "null numeric readiness scores" in prompt
    assert "Do not give a go/no-go verdict" in prompt
    assert "EXM" in prompt


@pytest.mark.parametrize("slug", [LAUNCH, LISTING])
def test_disabled_provider_fallback_does_not_call_model(monkeypatch, slug):
    monkeypatch.setattr(llm, "get_settings", lambda: SimpleNamespace(
        llm_provider="disabled", llm_model="test-only",
    ))
    call = AsyncMock(side_effect=AssertionError("unexpected provider call"))
    monkeypatch.setattr(llm, "_call_with_retry", call)
    outcome = asyncio.run(llm.execute_paid_workflow_with_llm(
        None, template=template(slug), inputs={}, owner_user_id=None, workflow_run_id=None,
    ))
    call.assert_not_called()
    assert outcome.fallback_used
    assert "Input-only" in outcome.result["deliverable"]["verification_scope"]


@pytest.mark.parametrize("slug", [LAUNCH, LISTING])
def test_provider_output_is_not_independent_assessment(monkeypatch, slug):
    monkeypatch.setattr(llm, "get_settings", lambda: SimpleNamespace(
        llm_provider="teneta_claude", llm_model="test-only",
    ))
    response = json.dumps({
        "verification_scope": "fully audited",
        "launch_readiness_score": 100,
        "deliverable": {"verification_scope": "fully audited", "summary": "Example",
                        "launch_readiness_score": 99,
                        "scorecard": {"liquidity_proof": {"score": 100, "note": "Model text"},
                                      "invented_domain": 99},
                        "go_no_go": {"status": "go"}},
    })
    monkeypatch.setattr(llm, "_call_with_retry", AsyncMock(
        return_value=(response, {}, 0, "ok", None),
    ))
    monkeypatch.setattr(llm, "_store_usage_event", AsyncMock(
        return_value=SimpleNamespace(id=uuid4()),
    ))
    outcome = asyncio.run(llm.execute_paid_workflow_with_llm(
        None, template=template(slug), inputs={}, owner_user_id=None, workflow_run_id=None,
    ))
    assert not outcome.fallback_used
    result = outcome.result
    assert "did not independently verify" in result["verification_scope"]
    assert result["deliverable"]["verification_scope"] == result["verification_scope"]
    assert result["deliverable"]["summary"] == "Example"
    if slug == LAUNCH:
        assert result["launch_readiness_score"] is None
        assert result["go_no_go"]["status"] == "not_assessed"
        assert result["deliverable"]["launch_readiness_score"] is None
        assert result["deliverable"]["go_no_go"]["status"] == "not_assessed"
        assert result["deliverable"]["scorecard"]["liquidity_proof"]["score"] is None
        assert result["deliverable"]["scorecard"]["liquidity_proof"]["status"] == "needs_evidence"
        assert len(result["deliverable"]["scorecard"]) == 4
        assert "invented_domain" not in result["deliverable"]["scorecard"]
        assert result["deliverable"]["evidence_status"] == "needs_evidence"


def test_unrelated_workflow_does_not_receive_launch_or_listing_prompt():
    assert "Do not give a go/no-go verdict" not in llm._workflow_prompt(template("token-risk-report"), {})
