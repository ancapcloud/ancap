from app.services.compute_internet_models import evaluate
from app.services.compute_learning import GOVERNANCE, _quality
from app.services.compute_models import claim_load, request_load
from types import SimpleNamespace


def test_known_model_passes_without_declared_license():
    result = evaluate("ollama", "qwen2.5:3b")
    assert result["passed"] is True
    assert result["source_ok"] is True
    assert result["license_ok"] is True
    assert result["safety_ok"] is True
    assert result["publisher"] == "Qwen"


def test_unknown_model_needs_allowed_license():
    failed = evaluate("huggingface", "org/custom-model")
    assert failed["passed"] is False
    assert failed["license_ok"] is False
    passed = evaluate("huggingface", "org/custom-model", "Apache-2.0")
    assert passed["passed"] is True
    assert passed["publisher"] == "org"


def test_safety_and_source_failures_are_recorded_as_failed():
    unsafe = evaluate(
        "ollama",
        "qwen2.5:3b",
        flags={"reads_personal_files": True},
    )
    assert unsafe["passed"] is False
    assert unsafe["safety_ok"] is False
    named = evaluate("ollama", "remote-access:latest", "MIT")
    assert named["passed"] is False
    assert named["safety_ok"] is False


def test_claim_requires_passed_checks_and_owner_consent():
    node = SimpleNamespace(benchmark={}, metrics={"models": []})
    waiting = request_load(
        node,
        "ollama",
        "llama3.2:latest",
        status="awaiting_consent",
        checks_passed=True,
        owner_consented=False,
    )
    assert waiting["status"] == "awaiting_consent"
    assert claim_load(node) is None
    node.benchmark["loads"][0]["status"] = "queued"
    node.benchmark["loads"][0]["owner_consented"] = True
    claimed = claim_load(node)
    assert claimed["id"] == waiting["id"]


def test_learning_quality_and_governance_flags():
    assert GOVERNANCE["reads_personal_files"] is False
    assert GOVERNANCE["rewrites_node_agent"] is False
    assert GOVERNANCE["self_propagating_install"] is False
    assert GOVERNANCE["scans_local_network"] is False
    assert GOVERNANCE["talks_only_to_ancap"] is True
    empty = _quality([])
    assert empty["samples"] == 0
    assert empty["score"] is None
