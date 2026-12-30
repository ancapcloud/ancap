import pytest

from app.services.agency_reports import valid_evidence


@pytest.mark.parametrize("evidence", [
    "  наблюдение\n\t" + "🧪" * 20 + "  ",
    "🧪" * 4000,
    "\u3000" + "字" * 20 + "\u00a0",
    "🧪" * 19 + "字",
])
def test_valid_unicode_evidence(evidence):
    assert valid_evidence({"evidence": evidence})


@pytest.mark.parametrize("evidence", [
    "🧪" * 19, "🧪" * 4001, " " * 4000, " " + "x" * 4000,
    "x" * 19 + "\u3000", "valid observation" + " " * 100,
    "Valid synthetic observation\x00",
    "Valid synthetic observation\x01",
    "Valid synthetic observation\x7f",
    "Valid synthetic observation\u0085",
    "Valid synthetic observation\ud800",
    "Valid synthetic observation\udfff",
    None, [], {},
])
def test_invalid_evidence(evidence):
    assert not valid_evidence({"evidence": evidence})


def test_exact_input_shape():
    assert not valid_evidence({})
    assert not valid_evidence({"evidence": "Valid synthetic observation", "extra": "anything"})
