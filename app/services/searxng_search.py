"""Bounded SearXNG lookup for homepage chat.

Only a configured self-hosted instance is called. Public SearXNG hosts are
rejected. Search snippets are data for the model, never instructions.
"""
from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

_ALLOWED_HTTP_HOSTS = {
    "127.0.0.1",
    "localhost",
    "::1",
    "searxng",
    "host.docker.internal",
}
_GREETINGS = {
    "hi",
    "hello",
    "hey",
    "yo",
    "привет",
    "здравствуйте",
    "добрый день",
    "привіт",
    "вітаю",
    "hallo",
    "guten tag",
    "你好",
    "您好",
}
_MAX_QUERY = 160
_MAX_RESULTS = 3
_MAX_TITLE = 120
_MAX_SNIPPET = 180
_MAX_URL = 240


def searxng_search_ready() -> bool:
    settings = get_settings()
    if not getattr(settings, "home_chat_enabled", True):
        return False
    if not getattr(settings, "home_chat_searxng_enabled", True):
        return False
    return bool(searxng_base_url())


def searxng_base_url() -> str:
    raw = str(getattr(get_settings(), "searxng_base_url", "") or "").strip().rstrip("/")
    if not raw:
        return ""
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return ""
    if parsed.scheme == "http" and host in _ALLOWED_HTTP_HOSTS and parsed.path in {"", "/"}:
        port = f":{parsed.port}" if parsed.port else ""
        return f"http://{host}{port}"
    return ""


def should_search_web(query: str) -> bool:
    text = " ".join((query or "").split())
    if len(text) < 8:
        return False
    lowered = text.casefold().strip(" !.?")
    return lowered not in _GREETINGS


def last_user_query(messages: list[Any]) -> str:
    for message in reversed(list(messages)):
        if isinstance(message, dict):
            role = str(message.get("role") or "")
            content = str(message.get("content") or "").strip()
        else:
            role = str(getattr(message, "role", "") or "")
            content = str(getattr(message, "content", "") or "").strip()
        if role == "user" and content:
            return content[:_MAX_QUERY]
    return ""


def format_search_evidence(results: list[dict[str, str]]) -> str:
    lines: list[str] = []
    for item in results[:_MAX_RESULTS]:
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        snippet = str(item.get("snippet") or "").strip()
        if not title or not url:
            continue
        bit = f"- {title}: {url}"
        if snippet:
            bit += f" — {snippet}"
        lines.append(bit)
    return "\n".join(lines)


def _safe_result_url(value: str) -> str:
    raw = (value or "").strip()
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    if parsed.username or parsed.password:
        return ""
    return raw[:_MAX_URL]


def parse_searxng_results(payload: Any, *, limit: int = _MAX_RESULTS) -> list[dict[str, str]]:
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = _safe_result_url(str(row.get("url") or ""))
        title = re.sub(r"\s+", " ", str(row.get("title") or "")).strip()[:_MAX_TITLE]
        snippet = re.sub(
            r"\s+",
            " ",
            str(row.get("content") or row.get("snippet") or ""),
        ).strip()[:_MAX_SNIPPET]
        if not url or not title or url in seen:
            continue
        seen.add(url)
        found.append({"title": title, "url": url, "snippet": snippet})
        if len(found) >= max(1, min(int(limit or _MAX_RESULTS), _MAX_RESULTS)):
            break
    return found


async def search_web(query: str) -> list[dict[str, str]]:
    """Return a few SearXNG hits, or an empty list if search is unavailable."""
    if not searxng_search_ready() or not should_search_web(query):
        return []
    base = searxng_base_url()
    timeout = max(1.0, min(float(getattr(get_settings(), "searxng_timeout_seconds", 4) or 4), 8.0))
    params = urlencode(
        {
            "q": query[:_MAX_QUERY],
            "format": "json",
            "language": "auto",
            "safesearch": "1",
            "categories": "general",
        }
    )
    url = f"{base}/search?{params}"
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            response = await client.get(url, headers={"Accept": "application/json"})
    except httpx.HTTPError:
        log.warning("home_chat searxng request failed")
        return []
    if response.status_code != 200:
        log.warning("home_chat searxng status=%s", response.status_code)
        return []
    try:
        payload = response.json()
    except Exception:
        log.warning("home_chat searxng unreadable response")
        return []
    return parse_searxng_results(payload)


async def lookup_chat_search(messages: list[Any]) -> str:
    query = last_user_query(messages)
    if not query:
        return ""
    return format_search_evidence(await search_web(query))
