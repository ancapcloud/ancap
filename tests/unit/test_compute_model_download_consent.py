from unittest.mock import Mock
from uuid import uuid4

import pytest

from scripts import compute_agent, compute_models


@pytest.mark.parametrize("permission", [None, False, "true"])
def test_agent_does_not_download_without_explicit_permission(monkeypatch, permission):
    load = {
        "id": str(uuid4()),
        "source": "ollama",
        "model": "qwen2.5:3b",
        "checks_passed": True,
        "owner_consented": True,
    }
    if permission is not None:
        load["model_download"] = permission
    client = Mock()
    client.post.return_value.raise_for_status.return_value.json.return_value = load
    run = Mock()
    monkeypatch.setattr(compute_models.subprocess, "run", run)
    assert compute_agent.load_model(client) is True
    run.assert_not_called()
    assert client.post.call_args.kwargs["json"]["status"] == "failed"


def test_pull_requires_permission_and_runs_when_allowed(monkeypatch):
    run = Mock()
    monkeypatch.setattr(compute_models.subprocess, "run", run)
    with pytest.raises(ValueError, match="consent"):
        compute_models.pull("ollama", "qwen2.5:3b")
    run.assert_not_called()

    load = {
        "id": str(uuid4()),
        "source": "ollama",
        "model": "qwen2.5:3b",
        "checks_passed": True,
        "owner_consented": True,
        "model_download": True,
    }
    client = Mock()
    client.post.return_value.raise_for_status.return_value.json.return_value = load
    monkeypatch.setattr(compute_agent, "discover", lambda: [{"id": "qwen2.5:3b"}])
    assert compute_agent.load_model(client) is True
    run.assert_called_once()
    assert run.call_args.args[0] == ["ollama", "pull", "qwen2.5:3b"]
    assert client.post.call_args.kwargs["json"]["status"] == "ready"
