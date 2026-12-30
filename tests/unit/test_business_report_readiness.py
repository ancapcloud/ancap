from types import SimpleNamespace

import pytest

from app.services.agency_reports import business_report_readiness


@pytest.fixture
def settings():
    return SimpleNamespace(
        external_token_racp_only=True,
        llm_provider="teneta_claude",
        llm_model="test-model",
        anthropic_api_key="",
        anthropic_base_url="https://example.test",
        openai_api_key="",
        ollama_base_url="",
        llm_openrouter_fallback_enabled=False,
        openrouter_api_key="",
        llm_openrouter_fallback_model="reserve-model",
        llm_fallback_to_template=True,
    )


def test_template_fallback_is_not_report_readiness(settings):
    assert business_report_readiness(settings).model_dump() == {
        "status": "unavailable", "reason": "provider_not_configured", "live_verified": False
    }
    settings.anthropic_api_key = "synthetic-credential"
    assert business_report_readiness(settings).model_dump() == {
        "status": "configured", "reason": "configuration_present", "live_verified": False
    }
    settings.llm_model = ""
    assert business_report_readiness(settings).status == "unavailable"


def test_dispatch_and_reserve_configuration(settings):
    settings.llm_provider = "ollama"
    assert business_report_readiness(settings).status == "unavailable"
    settings.ollama_base_url = "http://localhost:11434"
    assert business_report_readiness(settings).status == "configured"
    settings.llm_provider = "openai"
    assert business_report_readiness(settings).status == "unavailable"
    settings.openai_api_key = "synthetic-credential"
    assert business_report_readiness(settings).status == "configured"
    settings.openai_api_key = "  "
    settings.openrouter_api_key = "synthetic-reserve-credential"
    assert business_report_readiness(settings).status == "unavailable"
    settings.llm_openrouter_fallback_enabled = True
    assert business_report_readiness(settings).status == "configured"
    settings.llm_openrouter_fallback_model = ""
    assert business_report_readiness(settings).status == "unavailable"
    settings.llm_openrouter_fallback_model = "reserve-model"
    settings.llm_provider = "disabled"
    assert business_report_readiness(settings).status == "unavailable"
    settings.llm_provider = " TENETA_CLAUDE "
    assert business_report_readiness(settings).status == "configured"
    settings.external_token_racp_only = False
    assert business_report_readiness(settings).reason == "eur_pricing_unavailable"
