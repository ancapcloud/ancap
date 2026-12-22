import asyncio

import httpx

from app.services.hosted_models import call_hosted, default_model, hosted_complete


def test_default_models_are_provider_specific():
    assert default_model("anthropic") == "claude-sonnet-4-6"
    assert default_model("openai") == "gpt-4o-mini"
    assert default_model("perplexity") == "sonar"
    assert default_model("openai", {"model": "gpt-4.1-mini"}) == "gpt-4.1-mini"


def test_hosted_complete_accepts_provider_stop_shapes():
    assert hosted_complete(
        "anthropic",
        {
            "role": "assistant",
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "ok"}],
        },
    )
    assert hosted_complete(
        "openai",
        {
            "choices": [
                {"finish_reason": "stop", "message": {"content": "ok"}},
            ]
        },
    )
    assert not hosted_complete(
        "perplexity",
        {
            "choices": [
                {"finish_reason": "length", "message": {"content": "ok"}},
            ]
        },
    )


def test_openai_and_perplexity_use_seller_keys(monkeypatch):
    calls = []

    async def post(self, url, *, headers, json):
        calls.append((url, headers.get("authorization"), json["model"]))
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {"finish_reason": "stop", "message": {"content": "pong"}},
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    openai_text, _ = asyncio.run(
        call_hosted("openai", "seller-openai", "gpt-4o-mini", "ping", max_tokens=8, timeout=5)
    )
    pplx_text, _ = asyncio.run(
        call_hosted("perplexity", "seller-pplx", "sonar", "ping", max_tokens=8, timeout=5)
    )
    assert openai_text == "pong" and pplx_text == "pong"
    assert calls == [
        ("https://api.openai.com/v1/chat/completions", "Bearer seller-openai", "gpt-4o-mini"),
        ("https://api.perplexity.ai/chat/completions", "Bearer seller-pplx", "sonar"),
    ]
