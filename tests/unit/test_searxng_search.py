"""Homepage chat SearXNG bounds and host allowlist."""
from __future__ import annotations

from types import SimpleNamespace

import anyio

from app.services.searxng_search import (
    format_search_evidence,
    parse_searxng_results,
    searxng_base_url,
    search_web,
    should_search_web,
)


def test_searxng_base_url_allows_only_controlled_hosts(monkeypatch):
    monkeypatch.setattr(
        "app.services.searxng_search.get_settings",
        lambda: SimpleNamespace(searxng_base_url="http://searxng:8080"),
    )
    assert searxng_base_url() == "http://searxng:8080"

    monkeypatch.setattr(
        "app.services.searxng_search.get_settings",
        lambda: SimpleNamespace(searxng_base_url="https://searx.example/search"),
    )
    assert searxng_base_url() == ""

    monkeypatch.setattr(
        "app.services.searxng_search.get_settings",
        lambda: SimpleNamespace(searxng_base_url="http://user:pass@127.0.0.1:9080"),
    )
    assert searxng_base_url() == ""


def test_should_search_web_skips_greetings():
    assert should_search_web("hello") is False
    assert should_search_web("What is the weather in Berlin today?") is True


def test_parse_searxng_results_keeps_three_safe_hits():
    payload = {
        "results": [
            {"title": "One", "url": "https://example.com/1", "content": "First"},
            {"title": "Bad", "url": "javascript:alert(1)", "content": "Nope"},
            {"title": "Two", "url": "https://example.com/2", "content": "Second"},
            {"title": "Three", "url": "https://example.com/3", "content": "Third"},
            {"title": "Four", "url": "https://example.com/4", "content": "Fourth"},
        ]
    }
    rows = parse_searxng_results(payload)
    assert [row["url"] for row in rows] == [
        "https://example.com/1",
        "https://example.com/2",
        "https://example.com/3",
    ]
    evidence = format_search_evidence(rows)
    assert evidence.splitlines()[0].startswith("- One:")
    assert rows[0]["url"] == "https://example.com/1"
    assert "javascript:" not in evidence


def test_search_web_returns_empty_when_instance_is_down(monkeypatch):
    monkeypatch.setattr(
        "app.services.searxng_search.get_settings",
        lambda: SimpleNamespace(
            home_chat_enabled=True,
            home_chat_searxng_enabled=True,
            searxng_base_url="http://127.0.0.1:9080",
            searxng_timeout_seconds=1,
        ),
    )

    class BoomClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            raise __import__("httpx").ConnectError("down")

    monkeypatch.setattr("app.services.searxng_search.httpx.AsyncClient", BoomClient)
    assert anyio.run(lambda: search_web("current weather in Berlin")) == []
