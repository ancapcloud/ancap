"""Exact terminal text travels separately from the legacy provider sentinel."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.api.routers.compute import provider_reply
from app.schemas.compute import ProviderAnswer
from app.services import pc_provider
from scripts import compute_agent


def test_exact_terminal_text_round_trip_agent_schema_router(monkeypatch):
    node, job_id = SimpleNamespace(id=uuid4()), uuid4()
    reply = AsyncMock(return_value=True)
    monkeypatch.setattr(pc_provider, "reply", reply)
    for exact in ("", "shard", "done", " \nЖ🙂\t "):
        monkeypatch.setattr(compute_agent, "shard_run", lambda _job: {
            "text": exact, "activation": None, "token": 1, "done": True,
        })
        client = Mock()
        compute_agent._provider_execute(client, {"id": str(job_id), "kind": "shard"})
        path, = client.post.call_args.args
        assert path == "provider/" + str(job_id)
        payload = client.post.call_args.kwargs["json"]
        assert payload["terminal_text"] == exact
        body = ProviderAnswer.model_validate(payload)
        assert asyncio.run(provider_reply(job_id, body, node)) == {"accepted": True}
        args = reply.call_args.args
        assert args[:2] == (node, job_id)
        assert json.loads(args[2])["terminal_text"] == exact


def test_legacy_and_nonterminal_transport_unchanged(monkeypatch):
    node, job_id = SimpleNamespace(id=uuid4()), uuid4()
    reply = AsyncMock(return_value=True)
    monkeypatch.setattr(pc_provider, "reply", reply)
    for raw in ({"text": " answer "}, {"text": "shard", "activation": "packet"},
                {"text": "shard", "token": 1, "done": False}):
        body = ProviderAnswer.model_validate(raw)
        assert asyncio.run(provider_reply(job_id, body, node)) == {"accepted": True}
        payload = reply.call_args.args[2]
        if "activation" in raw or "token" in raw:
            assert "terminal_text" not in json.loads(payload)
        else:
            assert payload == "answer"
    for result in ({"text": "shard", "activation": "packet", "token": None},
                   {"text": "done", "activation": None, "token": None}):
        monkeypatch.setattr(compute_agent, "shard_run", lambda _job: result)
        client = Mock()
        compute_agent._provider_execute(client, {"id": str(job_id), "kind": "shard"})
        assert "terminal_text" not in client.post.call_args.kwargs["json"]


def test_exact_terminal_field_rejects_nonterminal_or_failed_replies():
    for raw in (
        {"terminal_text": "shard"},
        {"terminal_text": "", "activation": "packet", "token": 1, "done": False},
        {"terminal_text": "x", "failed": True, "token": 1, "done": True},
        {"terminal_text": "x", "token": 1},
        {"terminal_text": 7, "token": 1, "done": True},
        {"terminal_text": "x" * 12001, "token": 1, "done": True},
    ):
        with pytest.raises(ValueError):
            ProviderAnswer.model_validate(raw)
