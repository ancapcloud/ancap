"""Homepage dialog: automatic OpenRouter free model, key stays server-side."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import anyio
import pytest
from pydantic import ValidationError
from starlette.requests import Request

from app.schemas.home_chat import HomeChatRequest
from app.services.home_chat import (
    HomeChatError,
    HomeChatResult,
    _attempt_timeout_seconds,
    build_messages,
    clear_home_chat_state,
    complete_home_chat,
    free_model_ids,
    pretty_model,
    scrub_model_reply,
)
from app.services.rate_limit import clear_rate_limit_state


def _settings(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "home_chat_enabled": True,
        "openrouter_api_key": "test-key",
        "openrouter_base_url": "https://openrouter.ai/api/v1",
        "openrouter_site_url": "https://ancap.cloud",
        "openrouter_app_name": "ANCAP",
        "home_chat_timeout_seconds": 5,
        "home_chat_max_tokens": 200,
        "home_chat_ip_limit": 2,
        "home_chat_ip_window_seconds": 3600,
        "home_chat_global_limit": 50,
        "home_chat_global_window_seconds": 86400,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _request() -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/home-chat/messages",
        "headers": [(b"x-forwarded-for", b"203.0.113.8")],
        "client": ("203.0.113.8", 1234),
        "query_string": b"",
        "scheme": "http",
        "server": ("test", 80),
    }
    return Request(scope)


def test_pretty_model_and_free_filter():
    assert pretty_model("google/gemma-3-12b-it:free") == "Gemma 3 12B"
    assert pretty_model("meta-llama/llama-3.3-70b-instruct:free") == "Llama 3.3 70B"
    assert pretty_model("qwen/qwen-2.5-7b-instruct:free") == "Qwen 2.5 7B"
    assert pretty_model("openrouter/free") == "Free auto"
    ids = free_model_ids(
        [
            {"id": "openai/gpt-4o", "pricing": {"prompt": "0.01", "completion": "0.03"}},
            {"id": "openrouter/free", "pricing": {"prompt": "0", "completion": "0"}},
            {
                "id": "google/gemma-3-12b-it:free",
                "pricing": {"prompt": "0", "completion": "0", "request": "0"},
                "architecture": {"output_modalities": ["text"]},
            },
            {
                "id": "vendor/picture:free",
                "pricing": {"prompt": "0", "completion": "0"},
                "architecture": {"output_modalities": ["image"]},
            },
            {"id": "qwen/qwen-2.5-7b-instruct:free", "pricing": {"prompt": "0", "completion": "0"}},
        ]
    )
    assert ids[0] == "google/gemma-3-12b-it:free"
    assert "openai/gpt-4o" not in ids
    assert "vendor/picture:free" not in ids
    assert "openrouter/free" not in ids


def test_client_cannot_choose_paid_model():
    with pytest.raises(ValidationError):
        HomeChatRequest.model_validate(
            {"messages": [{"role": "user", "content": "hi"}], "model": "openai/gpt-4o"}
        )
    with pytest.raises(ValidationError):
        HomeChatRequest.model_validate(
            {
                "messages": [{"role": "user", "content": "hi"}],
                "session_model": "openai/gpt-4o",
            }
        )
    pinned = HomeChatRequest.model_validate(
        {
            "messages": [{"role": "user", "content": "hi"}],
            "session_model": "google/gemma-3-12b-it:free",
            "mode": "howto",
        }
    )
    assert pinned.session_model == "google/gemma-3-12b-it:free"
    assert pinned.mode == "howto"
    listing = HomeChatRequest.model_validate(
        {
            "messages": [{"role": "user", "content": "hi"}],
            "session_model": "21965845-e8d9-4dfd-bccb-93d1ff4dea38",
        }
    )
    assert listing.session_model == "21965845-e8d9-4dfd-bccb-93d1ff4dea38"
    guide = HomeChatRequest.model_validate(
        {
            "messages": [{"role": "user", "content": "hi"}],
            "session_model": "ancap/guide",
        }
    )
    assert guide.session_model == "ancap/guide"


def test_build_messages_uses_language_and_hides_secrets():
    wired = build_messages(
        messages=[{"role": "user", "content": "Привет"}],
        mode="howto",
        lang="ru",
    )
    assert wired[0]["role"] == "system"
    assert "Russian" in wired[0]["content"]
    assert "ANCAP" in wired[0]["content"]
    assert "User Safety" in wired[0]["content"]
    assert "Computer help is free" in wired[0]["content"]
    assert "/computer-help" in wired[0]["content"]
    assert "/connect-earn" in wired[0]["content"]
    assert "sk-or-" not in wired[0]["content"]
    assert wired[-1] == {"role": "user", "content": "Привет"}


def test_scrub_model_reply_drops_safety_tags():
    raw = (
        "User Safety: safe\n"
        "User Safety: safe\n"
        "Response Safety: safe\n"
        "Чтобы зарабатывать на ANCAP, опубликуйте workflow и продавайте запуски за ACP."
    )
    cleaned = scrub_model_reply(raw)
    assert "Safety" not in cleaned
    assert "опубликуйте workflow" in cleaned
    assert scrub_model_reply("User Safety: safe\nResponse Safety: safe") == ""
    history = build_messages(
        messages=[
            {"role": "user", "content": "как зарабатывать"},
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "ещё"},
        ],
        mode="earn",
        lang="ru",
    )
    assistant = next(m for m in history if m["role"] == "assistant")
    assert "Safety" not in assistant["content"]


def test_complete_home_chat_scrubs_safety_noise(monkeypatch):
    clear_home_chat_state()

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        assert path == "/chat/completions"
        return 200, {
            "model": "nvidia/nemotron-3-nano:free",
            "choices": [
                {
                    "message": {
                        "content": (
                            "User Safety: safe\n"
                            "Response Safety: safe\n"
                            "Кратко: продавайте запуски workflow за ACP."
                        )
                    }
                }
            ],
        }

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)

    async def _run() -> HomeChatResult:
        return await complete_home_chat(
            messages=[{"role": "user", "content": "как зарабатывать"}],
            lang="ru",
            session_model="nvidia/nemotron-3-nano:free",
        )

    result = anyio.run(_run)
    assert "Safety" not in result.reply
    assert "продавайте запуски" in result.reply
    clear_home_chat_state()


def test_routes_registered():
    from app.main import app

    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/v1/home-chat/messages" in paths
    assert "/v1/home-chat/status" in paths


def test_fallback_skips_paid_models(monkeypatch):
    clear_home_chat_state()
    calls: list[tuple[str, str | None]] = []

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        model = None if json_body is None else json_body.get("model")
        calls.append((path, model if isinstance(model, str) else None))
        if path == "/chat/completions" and model == "openrouter/free":
            return 404, {"error": {"message": "No endpoints found for model"}}
        if path == "/models":
            return 200, {
                "data": [
                    {"id": "openai/gpt-4o", "pricing": {"prompt": "0.01", "completion": "0.02"}},
                    {"id": "google/gemma-3-12b-it:free", "pricing": {"prompt": "0", "completion": "0"}},
                ]
            }
        assert isinstance(model, str) and model.endswith(":free")
        return 200, {"model": model, "choices": [{"message": {"content": "Готово"}}]}

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)

    async def _run() -> HomeChatResult:
        return await complete_home_chat(messages=[{"role": "user", "content": "Привет"}], lang="ru")

    result = anyio.run(_run)
    assert result.reply == "Готово"
    assert result.model.endswith(":free")
    assert result.label == "Gemma 3 12B"
    assert calls[0] == ("/chat/completions", "openrouter/free")
    assert all(model is None or model == "openrouter/free" or model.endswith(":free") for _, model in calls)
    clear_home_chat_state()


def test_session_model_stays_pinned(monkeypatch):
    clear_home_chat_state()
    calls: list[str] = []

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        assert path == "/chat/completions"
        model = str((json_body or {}).get("model") or "")
        calls.append(model)
        return 200, {
            "model": "some-other/alias:free",
            "choices": [{"message": {"content": f"ok:{len(calls)}"}}],
        }

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)

    async def _run() -> None:
        first = await complete_home_chat(
            messages=[{"role": "user", "content": "one"}],
            session_model="google/gemma-3-12b-it:free",
        )
        second = await complete_home_chat(
            messages=[
                {"role": "user", "content": "one"},
                {"role": "assistant", "content": first.reply},
                {"role": "user", "content": "two"},
            ],
            session_model=first.model,
        )
        assert first.model == "google/gemma-3-12b-it:free"
        assert second.model == first.model
        assert calls == ["google/gemma-3-12b-it:free", "google/gemma-3-12b-it:free"]

    anyio.run(_run)
    clear_home_chat_state()


def test_refuses_off_host_base_url(monkeypatch):
    class Boom:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("network")

    monkeypatch.setattr("app.services.home_chat.httpx.AsyncClient", Boom)
    monkeypatch.setattr(
        "app.services.home_chat.get_settings",
        lambda: _settings(openrouter_base_url="http://169.254.169.254/latest"),
    )

    async def _run() -> None:
        with pytest.raises(HomeChatError) as caught:
            await complete_home_chat(messages=[{"role": "user", "content": "hi"}])
        assert caught.value.code == "NOT_CONFIGURED"

    anyio.run(_run)


def test_computer_help_question_is_answered_from_site_facts(client, monkeypatch):
    from app.config import get_settings

    clear_rate_limit_state()
    client.cookies.delete("ancap_guest_chat")
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")

    async def boom_marketplace(*args: object, **kwargs: object):
        raise AssertionError("marketplace should not answer a computer-help fact question")

    async def boom_complete(**kwargs: object):
        raise AssertionError("openrouter should not answer a computer-help fact question")

    monkeypatch.setattr("app.api.routers.home_chat.answer_with_marketplace", boom_marketplace)
    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", boom_complete)
    response = client.post(
        "/v1/home-chat/messages",
        headers={"Authorization": "", "X-Forwarded-For": f"help-{uuid4().hex}"},
        json={"messages": [{"role": "user", "content": "Is computer help free?"}], "lang": "en"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "Computer help is free" in body["reply"]
    assert "/computer-help" in body["reply"]
    assert "/connect-earn" in body["reply"]
    assert body["model"] == "ancap/guide"
    clear_rate_limit_state()


def test_missing_fallback_is_503_when_marketplace_unavailable(client, monkeypatch):
    from app.config import get_settings

    clear_rate_limit_state()
    client.cookies.delete("ancap_guest_chat")
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", False)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "")
    response = client.post(
        "/v1/home-chat/messages",
        headers={"Authorization": "", "X-Forwarded-For": f"missing-{uuid4().hex}"},
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "NOT_CONFIGURED"
    clear_rate_limit_state()


def test_rate_limit_and_automatic_reply(client, monkeypatch):
    from app.config import get_settings
    from app.services.home_chat import HomeChatResult

    clear_rate_limit_state()
    client.cookies.delete("ancap_guest_chat")
    monkeypatch.setattr(get_settings(), "home_chat_ip_limit", 2)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", False)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")

    async def fake_complete(**kwargs: object) -> HomeChatResult:
        assert "model" not in kwargs
        return HomeChatResult(reply="ok", model="google/gemma-3-12b-it:free", label="Gemma 3 12B")

    async def no_marketplace(*args: object, **kwargs: object):
        return None

    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", fake_complete)
    monkeypatch.setattr("app.api.routers.home_chat.answer_with_marketplace", no_marketplace)
    headers = {"Authorization": "", "X-Forwarded-For": f"limit-{uuid4().hex}"}
    payload = {"messages": [{"role": "user", "content": "hi"}], "mode": "earn"}
    first = client.post("/v1/home-chat/messages", headers=headers, json=payload)
    assert first.status_code == 200
    assert first.json()["selection"] == "automatic"
    assert first.json()["model"].endswith(":free")
    assert client.post("/v1/home-chat/messages", headers=headers, json=payload).status_code == 200
    limited = client.post("/v1/home-chat/messages", headers=headers, json=payload)
    assert limited.status_code == 429
    clear_rate_limit_state()


def test_pinned_failure_reports_successful_fallback(monkeypatch):
    clear_home_chat_state()
    async def fake_request(method, path, json_body=None):
        if path == '/models':
            return 200, {'data': [{'id': 'vendor/new:free'}]}
        if json_body['model'] == 'vendor/old:free':
            return 503, {}
        return 200, {'choices': [{'message': {'content': 'Answer'}}]}
    monkeypatch.setattr('app.services.home_chat.get_settings', _settings)
    monkeypatch.setattr('app.services.home_chat._openrouter_request', fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{'role':'user','content':'hi'}], session_model='vendor/old:free'))
    assert result.model == 'vendor/new:free'
    clear_home_chat_state()


def test_unknown_router_identity_is_not_fabricated(monkeypatch):
    clear_home_chat_state()
    async def fake_request(method, path, json_body=None):
        assert path == '/chat/completions'
        return 200, {'choices': [{'message': {'content': 'Answer'}}]}
    monkeypatch.setattr('app.services.home_chat.get_settings', _settings)
    monkeypatch.setattr('app.services.home_chat._openrouter_request', fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{'role':'user','content':'hi'}]))
    assert result.model == 'openrouter/free'
    assert result.label == 'Free auto'


def test_lookup_then_final_answer(monkeypatch):
    clear_home_chat_state()
    calls = []
    async def fake_request(method, path, json_body=None):
        calls.append(json_body)
        text = '{"tool":"platform_guide"}' if len(calls) == 1 else 'Choose a workflow at /ai/workflows.'
        return 200, {'model':'vendor/a:free', 'choices':[{'message':{'content':text}}]}
    monkeypatch.setattr('app.services.home_chat.get_settings', _settings)
    monkeypatch.setattr('app.services.home_chat._openrouter_request', fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{'role':'user','content':'How?'}]))
    assert result.reply == 'Choose a workflow at /ai/workflows.'
    assert len(calls) == 2
    assert 'checkout' not in result.reply
    assert 'result and receipt' in calls[1]['messages'][-1]['content']


def test_lookup_allowlist_and_catalog(monkeypatch):
    from app.services.home_chat import run_home_lookup, _message_text
    for action in ({'tool':'shell'}, {'tool':'platform_guide','url':'http://evil'}, {'tool':'search_workflows','query':[]}):
        with pytest.raises(HomeChatError):
            run_home_lookup(action)
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), 'external_token_racp_only', True)
    result = run_home_lookup({'tool':'search_workflows','query':''})
    assert 0 < len(result['items']) <= 5
    assert all(item['currency'] == 'EUR' and item['url'].startswith('/ai/run/') for item in result['items'])
    assert _message_text({'choices': {'bad': True}}) == ''
    assert _message_text({'choices': [{'message': 'bad'}]}) == ''
    from app.services.home_chat import site_fact_reply
    guide = run_home_lookup({'tool': 'platform_guide'})
    assert guide['computer_help'].startswith('Free')
    assert '/computer-help' in guide['computer_help']
    assert '/connect-earn' in guide['connect_earn']
    fact = site_fact_reply(messages=[{'role': 'user', 'content': 'Is computer help free?'}], lang='en')
    assert fact is not None
    assert 'Computer help is free' in fact.reply
    assert '/computer-help' in fact.reply
    assert '/connect-earn' in fact.reply
    assert site_fact_reply(messages=[{'role': 'user', 'content': 'What is ANCAP?'}], lang='en') is None


def test_repeated_lookup_is_bounded(monkeypatch):
    calls = []
    async def fake_request(method, path, json_body=None):
        calls.append(path)
        return 200, {'choices':[{'message':{'content':'{"tool":"platform_guide"}'}}]}
    monkeypatch.setattr('app.services.home_chat.get_settings', _settings)
    monkeypatch.setattr('app.services.home_chat._openrouter_request', fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{'role':'user','content':'hi'}], lang='en'))
    assert result.model == 'ancap/guide'
    assert '/ai/workflows' in result.reply
    assert len(calls) == 2


def test_total_deadline(monkeypatch):
    async def fake_request(*args, **kwargs):
        await anyio.sleep(1)
        raise AssertionError('deadline did not cancel request')
    monkeypatch.setattr('app.services.home_chat.get_settings', lambda: _settings(home_chat_timeout_seconds=0.01))
    monkeypatch.setattr('app.services.home_chat._openrouter_request', fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{'role':'user','content':'hi'}], lang='ru'))
    assert result.model == 'ancap/guide'
    assert 'workflow' in result.reply.lower() or 'каталог' in result.reply.lower()


def test_json_answer_without_tool_is_shown(monkeypatch):
    clear_home_chat_state()

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        return 200, {"model": "google/gemma-3-12b-it:free", "choices": [{"message": {"content": '{"answer":"ANCAP sells workflow results."}'}}]}

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{"role": "user", "content": "hi"}]))
    assert result.reply == "ANCAP sells workflow results."
    clear_home_chat_state()


def test_malformed_json_reply_is_kept(monkeypatch):
    clear_home_chat_state()

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        return 200, {"model": "google/gemma-3-12b-it:free", "choices": [{"message": {"content": "{not-json but still an answer"}}]}

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{"role": "user", "content": "hi"}]))
    assert "still an answer" in result.reply
    clear_home_chat_state()


def test_upstream_rate_limit_uses_local_guide(monkeypatch):
    clear_home_chat_state()

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        if path == "/models":
            return 200, {"data": []}
        return 429, {"error": {"message": "rate limited"}}

    monkeypatch.setattr("app.services.home_chat.get_settings", _settings)
    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)
    result = anyio.run(lambda: complete_home_chat(messages=[{"role": "user", "content": "What is ANCAP?"}], lang="en"))
    assert result.model == "ancap/guide"
    assert result.label == "ANCAP guide"
    assert "/ai/workflows" in result.reply
    assert "/computer-help" in result.reply
    clear_home_chat_state()


def test_attempt_timeout_allows_a_slow_free_reply(monkeypatch):
    monkeypatch.setattr("app.services.home_chat.get_settings", lambda: _settings(home_chat_timeout_seconds=40))
    assert _attempt_timeout_seconds() > 8
    assert _attempt_timeout_seconds(40) >= 12
    clear_home_chat_state()

    async def fake_request(method: str, path: str, json_body: dict | None = None):
        await anyio.sleep(0.05)
        return 200, {
            "model": "google/gemma-3-12b-it:free",
            "choices": [{"message": {"content": "ANCAP sells defined workflow results."}}],
        }

    monkeypatch.setattr("app.services.home_chat._openrouter_request", fake_request)
    result = anyio.run(
        lambda: complete_home_chat(
            messages=[{"role": "user", "content": "What is ANCAP?"}],
            timeout_seconds=1,
        )
    )
    assert result.model != "ancap/guide"
    assert "workflow" in result.reply.lower()
    clear_home_chat_state()


def test_ancap_intro_uses_local_guide():
    from app.services.home_chat import site_fact_reply

    for question in ("Как работает ANCAP?", "Объясни простыми словами, как работает ANCAP: покупка и продажа готовых AI workflow за ACP."):
        result = site_fact_reply(messages=[{"role": "user", "content": question}], lang="ru")
        assert result and result.model == "ancap/guide"
        assert "/ai/workflows" in result.reply and "евро" in result.reply
    assert site_fact_reply(messages=[{"role": "user", "content": "Как работает ANCAP с API?"}], lang="ru") is None
