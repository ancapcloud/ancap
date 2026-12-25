"""Ask ANCAP marketplace answers, guest caps, and platform-paid rewards."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select, text

from app.config import get_settings
from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import AIProviderListing, LedgerEvent, LedgerEventTypeEnum, WorkflowConnection
from app.db.session import SessionLocal
from app.services import ai_providers as providers
from app.services.home_chat import HomeChatResult
from app.services.home_chat_marketplace import (
    MarketplaceChatAnswer,
    marketplace_reward_acp,
    pack_marketplace_prompt,
)
from app.services.ledger import append_event, balance_for_account, get_or_create_account
from app.services.rate_limit import clear_rate_limit_state

GUEST = {"Authorization": ""}
PAYLOAD = {"messages": [{"role": "user", "content": "What is ANCAP?"}], "lang": "en"}
GUEST_COOKIE = "ancap_guest_chat"


def _headers(ip: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {**GUEST, "X-Forwarded-For": ip}
    if extra:
        headers.update(extra)
    return headers


def _clear_guest_cookie(client) -> None:
    client.cookies.delete(GUEST_COOKIE)


async def _fake_fallback(**kwargs: object) -> HomeChatResult:
    return HomeChatResult(reply="Fallback answer", model="google/gemma-3-12b-it:free", label="Gemma 3 12B")


async def _no_marketplace(*args: object, **kwargs: object):
    return None


@pytest.fixture
def fallback_chat(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", False)
    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", _fake_fallback)
    monkeypatch.setattr("app.api.routers.home_chat.answer_with_marketplace", _no_marketplace)
    yield
    _clear_guest_cookie(client)
    clear_rate_limit_state()


def _register(client, prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid4().hex}@test.com"
    password = "test-pass-12345"
    created = client.post(
        "/v1/auth/users",
        headers=GUEST,
        json={"email": email, "password": password, "display_name": prefix},
    )
    assert created.status_code == 201, created.text
    login = client.post("/v1/auth/login", headers=GUEST, json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"], "email": email}


def test_guest_gets_five_answers_then_must_sign_in(client, fallback_chat, monkeypatch):
    monkeypatch.setattr(get_settings(), "home_chat_guest_limit", 5)
    ip = f"guest-{uuid4().hex}"
    for index in range(5):
        response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
        assert response.status_code == 200, response.text
        assert response.json()["reply"] == "Fallback answer"
        assert response.json()["provider"] == "openrouter"
    sixth = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    assert sixth.status_code == 403
    detail = sixth.json()["detail"]
    assert detail["code"] == "SIGN_IN_REQUIRED"
    assert "Sign in" in detail["message"]
    assert "5" in detail["message"]


def test_signed_in_user_can_answer_past_guest_cap(client, fallback_chat, monkeypatch):
    monkeypatch.setattr(get_settings(), "home_chat_signed_in_daily_limit", 8)
    user = _register(client, "chat-user")
    ip = f"user-{uuid4().hex}"
    headers = _headers(ip, {"Authorization": user["Authorization"]})
    for _ in range(6):
        response = client.post("/v1/home-chat/messages", headers=headers, json=PAYLOAD)
        assert response.status_code == 200, response.text
    monkeypatch.setattr(get_settings(), "home_chat_signed_in_daily_limit", 6)
    blocked = client.post("/v1/home-chat/messages", headers=headers, json=PAYLOAD)
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "SIGNED_IN_LIMIT"


def test_fallback_does_not_pay_marketplace_reward(client, fallback_chat):
    async def reward_count() -> int:
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(LedgerEvent).where(LedgerEvent.metadata_["type"].astext == "home_chat_marketplace_reward")
                )
            ).scalars().all()
            return len(rows)

    before = asyncio.run(reward_count())
    ip = f"fallback-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    assert response.status_code == 200, response.text
    assert response.json()["provider"] == "openrouter"
    assert asyncio.run(reward_count()) == before


def test_marketplace_reward_is_paid_by_platform_not_visitor(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")

    seller = _register(client, "chat-seller")
    connection = client.post(
        "/v1/workflow-ops/connections",
        headers={"Authorization": seller["Authorization"]},
        json={
            "name": "Chat seller model",
            "kind": "anthropic",
            "secret": "test-only-provider-credential",
            "config": {"model": "qwen2.5:3b"},
        },
    )
    assert connection.status_code == 201, connection.text
    listing = client.post(
        "/v1/ai-providers",
        headers={"Authorization": seller["Authorization"]},
        json={"connection_id": connection.json()["id"], "price_eur": "0.01"},
    )
    assert listing.status_code == 201, listing.text
    listing_id = listing.json()["id"]

    async def publish_and_fund():
        async with SessionLocal.begin() as session:
            row = await session.get(AIProviderListing, listing_id)
            conn = await session.get(WorkflowConnection, row.connection_id)
            row.status = "published"
            row.checked_at = providers.now()
            row.paid_consent_at = providers.now()
            row.calls_left = 8
            row.model = "qwen2.5:3b"
            row.latency_ms = 1
            conn.config_json = {**(conn.config_json or {}), "model": "qwen2.5:3b"}
            platform = await get_or_create_account(session, "system", PLATFORM_ACCOUNT_OWNER_ID)
            current = (await balance_for_account(session, platform.id, "ACP")).get("ACP") or Decimal("0")
            needed = Decimal("5.00") if current >= Decimal("5.00") else (Decimal("5.00") - current)
            await append_event(
                session,
                LedgerEventTypeEnum.deposit,
                "ACP",
                needed,
                dst_account_id=platform.id,
                metadata={"type": "test_home_chat_fund"},
            )
            seller_acc = await get_or_create_account(session, "user", conn.owner_user_id)
            return str(platform.id), str(seller_acc.id), str(conn.owner_user_id)

    platform_id, seller_account_id, seller_id = asyncio.run(publish_and_fund())
    reward = marketplace_reward_acp("0.01")
    assert reward == Decimal("0.90")

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        assert "ANCAP" in prompt or "user:" in prompt
        return "Marketplace answer about ANCAP."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)

    visitor = _register(client, "chat-visitor")

    async def snapshot():
        async with SessionLocal() as session:
            visitor_row = (
                await session.execute(text("SELECT id FROM users WHERE email = :email"), {"email": visitor["email"]})
            ).first()
            visitor_acc = await get_or_create_account(session, "user", visitor_row[0])
            visitor_before = (await balance_for_account(session, visitor_acc.id, "ACP")).get("ACP") or Decimal("0")
            platform_before = (await balance_for_account(session, platform_id, "ACP")).get("ACP") or Decimal("0")
            seller_before = (await balance_for_account(session, seller_account_id, "ACP")).get("ACP") or Decimal("0")
            await session.commit()
            return str(visitor_acc.id), visitor_before, platform_before, seller_before

    visitor_acc_id, visitor_before, platform_before, seller_before = asyncio.run(snapshot())

    ip = f"market-{uuid4().hex}"
    response = client.post(
        "/v1/home-chat/messages",
        headers=_headers(ip, {"Authorization": visitor["Authorization"]}),
        json=PAYLOAD,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply"] == "Marketplace answer about ANCAP."
    assert body["provider"] == "marketplace"
    assert body["label"] == "qwen2.5:3b"
    assert body["model"] == listing_id

    async def verify():
        async with SessionLocal() as session:
            visitor_after = (await balance_for_account(session, visitor_acc_id, "ACP")).get("ACP") or Decimal("0")
            platform_after = (await balance_for_account(session, platform_id, "ACP")).get("ACP") or Decimal("0")
            seller_after = (await balance_for_account(session, seller_account_id, "ACP")).get("ACP") or Decimal("0")
            events = (
                await session.execute(
                    select(LedgerEvent).where(LedgerEvent.metadata_["type"].astext == "home_chat_marketplace_reward")
                )
            ).scalars().all()
            listing_row = await session.get(AIProviderListing, listing_id)
            listing_row.status = "suspended"
            await session.commit()
            return visitor_after, platform_after, seller_after, events

    visitor_after, platform_after, seller_after, events = asyncio.run(verify())
    assert visitor_after == visitor_before
    assert platform_after == platform_before - reward
    assert seller_after == seller_before + reward
    assert any(
        (event.metadata_ or {}).get("payer") == "ancap.cloud"
        and (event.metadata_ or {}).get("visitor_charged") is False
        and (event.metadata_ or {}).get("seller_id") == seller_id
        for event in events
    )
    clear_rate_limit_state()


def test_guest_cap_also_applies_to_marketplace_answers(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "home_chat_guest_limit", 5)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    listing_id = str(uuid4())

    async def fake_market(*args: object, **kwargs: object) -> MarketplaceChatAnswer:
        return MarketplaceChatAnswer(
            reply="Marketplace guest answer",
            listing_id=listing_id,
            model=listing_id,
            label="qwen2.5:3b",
            seller_id=str(uuid4()),
            reward_acp=Decimal("0.90"),
        )

    async def fake_pay(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr("app.api.routers.home_chat.answer_with_marketplace", fake_market)
    monkeypatch.setattr("app.api.routers.home_chat.pay_marketplace_reward", fake_pay)
    ip = f"market-guest-{uuid4().hex}"
    for _ in range(5):
        response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
        assert response.status_code == 200, response.text
        assert response.json()["provider"] == "marketplace"
    sixth = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    assert sixth.status_code == 403
    assert sixth.json()["detail"]["code"] == "SIGN_IN_REQUIRED"
    clear_rate_limit_state()


def test_marketplace_unavailable_uses_fallback_without_reward(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", _fake_fallback)

    async def unavailable(*args: object, **kwargs: object):
        return None

    monkeypatch.setattr("app.api.routers.home_chat.answer_with_marketplace", unavailable)
    ip = f"fallback-market-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    assert response.status_code == 200, response.text
    assert response.json()["reply"] == "Fallback answer"
    assert response.json()["provider"] == "openrouter"
    clear_rate_limit_state()


def _publish_chat_listing(client, prefix: str) -> str:
    seller = _register(client, prefix)
    connection = client.post(
        "/v1/workflow-ops/connections",
        headers={"Authorization": seller["Authorization"]},
        json={
            "name": "Chat seller model",
            "kind": "anthropic",
            "secret": "test-only-provider-credential",
            "config": {"model": "qwen2.5:3b"},
        },
    )
    assert connection.status_code == 201, connection.text
    listing = client.post(
        "/v1/ai-providers",
        headers={"Authorization": seller["Authorization"]},
        json={"connection_id": connection.json()["id"], "price_eur": "0.01"},
    )
    assert listing.status_code == 201, listing.text
    listing_id = listing.json()["id"]

    async def publish():
        async with SessionLocal.begin() as session:
            row = await session.get(AIProviderListing, listing_id)
            conn = await session.get(WorkflowConnection, row.connection_id)
            row.status = "published"
            row.checked_at = providers.now()
            row.paid_consent_at = providers.now()
            row.calls_left = 8
            row.model = "qwen2.5:3b"
            row.latency_ms = 1
            conn.config_json = {**(conn.config_json or {}), "model": "qwen2.5:3b"}
            platform = await get_or_create_account(session, "system", PLATFORM_ACCOUNT_OWNER_ID)
            current = (await balance_for_account(session, platform.id, "ACP")).get("ACP") or Decimal("0")
            needed = Decimal("5.00") if current >= Decimal("5.00") else (Decimal("5.00") - current)
            await append_event(
                session,
                LedgerEventTypeEnum.deposit,
                "ACP",
                needed,
                dst_account_id=platform.id,
                metadata={"type": "test_home_chat_fund"},
            )

    asyncio.run(publish())
    return listing_id


def _suspend_listing(listing_id: str) -> None:
    async def suspend():
        async with SessionLocal.begin() as session:
            row = await session.get(AIProviderListing, listing_id)
            row.status = "suspended"

    asyncio.run(suspend())


def test_marketplace_tool_json_is_resolved_to_a_visitor_answer(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    listing_id = _publish_chat_listing(client, "chat-lookup")
    calls: list[str] = []

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        calls.append(prompt)
        if len(calls) == 1:
            return '{"tool":"platform_guide"}'
        return "ANCAP lets visitors buy defined workflow outputs."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)
    ip = f"lookup-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    _suspend_listing(listing_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "marketplace"
    assert body["reply"] == "ANCAP lets visitors buy defined workflow outputs."
    assert '{"tool"' not in body["reply"]
    assert len(calls) == 2
    assert "Read-only lookup results" in calls[1]
    clear_rate_limit_state()


def test_marketplace_repeated_tool_json_falls_back_without_reward(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", _fake_fallback)
    listing_id = _publish_chat_listing(client, "chat-tool-fallback")

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        return '{"tool":"search_workflows","query":"short terms"}'

    async def reward_count() -> int:
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(LedgerEvent).where(LedgerEvent.metadata_["type"].astext == "home_chat_marketplace_reward")
                )
            ).scalars().all()
            return len(rows)

    before = asyncio.run(reward_count())
    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)
    ip = f"tool-fallback-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    _suspend_listing(listing_id)
    assert response.status_code == 200, response.text
    assert response.json()["provider"] == "openrouter"
    assert response.json()["reply"] == "Fallback answer"
    assert asyncio.run(reward_count()) == before
    clear_rate_limit_state()


def test_guest_cap_holds_when_the_client_ip_changes(client, fallback_chat, monkeypatch):
    monkeypatch.setattr(get_settings(), "home_chat_guest_limit", 5)
    guest_id = None
    for _ in range(5):
        extra = {"Cookie": f"{GUEST_COOKIE}={guest_id}"} if guest_id else None
        response = client.post(
            "/v1/home-chat/messages",
            headers=_headers(f"rotate-{uuid4().hex}", extra),
            json=PAYLOAD,
        )
        assert response.status_code == 200, response.text
        guest_id = response.cookies.get(GUEST_COOKIE) or guest_id
        assert guest_id
    sixth = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"rotate-{uuid4().hex}", {"Cookie": f"{GUEST_COOKIE}={guest_id}"}),
        json=PAYLOAD,
    )
    assert sixth.status_code == 403, sixth.text
    assert sixth.json()["detail"]["code"] == "SIGN_IN_REQUIRED"


def test_guest_cap_prefers_cloudflare_ip_over_rotating_forwarded_for(client, fallback_chat, monkeypatch):
    monkeypatch.setattr(get_settings(), "home_chat_guest_limit", 5)
    cf_ip = f"cf-{uuid4().hex}"
    for _ in range(5):
        response = client.post(
            "/v1/home-chat/messages",
            headers=_headers(f"xff-{uuid4().hex}", {"CF-Connecting-IP": cf_ip}),
            json=PAYLOAD,
        )
        assert response.status_code == 200, response.text
        _clear_guest_cookie(client)
    sixth = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"xff-{uuid4().hex}", {"CF-Connecting-IP": cf_ip}),
        json=PAYLOAD,
    )
    assert sixth.status_code == 403
    assert sixth.json()["detail"]["code"] == "SIGN_IN_REQUIRED"


def test_guest_can_send_more_than_five_answers_without_signing_in(client, fallback_chat):
    ip = f"guest-1000-{uuid4().hex}"
    for _ in range(6):
        response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
        assert response.status_code == 200, response.text
        assert response.json()["reply"] == "Fallback answer"
    status = client.get("/v1/home-chat/status")
    assert status.status_code == 200
    assert status.json()["guest_limit"] == 1000
    assert status.json()["signed_in_daily_limit"] == 1000
    settings = get_settings()
    assert settings.home_chat_ip_limit >= 1000
    assert settings.home_chat_ip_window_seconds == 86400
    assert settings.home_chat_global_limit == 0


def test_guest_quota_resets_each_utc_day():
    from app.services.home_chat_quota import guest_window, quota_subjects

    subjects = quota_subjects(user_id=None, ip="203.0.113.9", guest_id="guest-cookie")
    assert {window for _, _, window, _ in subjects} == {guest_window()}
    assert all(limit == 1000 for *_, limit in subjects)


def test_signed_in_user_is_not_blocked_by_guest_cookie_cap(client, fallback_chat):
    for _ in range(5):
        response = client.post(
            "/v1/home-chat/messages",
            headers=_headers(f"prelogin-{uuid4().hex}"),
            json=PAYLOAD,
        )
        assert response.status_code == 200, response.text
    user = _register(client, "chat-after-guest")
    signed = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"signed-{uuid4().hex}", {"Authorization": user["Authorization"]}),
        json=PAYLOAD,
    )
    assert signed.status_code == 200, signed.text
    assert signed.json()["reply"] == "Fallback answer"


def test_marketplace_prompt_asks_local_model_for_a_normal_answer():
    prompt = pack_marketplace_prompt(
        messages=[{"role": "user", "content": "Что такое ANCAP?"}],
        mode="chat",
        lang="ru",
    )
    assert "Reply ONLY with JSON" not in prompt
    assert '{"tool":"platform_guide"}' not in prompt
    assert "Reply with a normal visitor answer only" in prompt
    assert "Read-only catalog notes" in prompt
    assert "/computer-help" in prompt
    assert "/connect-earn" in prompt
    assert "Computer help is free" in prompt
    assert len(prompt) <= 2000


def test_marketplace_prompt_fits_local_worker_limit_for_every_language():
    history = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi, how can I help?"},
        {"role": "user", "content": "What is ANCAP in one short sentence?"},
    ]
    for lang in ("en", "ru", "uk", "de", "zh-Hant"):
        prompt = pack_marketplace_prompt(messages=history, mode="chat", lang=lang)
        assert 0 < len(prompt) <= 2000, (lang, len(prompt), prompt)
        long_prompt = pack_marketplace_prompt(
            messages=[{"role": "user", "content": "x" * 1800}],
            mode="chat",
            lang=lang,
        )
        assert 0 < len(long_prompt) <= 2000, (lang, len(long_prompt))


def test_marketplace_normal_answer_uses_one_model_call(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    listing_id = _publish_chat_listing(client, "chat-normal-answer")
    calls: list[str] = []

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        calls.append(prompt)
        return "ANCAP is a marketplace for defined workflow outputs."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)
    ip = f"normal-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    _suspend_listing(listing_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "marketplace"
    assert body["reply"] == "ANCAP is a marketplace for defined workflow outputs."
    assert len(calls) == 1
    assert "Reply ONLY with JSON" not in calls[0]
    clear_rate_limit_state()


def test_slow_marketplace_invoke_falls_back(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", _fake_fallback)
    monkeypatch.setattr("app.services.home_chat_marketplace.MARKETPLACE_INVOKE_TIMEOUT_SECONDS", 0.05)
    listing_id = _publish_chat_listing(client, "chat-slow-invoke")

    async def slow_invoke(secret, model, prompt, *, kind="anthropic"):
        await asyncio.sleep(1)
        return "ANCAP marketplace answer that arrived too late."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", slow_invoke)
    ip = f"slow-{uuid4().hex}"
    response = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    _suspend_listing(listing_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "openrouter"
    assert body["reply"] == "Fallback answer"
    clear_rate_limit_state()


def test_follow_up_after_local_guide_is_accepted(client, fallback_chat, monkeypatch):
    async def guide_fallback(**kwargs: object) -> HomeChatResult:
        return HomeChatResult(
            reply="Live chat models are busy, so here is the on-site guide.",
            model="ancap/guide",
            label="ANCAP guide",
        )

    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", guide_fallback)
    ip = f"guide-{uuid4().hex}"
    first = client.post("/v1/home-chat/messages", headers=_headers(ip), json=PAYLOAD)
    assert first.status_code == 200, first.text
    assert first.json()["model"] == "ancap/guide"
    second = client.post(
        "/v1/home-chat/messages",
        headers=_headers(ip),
        json={
            "messages": [
                {"role": "user", "content": "What is ANCAP?"},
                {"role": "assistant", "content": first.json()["reply"]},
                {"role": "user", "content": "How do I start?"},
            ],
            "lang": "en",
            "session_model": "ancap/guide",
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["reply"]


def test_site_wide_daily_cap_does_not_block_marketplace(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "home_chat_global_limit", 1)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    listing_id = _publish_chat_listing(client, "chat-global-cap-market")

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        return "Marketplace answer after the site-wide cap."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)
    first = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"global-market-a-{uuid4().hex}"),
        json=PAYLOAD,
    )
    second = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"global-market-b-{uuid4().hex}"),
        json=PAYLOAD,
    )
    _suspend_listing(listing_id)
    assert first.status_code == 200, first.text
    assert first.json()["provider"] == "marketplace"
    assert second.status_code == 200, second.text
    assert second.json()["provider"] == "marketplace"
    assert second.json()["reply"] == "Marketplace answer after the site-wide cap."
    clear_rate_limit_state()


def test_site_wide_daily_cap_returns_local_guide_without_openrouter(client, fallback_chat, monkeypatch):
    monkeypatch.setattr(get_settings(), "home_chat_global_limit", 1)
    called = {"fallback": 0}

    async def counting_fallback(**kwargs: object) -> HomeChatResult:
        called["fallback"] += 1
        return HomeChatResult(reply="Fallback answer", model="google/gemma-3-12b-it:free", label="Gemma 3 12B")

    monkeypatch.setattr("app.api.routers.home_chat.complete_home_chat", counting_fallback)
    first = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"global-guide-a-{uuid4().hex}"),
        json=PAYLOAD,
    )
    second = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"global-guide-b-{uuid4().hex}"),
        json={**PAYLOAD, "lang": "ru"},
    )
    assert first.status_code == 200, first.text
    assert first.json()["reply"] == "Fallback answer"
    assert called["fallback"] == 1
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["model"] == "ancap/guide"
    assert "Живые модели чата сейчас заняты" in body["reply"]
    assert called["fallback"] == 1
    clear_rate_limit_state()


def test_marketplace_reroutes_to_another_listing_after_failure(client, monkeypatch):
    clear_rate_limit_state()
    _clear_guest_cookie(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    first = _publish_chat_listing(client, "chat-fail-first")
    second = _publish_chat_listing(client, "chat-ok-second")

    async def lower_second_latency():
        async with SessionLocal.begin() as session:
            row = await session.get(AIProviderListing, second)
            row.latency_ms = 50
            first_row = await session.get(AIProviderListing, first)
            first_row.latency_ms = 1

    asyncio.run(lower_second_latency())
    calls: list[str] = []

    async def fake_invoke(secret, model, prompt, *, kind="anthropic"):
        calls.append(model)
        if len(calls) == 1:
            return ""
        return "Second joined listing answered."

    monkeypatch.setattr("app.services.home_chat_marketplace.invoke", fake_invoke)
    response = client.post(
        "/v1/home-chat/messages",
        headers=_headers(f"reroute-{uuid4().hex}"),
        json=PAYLOAD,
    )
    _suspend_listing(first)
    _suspend_listing(second)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "marketplace"
    assert body["reply"] == "Second joined listing answered."
    assert len(calls) == 2
    clear_rate_limit_state()


@pytest.mark.asyncio
async def test_local_listing_needs_a_live_matching_consented_node(monkeypatch):
    from types import SimpleNamespace

    from app.services.home_chat_marketplace import _local_listing_can_answer

    listing = SimpleNamespace(model="qwen2.5:1.5b")
    hosted = SimpleNamespace(kind="anthropic", config_json={})
    assert await _local_listing_can_answer(None, listing, hosted) is True

    local = SimpleNamespace(
        kind="pc_qwen",
        config_json={"node": "node-1", "model": "qwen2.5:1.5b"},
        owner_user_id="owner-1",
    )

    class Session:
        async def get(self, model, key):
            return SimpleNamespace(
                id=key,
                owner_id="owner-1",
                enabled=True,
                paused=False,
                seen_at=providers.now(),
                metrics={
                    "qwen": True,
                    "qwen_cpu": False,
                    "cpu_percent": 12,
                    "ram_total_mb": 8192,
                    "ram_used_mb": 512,
                },
                ceiling_ram_spare_mb=128,
                routing_load=0,
            )

        async def scalars(self, _query):
            class Rows:
                def all(self):
                    return []

                def __iter__(self):
                    return iter(())

            return Rows()

    async def consented(_session):
        return {"owner-1"}

    async def may_take(_session, _node):
        return True

    async def no_pool(*_args, **_kwargs):
        return False

    monkeypatch.setattr("app.services.home_chat_marketplace.accepted_owner_ids", consented)
    monkeypatch.setattr("app.services.home_chat_marketplace.may_take_optional", may_take)
    monkeypatch.setattr("app.services.home_chat_marketplace.accepts_new_jobs", lambda _node: True)
    monkeypatch.setattr("app.services.compute_model_pool.can_run", no_pool)
    assert await _local_listing_can_answer(Session(), listing, local) is False

    listing_ok = SimpleNamespace(model="qwen2.5:3b")
    local_ok = SimpleNamespace(
        kind="pc_qwen",
        config_json={"node": "node-1", "model": "qwen2.5:3b"},
        owner_user_id="owner-1",
    )
    assert await _local_listing_can_answer(Session(), listing_ok, local_ok) is True


@pytest.mark.asyncio
async def test_underpowered_listing_node_uses_consented_pool(monkeypatch):
    from types import SimpleNamespace

    from app.services.home_chat_marketplace import _local_listing_can_answer

    listing = SimpleNamespace(model="qwen2.5:3b")
    local = SimpleNamespace(
        kind="pc_qwen",
        config_json={"node": "node-1", "model": "qwen2.5:3b"},
        owner_user_id="owner-1",
    )

    class Session:
        async def get(self, model, key):
            return SimpleNamespace(
                id=key,
                owner_id="owner-1",
                enabled=True,
                paused=False,
                seen_at=providers.now(),
                metrics={
                    "qwen": True,
                    "cpu_percent": 12,
                    "ram_total_mb": 2048,
                    "ram_used_mb": 256,
                },
                ceiling_ram_spare_mb=128,
            )

    async def consented(_session):
        return {"owner-1"}

    async def pooled(_session, model, optional=True):
        assert model == "qwen2.5:3b"
        return True

    monkeypatch.setattr("app.services.home_chat_marketplace.accepted_owner_ids", consented)
    async def may_take(_session, _node):
        return True

    monkeypatch.setattr("app.services.home_chat_marketplace.may_take_optional", may_take)
    monkeypatch.setattr("app.services.home_chat_marketplace.accepts_new_jobs", lambda _node: True)
    monkeypatch.setattr("app.services.compute_model_pool.can_run", pooled)
    assert await _local_listing_can_answer(Session(), listing, local) is True
