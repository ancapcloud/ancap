import pytest

from app.services.agency_reports import REPORTS, complete_report


def result_for(slug):
    return {
        "status": "completed",
        "workflow_slug": slug,
        "deliverable": {
            key: f"{key}: проверяем результат.\n\t📝 次の確認"
            for key in REPORTS[slug][2]
        },
    }


@pytest.mark.parametrize("slug", list(REPORTS))
def test_exact_multilingual_report_is_valid(slug):
    assert complete_report(slug, result_for(slug))


@pytest.mark.parametrize("slug", list(REPORTS))
@pytest.mark.parametrize("extra", ["Unrequested text", {"unrequested": ["nested"]}, None])
def test_extra_sections_are_not_deliverable(slug, extra):
    result = result_for(slug)
    result["deliverable"]["extra"] = extra
    assert not complete_report(slug, result)


@pytest.mark.parametrize("bad", [
    None, [], {}, 123, True, "", " " * 20, "too short",
    "Substantive text\x00 with NUL",
    "Substantive text\x01 control",
    "Substantive text\ud800 surrogate",
    "x" * 12001,
])
def test_invalid_section_is_not_deliverable(bad):
    slug = "agency-cart-review"
    result = result_for(slug)
    result["deliverable"]["risks"] = bad
    assert not complete_report(slug, result)


def test_missing_duplicate_or_wrong_status_not_deliverable():
    slug = "agency-lead-review"
    result = result_for(slug)
    del result["deliverable"]["draft"]
    assert not complete_report(slug, result)
    result = result_for(slug)
    result["deliverable"]["unknowns"] = " " + result["deliverable"]["ranking"] + " "
    assert not complete_report(slug, result)
    for field, value in [("status", "failed"), ("workflow_slug", "agency-cart-review"), ("degraded_run", True)]:
        result = result_for(slug)
        result[field] = value
        assert not complete_report(slug, result)


def test_report_parser_preserves_exact_sections_but_not_provider_receipt_metadata():
    import json
    from app.services.agency_reports import parse_report_result

    slug = "agency-cart-review"
    original = result_for(slug)
    original["execution_summary"] = {"mode": "verified_outside", "sections_generated": 999}
    original["llm_usage"] = {"provider": "untrusted"}
    original["template_title"] = "Pretended official audit"
    payload = parse_report_result(slug, "```json\n" + json.dumps(original) + "\n```")
    assert complete_report(slug, payload)
    assert payload["deliverable"] == original["deliverable"]
    assert payload["execution_summary"] == {
        "mode": "llm_generated", "artifact_kind": "model_generated_report", "sections_generated": 3,
    }
    assert set(payload) == {"status", "workflow_slug", "deliverable", "execution_summary"}


def test_report_parser_rejects_ambiguous_malformed_or_oversized_json():
    import json
    from app.services.agency_reports import parse_report_result

    slug = "agency-cart-review"
    good = json.dumps(result_for(slug))
    for raw in [
        good.replace('"findings":', '"findings":"Duplicate findings", "findings":'),
        good.replace('"status":', '"status":"failed", "status":'),
        good[:-1] + ', "metadata": NaN}',
        good + " trailing text",
        "not JSON",
        " " * 65536 + good,
        "[" * 2000 + "]" * 2000,
        "\ud800",
    ]:
        parsed = parse_report_result(slug, raw)
        assert parsed == {"status": "failed", "reason": "invalid_report_result"}
        assert not complete_report(slug, parsed)
