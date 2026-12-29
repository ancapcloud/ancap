import asyncio
from types import SimpleNamespace
import httpx
import pytest
from app.services import home_chat_ancap as service
from app.schemas.home_chat import HomeChatRequest


@pytest.mark.parametrize("actual", [service.MODEL, "other:9b", None])
def test_exact_ancap_only(monkeypatch, actual):
    settings = SimpleNamespace(ollama_base_url="http://localhost:11434", home_chat_enabled=True, home_chat_max_tokens=300)
    monkeypatch.setattr(service, "run_home_lookup", lambda action: {"items": ["catalog-fixture"]} if action == {"tool":"search_workflows", "query":"5+7?"} else {})
    payload = HomeChatRequest(mode="workflows", messages=[{"role":"user", "content":"5+7?"}], session_model=service.MODEL)
    paths = []

    def respond(request):
        paths.append(request.url.path)
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": service.MODEL}] if actual else []})
        assert b"catalog-fixture" in request.content
        assert service.MODEL.encode() in request.content
        return httpx.Response(200, json={"model": actual, "done_reason": "stop", "message": {"content":"12"}})

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond), **kw))
    answer = asyncio.run(service.answer(settings, payload))
    assert paths == (["/api/tags", "/api/chat"] if actual else ["/api/tags"])
    if actual == service.MODEL:
        assert answer and answer.model == service.MODEL and answer.reply == "12"
    else:
        assert answer is None
