import asyncio
import threading
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from scripts import compute_agent, compute_models


def response(data):
    result = Mock()
    result.raise_for_status.return_value.json.return_value = data
    return result


def assignment():
    return {
        "id": str(uuid4()),
        "lease_id": str(uuid4()),
        "kind": "local",
        "source": "ollama",
        "model": "qwen2.5:3b",
        "device": "cpu",
        "text": "splice task",
        "preemptible": True,
    }


@pytest.mark.parametrize("interrupt", [False, True])
def test_agent_interrupts_background_inference(monkeypatch, interrupt):
    cancelled = threading.Event()
    work = assignment()

    async def infer(*args):
        if not interrupt:
            return "answer"
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return "answer"

    monkeypatch.setattr(compute_agent, "infer_async", infer)
    monkeypatch.setattr(compute_agent, "SPLICE_POLL_SECONDS", 0.01)
    client = Mock()
    client.get.return_value = response({"status": "cancelled"})

    result = compute_agent.preemptible_infer(client, work)
    if interrupt:
        assert result == (None, False)
        assert cancelled.is_set()
        client.get.assert_called_with(
            "work/" + work["id"] + "/splice-status", timeout=5
        )
    else:
        assert result == ("answer", True)


def test_agent_takes_customer_work_after_yielding(monkeypatch):
    monkeypatch.setenv("ANCAP_ISOLATED", "1")
    monkeypatch.delenv("ANCAP_SERVER_CPU", raising=False)
    monkeypatch.setattr(compute_agent, "metrics", lambda: {})
    monkeypatch.setattr(compute_agent, "load_model", lambda client: False)
    monkeypatch.setattr(compute_agent, "SPLICE_POLL_SECONDS", 0.01)

    async def infer(source, model, text, device):
        await asyncio.sleep(30)

    monkeypatch.setattr(compute_agent, "infer_async", infer)
    customer = {
        "id": str(uuid4()),
        "lease_id": str(uuid4()),
        "kind": "count",
        "text": "one two",
    }
    works = iter([assignment(), customer])
    submitted = []

    def post(path, **kwargs):
        if path == "work":
            return response(next(works))
        if path.startswith("work/"):
            submitted.append((path, kwargs["json"]))
        return response(None)

    client = Mock()
    client.post.side_effect = post
    client.get.return_value = response({"status": "cancelled"})
    monkeypatch.setattr(compute_agent, "isolated_count", lambda text, kind, **kwargs: {"one": 1})

    compute_agent.tick(client)
    assert submitted == [
        (
            "work/" + customer["id"],
            {"lease_id": customer["lease_id"], "counts": {"one": 1}},
        )
    ]


def test_provider_request_interrupts_background_inference(monkeypatch):
    started = threading.Event()
    cancelled = threading.Event()

    async def infer(*args):
        started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    def execute(client, job):
        assert started.wait(2)
        assert cancelled.wait(2)

    monkeypatch.setattr(compute_agent, "infer_async", infer)
    monkeypatch.setattr(compute_agent, "expire_shard_runs", lambda: None)
    monkeypatch.setattr(compute_agent, "_provider_execute", execute)
    client = Mock()
    client.post.return_value = response({"id": str(uuid4())})
    client.get.return_value = response({"status": "running"})

    result = []
    thread = threading.Thread(
        target=lambda: result.append(
            compute_agent.preemptible_infer(client, assignment())
        )
    )
    thread.start()
    assert started.wait(2)
    compute_agent.provider_tick(client)
    thread.join(3)
    assert not thread.is_alive()
    assert result == [(None, False)]


def test_agent_stops_background_inference_if_status_fails(monkeypatch):
    async def infer(*args):
        await asyncio.sleep(30)

    monkeypatch.setattr(compute_agent, "infer_async", infer)
    monkeypatch.setattr(compute_agent, "SPLICE_POLL_SECONDS", 0.01)
    client = Mock()
    client.get.side_effect = httpx.ConnectError("unavailable")
    assert compute_agent.preemptible_infer(client, assignment()) == (None, False)


@pytest.mark.asyncio
async def test_async_inference_returns_model_answer(monkeypatch):
    original = httpx.AsyncClient

    def handler(request):
        return httpx.Response(
            200, json={"response": "answer", "done_reason": "stop"}
        )

    monkeypatch.setattr(
        compute_models.httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs),
    )
    assert (
        await compute_models.infer_async("ollama", "qwen2.5:3b", "task", "cpu")
        == "answer"
    )
