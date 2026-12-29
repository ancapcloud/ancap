"""Both risk workflows must distinguish a checklist from actual verification."""
import json

import pytest

from app.services.llm import _workflow_prompt
from app.services.workflow_execution import WORKFLOW_TEMPLATES, execute_workflow_template


SLUGS = ("token-risk-report", "token-risk-report-pro")


def template(slug):
    return next(t for t in WORKFLOW_TEMPLATES if t.slug == slug)


@pytest.mark.parametrize("slug", SLUGS)
@pytest.mark.parametrize("inputs", [
    None,
    {},
    {"token_type": " ", "chain": 42, "liquidity_model": {"not": "a string"}},
    {"project_name": "Example", "token_symbol": "EXM", "chain": "Base",
     "contract_address": "0xexample", "token_type": "utility token",
     "liquidity_model": "locked", "holders": [1, 2], "overall_score": 99,
     "verification_scope": "fully audited"},
])
def test_unverified_inputs_never_produce_a_risk_rating(slug, inputs):
    result = execute_workflow_template(template(slug), inputs)
    report = result["deliverable"]
    domains = report.get("risk_matrix") or report["risk_domains"]
    assert result["status"] == "completed"
    assert report["evidence_status"] == "needs_evidence"
    assert all(domain["rating"] == "needs_evidence" for domain in domains.values())
    assert report.get("overall_score") is None
    assert "No independent" in report["verification_scope"]
    assert "missing evidence does not establish safety or risk severity" in report["verification_scope"]
    assert "Not investment advice" in report["verification_scope"]
    assert json.loads(json.dumps(report)) == report


@pytest.mark.parametrize("slug", SLUGS)
def test_missing_asset_identifiers_remain_unknown(slug):
    report = execute_workflow_template(template(slug), {})["deliverable"]
    assert report["supplied_asset_reference"]
    assert all(value is None for value in report["supplied_asset_reference"].values())


@pytest.mark.parametrize("slug", SLUGS)
def test_supplied_identifiers_are_labeled_claims_even_with_mcp_aliases(slug):
    report = execute_workflow_template(template(slug), {
        "token": "EXM", "project": "Example", "symbol": "EX",
        "network": "ExampleNet", "contract_address": " 0xexample ",
        "token_type": "claimed type", "liquidity_model": "claimed lock",
        "region": "EU",
    })["deliverable"]
    assert report["supplied_asset_reference"] == {
        "project_name": "Example", "token_symbol": "EX", "token_reference": "EXM",
        "chain": "ExampleNet", "contract_address": "0xexample",
        "token_type": "claimed type", "liquidity_model": "claimed lock", "geography": "EU",
    }
    assert report["evidence_status"] == "needs_evidence"


@pytest.mark.parametrize("slug", SLUGS)
def test_llm_prompt_requires_unverified_claims_and_no_score(slug):
    prompt = _workflow_prompt(template(slug), {"token": "EXM"})
    assert "No external source retrieval or blockchain verification" in prompt
    assert "needs_evidence" in prompt
    assert "null for any overall_score" in prompt
    assert "Do not invent contract addresses" in prompt
    assert "Buyer inputs:" in prompt
    assert "EXM" in prompt


def test_nonrisk_prompt_unchanged():
    assert "input-only token due-diligence" not in _workflow_prompt(template("token-listing-pack"), {})


@pytest.mark.parametrize("slug", SLUGS)
def test_disabled_provider_returns_unscored_template_without_call(monkeypatch, slug):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.services import llm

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
    assert outcome.result["deliverable"]["evidence_status"] == "needs_evidence"
    assert outcome.result["deliverable"].get("overall_score") is None


@pytest.mark.parametrize("slug", SLUGS)
def test_provider_cannot_override_server_verification_scope(monkeypatch, slug):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.services import llm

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
    outcome = asyncio.run(llm.execute_paid_workflow_with_llm(
        None, template=template(slug), inputs={}, owner_user_id=None, workflow_run_id=None,
    ))
    assert not outcome.fallback_used
    scope = outcome.result["verification_scope"]
    assert "did not independently verify" in scope
    assert outcome.result["deliverable"]["verification_scope"] == scope
    assert outcome.result["deliverable"]["summary"] == "Example"


@pytest.mark.parametrize("slug", SLUGS)
def test_public_sample_is_fictional_and_unscored(slug):
    from app.services.workflow_samples import sample_report

    sample = sample_report(slug)
    assert sample["sample"] is True
    assert sample["score"] == "Not assessed — evidence required"
    assert "fictional editorial sample" in sample["disclaimer"]
    assert sample["quality_contract"]
