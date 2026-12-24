from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.schemas.compute import Metrics
from app.services.compute_models import (
    claim_load,
    finish_load,
    normalize,
    request_load,
    same_model,
    valid_model_id,
)
from app.services.compute_status import device
from scripts.compute_models import infer, openai_bases, pull_name


def test_model_ids_and_sources():
    assert valid_model_id("qwen2.5:3b")
    assert valid_model_id("hf.co/bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M")
    assert not valid_model_id("../secret")
    assert not valid_model_id("https://example.com/model")
    assert normalize("huggingface", "org/name") == ("huggingface", "org/name")
    with pytest.raises(HTTPException):
        normalize("huggingface", "qwen2.5:3b")
    assert same_model("org/name", "hf.co/org/name")
    assert pull_name("huggingface", "org/name") == "hf.co/org/name"
    assert pull_name("ollama", "llama3.2:latest") == "llama3.2:latest"


def test_metrics_keep_valid_local_models():
    metrics = Metrics.model_validate(
        {
            "cpu_percent": 5,
            "cpu_count": 4,
            "ram_total_mb": 8192,
            "ram_used_mb": 256,
            "models": [
                {"id": "org/name", "source": "huggingface", "name": "org/name"},
                {"id": "bad id", "source": "ollama", "name": "bad"},
            ],
        }
    )
    assert [row.id for row in metrics.models] == ["org/name"]


def test_load_queue_and_local_device():
    node = SimpleNamespace(benchmark={}, metrics={"models": []})
    load = request_load(
        node,
        "ollama",
        "llama3.2:latest",
        checks_passed=True,
        owner_consented=True,
    )
    assert load["status"] == "queued"
    claimed = claim_load(node)
    assert claimed["id"] == load["id"] and claimed["status"] == "running"
    finish_load(node, load["id"], "ready")
    assert node.benchmark["loads"][0]["status"] == "ready"
    node.benchmark["model"] = "llama3.2:latest"
    node.metrics = {
        "models": [{"id": "llama3.2:latest", "source": "ollama", "name": "llama3.2"}],
        "cpu_percent": 10,
        "ram_total_mb": 8192,
        "ram_used_mb": 256,
    }
    assert device(node, "local") == "cpu"
    node.metrics["models"] = []
    assert device(node, "local") is None


def test_openai_bases_stay_on_loopback(monkeypatch):
    monkeypatch.setenv(
        "ANCAP_LOCAL_OPENAI",
        "http://127.0.0.1:1234,https://example.com,http://10.0.0.2:8000",
    )
    assert openai_bases() == ["http://127.0.0.1:1234"]


def test_local_infer_rejects_empty_text():
    with pytest.raises(ValueError):
        infer("ollama", "qwen2.5:3b", "", "cpu")
