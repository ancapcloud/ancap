"""Marketplace MCP tools: public catalog, buyer key, quote and paid ask."""
from __future__ import annotations

import asyncio
import hashlib
import json
from decimal import Decimal
from uuid import UUID, uuid4

import httpx

from app.config import get_settings
from app.db.models import AIModelQuote, LedgerEventTypeEnum
from app.db.session import SessionLocal
from app.services import ai_providers as providers
from app.services import ledger
from tests.api.test_ai_providers import ROOT, SECRET, make_offer, register


def _mcp(client, name, args, credential=None):
    headers = {"Authorization": ""}
    if credential:
        headers = {"Authorization": "Bearer " + credential}
    response = client.post(
        "/v1/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _ok(body):
    assert "error" not in body, body
    assert not body["result"].get("isError"), body
    return json.loads(body["result"]["content"][0]["text"])


def test_list_models_is_public_and_quote_requires_buyer_key(client):
    listed = _ok(_mcp(client, "ancap.list_models", {}))
    assert isinstance(listed.get("result"), list)
    denied = _mcp(client, "ancap.quote_model", {"offer_id": str(uuid4())})
    assert denied["error"]["code"] == -32001


def test_ask_model_requires_explicit_charge_confirmation(client):
    buyer = register(client)
    key = client.post("/v1/keys/account", headers=buyer)
    assert key.status_code == 201, key.text
    body = _mcp(
        client,
        "ancap.ask_model",
        {
            "offer_id": str(uuid4()),
            "prompt": "Hello",
            "confirmed_acp": "13.00",
            "confirm_charge": False,
            "confirm_external_review_48h": True,
        },
        key.json()["key"],
    )
    assert body["result"]["isError"] is True
    assert "confirm_charge" in body["result"]["content"][0]["text"]


def test_buyer_account_key_quotes_and_buys_seller_model(client, monkeypatch):
    owner, _, listing = make_offer(client, SECRET)
    buyer = register(client)
    issued = client.post("/v1/keys/account", headers=buyer)
    assert issued.status_code == 201, issued.text
    buyer_key = issued.json()["key"]
    assert SECRET not in issued.text

    async def passed(*args):
        return True

    async def invoke(self, url, *, headers, json):
        assert url == "https://api.anthropic.com/v1/messages"
        assert headers["x-api-key"] == SECRET
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "role": "assistant",
                "content": [{"type": "text", "text": "Private answer"}],
                "stop_reason": "end_turn",
            },
        )

    monkeypatch.setattr(providers, "probe", passed)
    monkeypatch.setattr(httpx.AsyncClient, "post", invoke)
    settings = get_settings()
    monkeypatch.setattr(settings, "ff_ai_paid_calls", True)
    published = client.post(
        f"{ROOT}/{listing}/checks",
        headers=owner,
        json={"confirm_provider_call": True, "publish_on_success": True},
    )
    assert published.status_code == 200, published.text
    granted = client.post(f"{ROOT}/{listing}/consent", headers=owner, json={"allow_one_call": True})
    assert granted.status_code == 200, granted.text

    catalog = _ok(_mcp(client, "ancap.list_models", {"limit": 100}))["result"]
    offer = next(row for row in catalog if row["id"] == listing)
    assert offer["paid_available"] is True
    assert SECRET not in json.dumps(catalog)

    quote = _ok(_mcp(client, "ancap.quote_model", {"offer_id": listing}, buyer_key))
    assert quote["status"] == "current"
    amount = str(quote["estimate"]["charge_acp"])

    async def fund():
        async with SessionLocal.begin() as session:
            row = await session.get(AIModelQuote, quote["id"])
            account = await ledger.get_or_create_account(session, "user", UUID(str(row.buyer_id)))
            await ledger.append_event(
                session,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(amount),
                dst_account_id=account.id,
            )

    asyncio.run(fund())
    order = _ok(
        _mcp(
            client,
            "ancap.ask_model",
            {
                "offer_id": listing,
                "quote_id": quote["id"],
                "prompt": "Private prompt",
                "confirmed_acp": amount,
                "confirm_charge": True,
                "confirm_external_review_48h": True,
            },
            buyer_key,
        )
    )
    assert order["answer"] == "Private answer"
    orders = _ok(_mcp(client, "ancap.list_orders", {}, buyer_key))["result"]
    assert any(row["quote_id"] == quote["id"] for row in orders)
    loaded = _ok(_mcp(client, "ancap.get_order", {"quote_id": quote["id"]}, buyer_key))
    assert loaded["quote_id"] == quote["id"]
    assert loaded["answer"] == "Private answer"
    assert loaded["answer_sha256"] == hashlib.sha256(b"Private answer").hexdigest()
    assert loaded["step_receipts"] == []
    assert SECRET not in json.dumps(loaded)
    assert SECRET not in json.dumps(order)
