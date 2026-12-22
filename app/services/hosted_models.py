"""Seller-owned hosted model APIs. Never fall back to platform provider keys."""

from __future__ import annotations

from typing import Any

import httpx

from app.services.llm import _extract_anthropic_text

HOSTED_KINDS = ("anthropic", "openai", "perplexity")
LISTING_KINDS = HOSTED_KINDS + ("pc_qwen",)
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-6",
    "openai": "gpt-4o-mini",
    "perplexity": "sonar",
    "pc_qwen": "qwen2.5:3b",
}
CHAT_URLS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "perplexity": "https://api.perplexity.ai/chat/completions",
}


def default_model(kind: str, config: dict | None = None) -> str:
    model = (config or {}).get("model")
    if isinstance(model, str) and model.strip():
        return model
    return DEFAULT_MODELS.get(kind, DEFAULT_MODELS["anthropic"])


def _chat_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content.strip() if isinstance(content, str) else ""


def hosted_complete(kind: str, payload: dict[str, Any]) -> bool:
    if kind == "anthropic":
        blocks = payload.get("content")
        return (
            payload.get("stop_reason") == "end_turn"
            and payload.get("role") == "assistant"
            and isinstance(blocks, list)
            and bool(blocks)
            and all(
                isinstance(block, dict)
                and block.get("type") == "text"
                and isinstance(block.get("text"), str)
                for block in blocks
            )
        )
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return False
    message = choices[0].get("message")
    return (
        choices[0].get("finish_reason") == "stop"
        and isinstance(message, dict)
        and isinstance(message.get("content"), str)
    )


async def call_hosted(
    kind: str,
    api_key: str,
    model: str,
    prompt: str,
    *,
    max_tokens: int,
    timeout: int,
) -> tuple[str, dict[str, Any]]:
    if not api_key.strip():
        raise RuntimeError("Seller credential is missing")
    async with httpx.AsyncClient(timeout=timeout) as client:
        if kind == "anthropic":
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            payload = response.json()
            return _extract_anthropic_text(payload), payload
        url = CHAT_URLS.get(kind)
        if not url:
            raise RuntimeError("Unsupported hosted model provider")
        response = await client.post(
            url,
            headers={
                "authorization": f"Bearer {api_key}",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
            },
        )
        response.raise_for_status()
        payload = response.json()
        return _chat_text(payload), payload
