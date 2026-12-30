import hashlib
from datetime import timedelta
from uuid import uuid4

import pytest

from app.services import ai_providers as providers
from tests.compute_consent import grant_node_consent
from tests.compute_reserve import fill_health_reserve

ROOT = "/v1/ai-providers"
CONNECTIONS = "/v1/workflow-ops/connections"
SECRET = "test-only-provider-credential"


def register(client):
    response = client.post(
        "/v1/auth/users",
        headers={"Authorization": ""},
        json={
            "email": f"provider-{uuid4().hex}@test.com",
            "password": "test-pass-12345",
            "display_name": "Provider",
        },
    )
    assert response.status_code == 201
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    grant_node_consent(client, headers)
    return headers


@pytest.fixture
def offer(client):
    return make_offer(client, SECRET)


def make_offer(client, secret):
    headers = register(client)
    response = client.post(
        CONNECTIONS,
        headers=headers,
        json={
            "name": "Private account label",
            "kind": "anthropic",
            "secret": secret,
            "config": {"model": "test-model"},
        },
    )
    assert response.status_code == 201
    body = {"connection_id": response.json()["id"], "price_eur": "0.13"}
    response = client.post(ROOT, headers=headers, json=body)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    assert SECRET not in response.text
    return headers, body, response.json()["id"]


def catalog(client):
    rows = {}
    offset = 0
    limit = 25
    while True:
        response = client.get(
            "/v1/ai-models",
            params={"offset": offset, "limit": limit},
            headers={"Authorization": ""},
        )
        assert response.status_code == 200
        assert (
            SECRET not in response.text and "Private account label" not in response.text
        )
        page = response.json()
        assert all(row["id"] not in rows for row in page)
        rows.update({row["id"]: row for row in page})
        if len(page) < limit:
            return rows
        offset += limit


@pytest.mark.parametrize("kind,model", [("openai", "gpt-4o-mini"), ("perplexity", "sonar")])
def test_hosted_provider_connection_can_be_listed(client, kind, model):
    headers = register(client)
    response = client.post(
        CONNECTIONS,
        headers=headers,
        json={
            "name": f"{kind} seller",
            "kind": kind,
            "secret": SECRET,
            "config": {"model": model},
        },
    )
    assert response.status_code == 201, response.text
    assert SECRET not in response.text
    listed = client.post(
        ROOT,
        headers=headers,
        json={"connection_id": response.json()["id"], "price_eur": "0.13"},
    )
    assert listed.status_code == 201, listed.text
    assert listed.json()["model"] == model
    mine = client.get(ROOT, headers=headers)
    assert mine.status_code == 200
    assert any(row["model"] == model for row in mine.json())


def test_changed_connection_model_is_not_orderable_or_rechecked(client, offer, monkeypatch):
    import asyncio

    from app.config import get_settings
    from app.db.models import WorkflowConnection
    from app.db.session import SessionLocal

    owner, connection, key = offer
    calls = []

    async def passed(conn, model):
        calls.append(model)
        return True

    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(providers, "probe", passed)
    path = f"{ROOT}/{key}"
    response = client.post(path + "/checks", headers=owner,
                           json={"confirm_provider_call": True, "publish_on_success": True})
    assert response.status_code == 200 and response.json()["connection_model_matches"] is True
    assert client.post(path + "/budget", headers=owner, json={"calls": 3}).status_code == 200
    assert catalog(client)[key]["paid_available"] is True

    async def change_connection():
        async with SessionLocal.begin() as s:
            conn = await s.get(WorkflowConnection, connection["connection_id"])
            conn.config_json = {**conn.config_json, "model": "private-changed-model"}

    asyncio.run(change_connection())
    own = next(row for row in client.get(ROOT, headers=owner).json() if row["id"] == key)
    assert own["connection_model_matches"] is False
    assert own["calls_left"] == 3 and own["paid_consent_at"]
    public = catalog(client)[key]
    assert public["check_fresh"] is True
    assert public["paid_available"] is False
    assert "private-changed-model" not in str(public)
    assert client.get(f"/v1/ai-models/offers/{key}", headers={"Authorization": ""}).status_code == 404
    assert "connection_model_matches" not in public
    assert client.post(path + "/checks", headers=owner,
                       json={"confirm_provider_call": True, "publish_on_success": True}).status_code == 409
    assert client.post(path + "/budget", headers=owner, json={"calls": 5}).status_code == 409
    assert client.post(path + "/consent", headers=owner, json={"allow_one_call": True}).status_code == 409
    assert calls == ["test-model"]
    same = next(row for row in client.get(ROOT, headers=owner).json() if row["id"] == key)
    assert same == own
    stopped = client.post(path + "/consent", headers=owner, json={"allow_one_call": False})
    assert stopped.status_code == 200
    assert stopped.json()["calls_left"] == 0 and stopped.json()["paid_consent_at"] is None
    assert stopped.json()["connection_model_matches"] is False


def test_exact_public_offer_link_is_read_only_and_hides_ineligible_ids(client, offer, monkeypatch):
    from app.config import get_settings

    owner, connection, key = offer
    buyer = register(client)
    path = f"/v1/ai-models/offers/{key}"
    guest = {"Authorization": ""}
    calls = []

    async def passed(conn, model):
        calls.append(model)
        return True

    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    monkeypatch.setattr(providers, "probe", passed)
    missing = client.get(path, headers=guest)
    assert missing.status_code == 404 and missing.headers["cache-control"] == "no-store"
    unknown = client.get(f"/v1/ai-models/offers/{uuid4()}", headers=guest)
    assert unknown.status_code == 404 and unknown.json() == missing.json()
    assert client.get(path + "/buyer", headers=guest).status_code in (401, 403)
    assert client.post(f"{ROOT}/{key}/checks", headers=owner,
                       json={"confirm_provider_call": True, "publish_on_success": True}).status_code == 200
    assert client.get(path, headers=guest).status_code == 404  # no consent yet
    assert client.post(f"{ROOT}/{key}/budget", headers=owner, json={"calls": 3}).status_code == 200
    before = next(row for row in client.get(ROOT, headers=owner).json() if row["id"] == key)
    public = client.get(path, headers=guest)
    assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
    assert public.json() == catalog(client)[key]
    assert public.json()["paid_available"] is True and public.json()["check_fresh"] is True
    assert SECRET not in public.text and connection["connection_id"] not in public.text
    assert "Private account label" not in public.text
    checked = client.get(path + "/buyer", headers=buyer)
    assert checked.status_code == 200 and checked.headers["cache-control"] == "private, no-store"
    assert checked.json() == public.json()
    own = client.get(path + "/buyer", headers=owner)
    assert own.status_code == 404 and own.json() == missing.json()
    assert own.headers["cache-control"] == "private, no-store"
    assert calls == ["test-model"]
    assert next(row for row in client.get(ROOT, headers=owner).json() if row["id"] == key) == before
    with monkeypatch.context() as patch:
        stamp = providers.now() + timedelta(days=2)
        patch.setattr(providers, "now", lambda: stamp)
        assert client.get(path, headers=guest).status_code == 404
        assert client.get(path + "/buyer", headers=buyer).status_code == 404
    with monkeypatch.context() as patch:
        patch.setattr(get_settings(), "ff_ai_paid_calls", False)
        assert client.get(path, headers=guest).status_code == 404
    assert client.post(f"{ROOT}/{key}/consent", headers=owner, json={"allow_one_call": False}).status_code == 200
    assert client.get(path, headers=guest).status_code == 404
    assert client.get(path + "/buyer", headers=buyer).status_code == 404
    assert calls == ["test-model"]


def test_saved_quote(client, offer, monkeypatch):
    owner, connection, key = offer
    buyer = register(client)

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    published = client.post(
        f"{ROOT}/{key}/checks",
        headers=owner,
        json={"confirm_provider_call": True, "publish_on_success": True},
    )
    assert published.status_code == 200
    url = "/v1/ai-models/quotes"
    body = {"request_id": str(uuid4()), "offer_ids": [key, key], "rows": 2}
    response = client.post(url, headers=buyer, json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    path = url + "/" + saved["id"]
    assert saved["status"] == "current"
    assert saved["estimate"]["charge_acp"] == "52.00"
    assert saved["offer_terms"] == [
        {"id": key, "model": "test-model", "price_eur": "0.13"},
        {"id": key, "model": "test-model", "price_eur": "0.13"},
    ]
    assert (
        SECRET not in response.text and connection["connection_id"] not in response.text
    )
    assert client.get(path, headers=owner).status_code == 404
    replay = client.post(url, headers=buyer, json=body)
    assert replay.json() == saved
    conflict = client.post(url, headers=buyer, json={**body, "rows": 1})
    assert conflict.status_code == 409
    with monkeypatch.context() as patch:
        patch.setattr(providers, "RACP_PER_ACP", 11)
        changed = client.get(path, headers=buyer).json()
        assert changed == {**saved, "status": "changed"}
    removed = client.delete(f"{ROOT}/{key}", headers=owner)
    assert removed.status_code == 204
    assert client.get(path, headers=buyer).json() == {**saved, "status": "unavailable"}
    future = providers.now() + timedelta(minutes=16)
    monkeypatch.setattr(providers, "now", lambda: future)
    expired = client.post(url, headers=buyer, json=body)
    assert expired.json() == {**saved, "status": "expired"}


@pytest.mark.parametrize(
    "scenario", ["auto", "accept", "dispute", "timeout", "missing", "incomplete"]
)
def test_ai_escrow(client, offer, monkeypatch, scenario):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    from fastapi import HTTPException

    from app.db.models import AIModelQuote, LedgerEventTypeEnum
    from app.db.session import SessionLocal
    from app.schemas.ai_providers import DisputeResolution
    from app.services import ai_orders, ledger

    owner, _, key = offer
    buyer = register(client)

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    published = client.post(
        f"{ROOT}/{key}/checks",
        headers=owner,
        json={"confirm_provider_call": True, "publish_on_success": True},
    )
    assert published.status_code == 200
    large = scenario == "timeout"
    response = client.post(
        "/v1/ai-models/quotes",
        headers=buyer,
        json={
            "request_id": str(uuid4()),
            "offer_ids": [key] * (4 if large else 1),
            "rows": 20 if large else 1,
        },
    )
    key_id = response.json()["id"]
    charge = Decimal(response.json()["estimate"]["charge_acp"])
    url = "/v1/ai-models/orders/" + key_id
    receipt = uuid4()

    async def call(fn, *args, **kwargs):
        async with SessionLocal.begin() as session:
            return await fn(session, *args, **kwargs)

    async def balance(session, kind, uid):
        account = await ledger.get_or_create_account(session, kind, UUID(str(uid)))
        return (await ledger.balance_for_account(session, account.id, "ACP")).get(
            "ACP", 0
        )

    async def start():
        async with SessionLocal.begin() as session:
            q = await session.get(AIModelQuote, key_id)
            uid = q.buyer_id
            seller = q.terms["offers"][0]["seller"]
            account = await ledger.get_or_create_account(
                session, "user", UUID(str(uid))
            )
            before = await balance(session, "user", uid)
            seller_before = await balance(session, "user", seller)
            await ledger.append_event(
                session,
                LedgerEventTypeEnum.deposit,
                "ACP",
                charge,
                dst_account_id=account.id,
            )
        kwargs = {
            "criteria": "Verified output",
            "subjective": scenario in ("accept", "dispute"),
            "authorized_offers": {UUID(key)},
        }
        with pytest.raises(HTTPException):
            await call(
                ai_orders.reserve, key_id, uid, confirmed_acp=charge + 1, **kwargs
            )
        await asyncio.gather(
            *(
                call(ai_orders.reserve, key_id, uid, confirmed_acp=charge, **kwargs)
                for _ in range(2)
            )
        )
        assert await call(balance, "ai_order", key_id) == charge
        assert await call(balance, "user", uid) == before
        if scenario != "missing":
            delivery = {
                "receipt": receipt,
                "verified_calls": 0
                if scenario == "incomplete"
                else (80 if large else 1),
                "notified": True,
            }
            if scenario == "accept":
                with pytest.raises(HTTPException):
                    await call(
                        ai_orders.deliver, key_id, **{**delivery, "notified": False}
                    )
            await asyncio.gather(
                *(call(ai_orders.deliver, key_id, **delivery) for _ in range(2))
            )
        return uid, seller, before, seller_before

    uid, seller, before, seller_before = asyncio.run(start())
    assert client.get(url, headers=owner).status_code == 404
    if scenario in ("accept", "timeout", "dispute"):
        assert client.get(url, headers=buyer).json()["status"] == "review"
    if scenario in ("accept", "dispute"):
        decision = {"action": scenario, "reason": "Review"}
        for _ in range(2):
            result = client.post(url + "/decision", headers=buyer, json=decision)
            assert result.status_code == 200, result.text
    if scenario in ("timeout", "missing", "dispute"):
        future = providers.now() + timedelta(hours=49)
        monkeypatch.setattr(providers, "now", lambda: future)
        if scenario == "timeout":
            original = ledger.append_event

            async def fail_fee(session, event, *args, **kwargs):
                if event == LedgerEventTypeEnum.fee:
                    raise RuntimeError("Simulated fee failure")
                return await original(session, event, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(ledger, "append_event", fail_fee)
                failed = asyncio.run(call(ai_orders.sweep))
                assert failed["failed"] == 1
            assert asyncio.run(call(balance, "ai_order", key_id)) == charge
            assert asyncio.run(call(balance, "user", seller)) == seller_before
        asyncio.run(call(ai_orders.sweep))
        replay = asyncio.run(call(ai_orders.sweep))
        assert replay == {"closed": 0, "failed": 0}
    if scenario == "dispute":
        assert client.get(url, headers=buyer).json()["status"] == "disputed"
        resolution = DisputeResolution(action="refund", reason="Missing requirement")
        with pytest.raises(HTTPException):
            asyncio.run(call(ai_orders.resolve, key_id, seller, resolution))
        operator = uuid4()
        queue = asyncio.run(call(ai_orders.disputes, operator, 0, 25))
        assert any(
            item.receipt == receipt and item.reason == "Review" for item in queue
        )
        assert not asyncio.run(call(ai_orders.disputes, seller, 0, 25))
        for _ in range(2):
            asyncio.run(call(ai_orders.resolve, key_id, operator, resolution))
    paid = scenario in ("auto", "accept", "timeout")
    assert client.get(url, headers=buyer).json()["status"] == (
        "paid" if paid else "refunded"
    )
    assert asyncio.run(call(balance, "ai_order", key_id)) == 0
    assert asyncio.run(call(balance, "user", uid)) == before + (0 if paid else charge)
    assert asyncio.run(call(balance, "user", seller)) == seller_before + (
        charge * Decimal("0.9") if paid else 0
    )


@pytest.mark.parametrize("outcome", ["success", "truncated", "timeout"])
def test_paid_execution(client, offer, monkeypatch, outcome):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    import httpx
    from sqlalchemy import select

    from app.config import get_settings
    from app.db.models import (
        AIModelOrder,
        AIModelQuote,
        LedgerEventTypeEnum,
        NotificationEvent,
    )
    from app.db.session import SessionLocal
    from app.services import ledger

    owner, _, key = offer
    buyer = register(client)
    calls = []

    async def passed(*args):
        return True

    async def invoke(self, url, *, headers, json):
        assert url == "https://api.anthropic.com/v1/messages"
        assert json["model"] == "test-model" and 0 < json["max_tokens"] <= 512
        calls.append((json["messages"][0]["content"], headers["x-api-key"]))
        if outcome == "timeout":
            raise httpx.ReadTimeout("Provider unavailable")
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "role": "assistant",
                "content": [{"type": "text", "text": "Private answer"}],
                "stop_reason": "end_turn" if outcome == "success" else "max_tokens",
            },
        )

    monkeypatch.setattr(providers, "probe", passed)
    monkeypatch.setattr(httpx.AsyncClient, "post", invoke)
    settings = get_settings()
    monkeypatch.setattr(settings, "ff_ai_paid_calls", False)
    published = client.post(
        f"{ROOT}/{key}/checks",
        headers=owner,
        json={"confirm_provider_call": True, "publish_on_success": True},
    )
    assert published.status_code == 200
    consent = f"{ROOT}/{key}/consent"
    allow = {"allow_one_call": True}
    denied = client.post(consent, headers=owner, json=allow)
    assert denied.status_code == 409
    monkeypatch.setattr(settings, "ff_ai_paid_calls", True)
    denied = client.post(consent, headers=buyer, json=allow)
    assert denied.status_code == 404
    granted = client.post(consent, headers=owner, json=allow)
    assert granted.status_code == 200, granted.text
    listed_offer = catalog(client)[key]
    paid_available = listed_offer["paid_available"]
    assert paid_available
    q = client.post(
        "/v1/ai-models/quotes",
        headers=buyer,
        json={"request_id": str(uuid4()), "offer_ids": [key]},
    ).json()
    qid = q["id"]
    url = f"/v1/ai-models/quotes/{qid}/execute"
    body = {
        "offer_id": key,
        "confirmed_acp": "13.00",
        "prompt": "Private prompt",
        "confirm_external_review_48h": True,
    }

    async def fund():
        async with SessionLocal.begin() as s:
            quote = await s.get(AIModelQuote, qid)
            acc = await ledger.get_or_create_account(
                s, "user", UUID(str(quote.buyer_id))
            )
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(13),
                dst_account_id=acc.id,
            )

    asyncio.run(fund())
    revoked = client.post(consent, headers=owner, json={"allow_one_call": False})
    assert revoked.status_code == 200
    denied = client.post(url, headers=buyer, json=body)
    assert denied.status_code == 409
    regranted = client.post(consent, headers=owner, json=allow)
    assert regranted.status_code == 200, regranted.text
    denied = client.post(
        url, headers=buyer, json={**body, "confirm_external_review_48h": False}
    )
    assert denied.status_code == 403
    result = client.post(url, headers=buyer, json=body)
    assert result.status_code == 200, result.text
    replay = client.post(url, headers=buyer, json=body)
    assert replay.status_code == 409
    assert calls == [("Private prompt", SECRET)]
    listed_offer = catalog(client)[key]
    paid_available = listed_offer["paid_available"]
    assert not paid_available
    orders = "/v1/ai-models/orders"
    assert client.get(orders, headers=owner).json() == []
    assert client.get(orders, headers=buyer).json() == [result.json()]
    ok = outcome == "success"
    assert result.json()["status"] == ("review" if ok else "refunded")
    assert result.json()["answer"] == ("Private answer" if ok else None)

    async def check():
        async with SessionLocal.begin() as s:
            row = await s.get(AIModelOrder, qid)
            assert "Private" not in str(row.history) + str(row.result_box)
            note = await s.scalar(
                select(NotificationEvent).where(
                    NotificationEvent.dedupe_key == f"ai-order:{qid}:{row.status}"
                )
            )
            assert note and "Private" not in str(note.payload_json)

    asyncio.run(check())
    notes = client.get("/v1/notifications", headers=buyer).json()
    note = next(n for n in notes if n["payload"].get("quote_id") == qid)
    read_url = f"/v1/notifications/{note['id']}/read"
    denied = client.post(read_url, headers=owner)
    assert denied.status_code == 404
    marked = client.post(read_url, headers=buyer)
    assert marked.status_code == 204
    if ok:
        accepted = client.post(
            f"{orders}/{qid}/decision", headers=buyer, json={"action": "accept"}
        )
        assert accepted.json()["status"] == "paid"


@pytest.mark.parametrize(
    ("fail_all", "expire", "bundle"),
    [
        (False, False, False),
        (False, True, False),
        (True, False, False),
        (False, False, True),
        (False, True, True),
        (False, False, "stats"),
        (False, True, "stats"),
        (False, False, "subscription"),
    ],
)
def test_paid_workflow(client, monkeypatch, fail_all, expire, bundle):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    from app.config import get_settings
    from app.db.models import AIModelQuote, LedgerEventTypeEnum
    from app.db.session import SessionLocal
    from app.services import ai_execution, ledger, paid_workflows

    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    buyer = register(client)
    ids = []
    owners = []
    for i in range(3):
        owner, _, oid = make_offer(client, SECRET + str(i))
        owners.append(owner)
        ids.append(oid)
        p = client.post(
            f"{ROOT}/{oid}/checks",
            headers=owner,
            json={"confirm_provider_call": True, "publish_on_success": True},
        )
        assert p.status_code == 200
        budget = client.post(
            f"{ROOT}/{oid}/budget", headers=owner, json={"calls": i + 1}
        )
        assert budget.json()["calls_left"] == i + 1
    a, b, c = ids
    quotes = "/v1/ai-models/quotes"

    def quote(steps):
        return client.post(
            quotes, headers=buyer, json={"request_id": str(uuid4()), "offer_ids": steps}
        ).json()["id"]

    key = quote([a, c])

    async def setup():
        async with SessionLocal.begin() as s:
            q = await s.get(AIModelQuote, key)
            alt = await s.get(AIModelQuote, backup_key)
            sellers = {
                o["id"]: o["seller"] for o in q.terms["offers"] + alt.terms["offers"]
            }
            accounts = [
                await ledger.get_or_create_account(s, "user", UUID(str(uid)))
                for uid in [q.buyer_id, *(sellers[x] for x in ids)]
            ]
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(29 if bundle else 28),
                dst_account_id=accounts[0].id,
            )
            return [x.id for x in accounts]

    backup_key = quote([b])
    accounts = asyncio.run(setup())

    async def balances():
        async with SessionLocal.begin() as s:
            return [
                (await ledger.balance_for_account(s, aid, "ACP")).get("ACP", 0)
                for aid in accounts
            ]

    before = asyncio.run(balances())
    final_text = "final"
    calls = []

    async def invoke(secret, model, prompt, kind="anthropic"):
        calls.append((secret, prompt))
        if secret == SECRET + "0" or fail_all:
            return None
        return "intermediate" if secret == SECRET + "1" else final_text

    monkeypatch.setattr(ai_execution, "invoke", invoke)
    body = {
        "confirmed_acp": "26",
        "confirm_external_review_48h": True,
        "steps": [
            {"offer_id": a, "fallback_id": b, "instruction": "draft"},
            {"offer_id": c, "instruction": "edit"},
        ],
    }
    path = f"{quotes}/{key}/workflow"
    if bundle:
        from app.services.compute_pilot import word_counts

        monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
        fleet = fill_health_reserve(client)
        import os

        operation = "stats" if bundle in ("stats", "subscription") else "coder"
        physical = (
            operation == "stats"
            and not expire
            and os.getenv("TEST_ANCAP_SERVER") == "1"
        )
        live_coder = (
            operation == "coder" and not expire and os.getenv("TEST_LOCAL_CODER") == "1"
        )
        if physical:
            from scripts import compute_agent

            monkeypatch.setenv("ANCAP_ISOLATED", "1")
            monkeypatch.setenv("ANCAP_QWEN", "1")
            final_text = compute_agent.infer(
                "The ANCAP public test used two computers. Both returned valid results.",
                "gpu",
                "coder",
            )
            print("Local GPU output characters", len(final_text))
        recipes = "/v1/ai-models/recipes"
        recipe = client.post(
            recipes,
            headers=owners[0],
            json={"steps": body["steps"], "price_eur": "0.01"},
        ).json()["id"]
        assert (
            client.get(recipes + "/" + recipe, headers=buyer).json()["price_eur"]
            == "0.01"
        )
        nodes = {}
        for owner in owners[1:]:
            base = "/v1/compute/nodes"
            n = client.post(base, headers=owner, json={"name": operation}).json()
            url = base + "/" + n["id"]
            h = {"Authorization": "", "X-Node-Token": n["token"]}
            nodes[n["id"]] = (url, h, owner)
            metrics = {
                "cpu_percent": 10,
                "cpu_count": 4,
                "ram_total_mb": 8192,
                "ram_used_mb": 256,
                "catalog_v2": True,
                "coder": True,
                "gpu_count": 1,
                "gpu_percent": 10,
            }
            if physical:
                with monkeypatch.context() as ctx:
                    ctx.setenv("ANCAP_SERVER_CPU", "1" if owner == owners[2] else "0")
                    import time

                    for attempt in range(6):
                        metrics = compute_agent.metrics()
                        print("server" if owner == owners[2] else "local", metrics)
                        if metrics["cpu_percent"] < 90:
                            break
                        time.sleep(2)
                    assert metrics["cpu_percent"] < 90, (
                        "Host too busy for a paid compute offer"
                    )
            assert (
                client.post(url + "/heartbeat", headers=h, json=metrics).status_code
                == 204
            )
            work = client.post(url + "/work", headers=h).json()
            assert (
                client.post(
                    url + "/work/" + work["id"],
                    headers=h,
                    json={
                        "lease_id": work["lease_id"],
                        "counts": compute_agent.isolated_count(
                            work["text"], "benchmark", server=owner == owners[2]
                        )
                        if physical
                        else word_counts(work["text"]),
                    },
                ).json()["status"]
                == "verified"
            )
            assert (
                client.post(
                    url + "/offer",
                    headers=owner,
                    json={
                        "operation": operation,
                        "price_eur": "0.02",
                        "allow_bundle": True,
                    },
                ).status_code
                == 204
            )
        fleet.beat(client)
        match = client.get(
            f"/v1/compute/match?bundle=true&operation={operation}&max_eur=0.02",
            headers=buyer,
        ).json()
        fleet.beat(client)
        tail = {
            k: match[k] for k in ("node_id", "backup_id", "operation", "charge_acp")
        }
        assert {tail["node_id"], tail["backup_id"]} == set(nodes)
        if physical:
            tail["node_id"], tail["backup_id"] = nodes
        body.update(
            recipe_id=recipe,
            confirmed_acp="29",
            compute={**tail, "consent_public": True},
        )
        assert (
            client.post(
                path,
                headers=buyer,
                json={**body, "compute": {**tail, "consent_public": False}},
            ).status_code
            == 409
        )
        assert (
            client.post(
                path,
                headers=buyer,
                json={
                    **body,
                    "steps": [
                        {**body["steps"][0], "instruction": "tampered"},
                        body["steps"][1],
                    ],
                },
            ).status_code
            == 409
        )
    rejected = client.post(path, headers=buyer, json={**body, "confirmed_acp": "25"})
    assert rejected.status_code == 409
    repeated = quote([a, a])
    denied = client.post(
        f"{quotes}/{repeated}/workflow",
        headers=buyer,
        json={**body, "steps": [body["steps"][0]] * 2},
    )
    assert denied.status_code == 409 and not calls
    if bundle == "subscription":
        from app.db.models import WorkflowSubscription
        from app.services import workflow_market

        catalog_path = recipes + "/" + recipe
        published = client.post(
            catalog_path + "/publication",
            headers=owners[0],
            json={"public": True, "title": "Scheduled Compute"},
        )
        assert published.status_code == 200
        subscription = {
            "request_id": str(uuid4()),
            "publication": published.json()["publication"],
            "interval_hours": 1,
            "runs": 1,
            "per_run": "29",
            "cap_acp": "29",
            "confirm_external_review_48h": True,
            "compute": body["compute"],
        }

        def subscribe(data):
            return client.post(
                catalog_path + "/subscriptions", headers=buyer, json=data
            )

        assert (
            subscribe(
                {
                    **subscription,
                    "compute": {**body["compute"], "consent_public": False},
                }
            ).status_code
            == 409
        )
        assert subscribe({**subscription, "cap_acp": "28"}).status_code == 409
        assert subscribe(subscription).status_code == 200
        assert subscribe(subscription).status_code == 200

        async def launch():
            async with SessionLocal.begin() as s:
                row = await s.get(WorkflowSubscription, subscription["request_id"])
                row.next_at = providers.now()
            await workflow_market.schedule_due(2)
            async with SessionLocal.begin() as s:
                row = await s.get(WorkflowSubscription, subscription["request_id"])
                assert row.remaining == 0 and row.used_acp == Decimal(29)
                return row.last_quote_id

        key = asyncio.run(launch())
        assert key
        path = f"{quotes}/{key}/workflow"
        asyncio.run(paid_workflows.run(key))
    elif not fail_all:
        if bundle:
            fleet.beat(client)
        original_claim = paid_workflows.claim

        async def stop_after_checkpoint(key, index, oid, lease):
            if index == 1:
                raise RuntimeError("Simulated worker restart")
            return await original_claim(key, index, oid, lease)

        with monkeypatch.context() as patch:
            patch.setattr(paid_workflows, "claim", stop_after_checkpoint)
            with pytest.raises(RuntimeError, match="Simulated worker restart"):
                client.post(path, headers=buyer, json=body)

        async def check_checkpoint():
            from app.db.models import AIModelOrder

            async with SessionLocal.begin() as s:
                row = await s.get(AIModelOrder, key)
                assert row.routing["executed"] == [b]
                assert "intermediate" not in str(row.routing)
                row.ready_at = providers.now() - timedelta(seconds=1)

        asyncio.run(check_checkpoint())
        asyncio.run(paid_workflows.drain())
    else:
        if bundle:
            fleet.beat(client)
        started = client.post(path, headers=buyer, json=body)
        assert started.status_code == 202, started.text
    if bundle:
        fleet.beat(client)
    replay = client.post(path, headers=buyer, json=body)
    assert replay.status_code == 409
    asyncio.run(paid_workflows.run(key))
    order = client.get("/v1/ai-models/orders", headers=buyer).json()[0]
    assert calls[:2] == [(SECRET + "0", "draft"), (SECRET + "1", "draft")]
    for i, owner in enumerate(owners):
        left = client.get(ROOT, headers=owner).json()[0]["calls_left"]
        assert left == i + int(i == 2 and fail_all)
    if bundle:
        assert order["status"] == "reserved" and Decimal(order["charge_acp"]) == 29

        async def resume():
            from app.db.models import AIModelOrder

            async with SessionLocal.begin() as s:
                row = await s.get(AIModelOrder, key)
                row.ready_at = providers.now() - timedelta(seconds=1)
            await paid_workflows.run(key)

        summary = "Summary"
        for role in ("node_id", "backup_id"):
            url, h, owner = nodes[tail[role]]
            job = client.post(url + "/work", headers=h).json()
            assert job["kind"] == operation and job["text"] == final_text
            if role == "node_id" and not expire:
                deleted = client.delete(url, headers=owner)
                assert deleted.status_code == 204
                asyncio.run(resume())
                continue
            if live_coder:
                from scripts.compute_agent import infer

                monkeypatch.setenv("ANCAP_QWEN", "1")
                summary = infer(job["text"], job["device"], job["kind"])
                print("Local Coder result", job["device"], len(summary))
            payload = (
                {"counts": {}}
                if role == "node_id" or expire
                else {"answer": summary, "device": job["device"]}
            )
            if operation == "stats":
                import json

                from app.services.compute_catalog import evaluate

                expected_stats = evaluate("stats", final_text)
                counts = (
                    compute_agent.isolated_count(job["text"], "stats", server=True)
                    if physical
                    else expected_stats
                )
                if physical:
                    assert owner == owners[2] and counts == expected_stats
                    print("Server CPU result", counts)
                payload = {"counts": {"words": 0} if expire else counts}
                summary = (
                    final_text + "\n\n" + json.dumps(expected_stats, sort_keys=True)
                )
            result = client.post(
                url + "/work/" + job["id"],
                headers=h,
                json={**payload, "lease_id": job["lease_id"]},
            )
            assert result.json()["status"] == ("failed" if expire else "submitted")
            asyncio.run(resume())
        order = client.get("/v1/ai-models/orders", headers=buyer).json()[0]
        if expire:
            assert order["status"] == "refunded" and asyncio.run(balances()) == before
            return
        assert order["status"] == "review" and order["answer"] == summary
        assert order["answer_sha256"] == hashlib.sha256(summary.encode("utf-8")).hexdigest()
        for _ in range(2):
            assert (
                client.post(
                    f"/v1/ai-models/orders/{key}/decision",
                    headers=buyer,
                    json={"action": "accept"},
                ).json()["status"]
                == "paid"
            )
        receipt = client.get("/v1/ai-models/orders", headers=buyer).json()[0]["bundle"]
        assert receipt["attempts"] == 2
        assert receipt["node_id"] == tail["backup_id"]
        assert Decimal(receipt["fee_acp"]) == Decimal("2.85")
        network = client.get("/v1/ai-models/network-income").json()
        assert network["paid_orders"] >= 1
        assert Decimal(network["turnover_acp"]) >= 2
        assert Decimal(network["payout_acp"]) >= Decimal("1.90")
        assert Decimal(network["fee_acp"]) >= Decimal("0.10")
        expected = [-29, Decimal("0.85"), Decimal("11.70"), Decimal("11.70")]
        expected[1 + owners.index(owner)] += Decimal("1.90")
        assert [
            x - y for x, y in zip(asyncio.run(balances()), before, strict=True)
        ] == expected
        return
    if fail_all:
        assert len(calls) == 2 and order["status"] == "refunded"
        assert order["answer"] is None and order["answer_sha256"] is None
        assert asyncio.run(balances()) == before
    else:
        assert calls[2:] == [(SECRET + "2", "edit\n\nintermediate")]
        assert order["executed_offers"] == [b, c] and order["answer"] == "final"
        assert order["answer_sha256"] == hashlib.sha256(b"final").hexdigest()
        assert [(step["planned_offer_id"],step["recorded_offer_id"]) for step in order["step_receipts"]] == [(a, b), (c, c)]
        detail = client.get(f"/v1/ai-models/orders/{key}", headers=buyer)
        assert detail.status_code == 200 and detail.json() == order
        for _ in range(2):
            paid = client.post(
                f"/v1/ai-models/orders/{key}/decision",
                headers=buyer,
                json={"action": "accept"},
            )
            assert paid.json()["status"] == "paid"
        after = asyncio.run(balances())
        assert [x - y for x, y in zip(after, before, strict=True)] == [
            -26,
            0,
            Decimal("11.70"),
            Decimal("11.70"),
        ]
        import os

        from app.services.compute_pilot import word_counts
        from scripts.compute_agent import infer

        monkeypatch.setattr(get_settings(), "ff_compute_orders", True)
        # Bundle cases return above; this paid compute order still needs live reserve nodes.
        fleet = fill_health_reserve(client)
        seller = owners[0]
        base = "/v1/compute"
        node = client.post(
            base + "/nodes", headers=seller, json={"name": "Local"}
        ).json()
        h = {"Authorization": "", "X-Node-Token": node["token"]}
        path = base + "/nodes/" + node["id"]
        metrics = {
            "cpu_percent": 10,
            "cpu_count": 4,
            "ram_total_mb": 8192,
            "ram_used_mb": 1000,
            "catalog_v2": True,
            "qwen": True,
            "gpu_count": 1,
            "gpu_percent": 15,
        }
        if not expire and os.getenv("TEST_LOCAL_QWEN") == "1":
            from scripts.compute_agent import metrics as sample

            monkeypatch.setenv("ANCAP_ISOLATED", "1")
            monkeypatch.setenv("ANCAP_QWEN", "1")
            metrics = sample()
        assert (
            client.post(path + "/heartbeat", headers=h, json=metrics).status_code == 204
        )
        job = client.post(path + "/work", headers=h).json()
        proof = client.post(
            path + "/work/" + job["id"],
            headers=h,
            json={"lease_id": job["lease_id"], "counts": word_counts(job["text"])},
        )
        assert proof.json()["status"] == "verified"
        assert (
            client.post(
                path + "/offer",
                headers=seller,
                json={"operation": "qwen", "price_eur": "0.02"},
            ).status_code
            == 204
        )
        body = {
            "operation": "qwen",
            "workflow_id": key,
            "request_id": str(uuid4()),
            "confirmed_acp": 2,
            "consent_public": True,
            "node_id": node["id"],
            "public_text": "final",
        }
        orders = base + "/orders"
        fleet.beat(client)
        assert (
            client.post(
                orders, headers=buyer, json={**body, "public_text": "changed"}
            ).status_code
            == 409
        )
        fleet.beat(client)
        order = client.post(orders, headers=buyer, json=body).json()
        assert order["status"] == "queued"
        job = client.post(path + "/work", headers=h).json()
        assert job["text"] == "final"
        if not expire and os.getenv("TEST_LOCAL_QWEN") == "1":
            print("Local Qwen device", job["device"])
        answer = (
            infer(job["text"], job["device"])
            if not expire and os.getenv("TEST_LOCAL_QWEN") == "1"
            else "Local summary"
        )
        result = {
            "lease_id": job["lease_id"],
            "device": job["device"],
            "answer": answer,
        }
        submit = path + "/work/" + order["id"]
        assert (
            client.post(
                submit,
                headers=h,
                json={**result, "device": "cpu" if job["device"] == "gpu" else "gpu"},
            ).status_code
            == 409
        )
        assert client.post(submit, headers=h, json=result).json()["status"] == "review"
        assert asyncio.run(balances())[1] == after[1]
        accept = orders + "/" + order["id"] + "/accept"
        assert client.post(accept, headers=seller).status_code == 409
        if expire:
            from app.services import compute_orders

            future = compute_orders.now() + timedelta(hours=49)
            monkeypatch.setattr(compute_orders, "now", lambda: future)
            monkeypatch.setattr("app.services.compute_clock.now", lambda: future)

            async def sweep():
                async with SessionLocal.begin() as s:
                    await compute_orders.sweep(s)

            asyncio.run(sweep())
            assert (
                client.get(orders + "/" + order["id"], headers=buyer).json()["status"]
                == "refunded"
            )
            assert asyncio.run(balances()) == after
            return
        for _ in range(2):
            assert client.post(accept, headers=buyer).json()["status"] == "paid"
        end = asyncio.run(balances())
        assert end[0] == after[0] - 2 and end[1] == after[1] + Decimal("1.90")



def test_catalog_runtime_sort_and_pagination(client):
    import asyncio
    from datetime import datetime
    from decimal import Decimal

    from app.db.models import AIProviderListing, WorkflowConnection
    from app.db.session import SessionLocal

    now = providers.now()
    # Cheap hosted rows precede the local models under default price ordering.
    fixtures = [
        ("hosted", "0.01", 100, 8, "published"),
        ("hosted", "0.02", 90, 7, "published"),
        ("local", "0.30", 5, 1, "published"),
        ("local", "0.31", 5, 1, "published"),
        ("local", "0.32", 1, 0, "pending"),
        ("local", "0.33", 2, 1500, "published"),
    ]
    search_tag = "catalog-" + uuid4().hex[:12]
    names = [f"{search_tag}-other", f"{search_tag}-aXy", f"{search_tag}-A%_/B",
             f"{search_tag}-a%_/c", f"{search_tag}-a%_/pending", f"{search_tag}-a%_/expired"]
    keys = [make_offer(client, SECRET + str(i))[2] for i in range(len(fixtures))]

    async def configure():
        async with SessionLocal.begin() as s:
            for key, name, (runtime, price, latency, minutes, status) in zip(keys, names, fixtures):
                row = await s.get(AIProviderListing, key)
                conn = await s.get(WorkflowConnection, row.connection_id)
                if runtime == "local":
                    conn.kind = "pc_qwen"
                row.model = name
                row.price_eur = Decimal(price)
                row.latency_ms = latency
                row.checked_at = now - timedelta(minutes=minutes)
                row.status = status

    asyncio.run(configure())
    headers = {"Authorization": ""}
    path = "/v1/ai-models"
    all_rows = list(catalog(client).values())
    assert set(keys[:4]) <= {row["id"] for row in all_rows}
    assert not set(keys[4:]) & {row["id"] for row in all_rows}
    for runtime in ("all", "hosted", "local"):
        subset = [row for row in all_rows if runtime == "all" or row["runtime"] == runtime]
        for sort, key in (
            ("price", lambda row: (Decimal(row["price_eur"]), row["id"])),
            ("latency", lambda row: (row["latency_ms"], row["id"])),
            ("freshness", lambda row: (-datetime.fromisoformat(row["checked_at"]).timestamp(), row["id"])),
        ):
            expected = sorted(subset, key=key)
            for offset in (0, 1, max(0, len(expected) - 1)):
                response = client.get(path, headers=headers, params={
                    "runtime": runtime, "sort": sort, "offset": offset, "limit": 2,
                })
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                assert SECRET not in response.text and "Private account label" not in response.text
                assert [row["id"] for row in response.json()] == [
                    row["id"] for row in expected[offset:offset+2]
                ]
    assert client.get(path, headers=headers, params={"runtime": "other"}).status_code == 422
    assert client.get(path, headers=headers, params={"sort": "quality"}).status_code == 422

    # Model search is literal, case-insensitive, public-only, and before paging.
    for query, matching in ((search_tag.upper(), set(keys[:4])), (f"  {search_tag.upper()}-A%_/  ", set(keys[2:4]))):
        for runtime in ("all", "local", "hosted"):
            expected = sorted([row for row in all_rows if row["id"] in matching and
                               (runtime == "all" or row["runtime"] == runtime)],
                              key=lambda row: (row["latency_ms"], row["id"]))
            for offset in range(len(expected)+1):
                result = client.get(path, headers=headers, params={"q":query,"runtime":runtime,"sort":"latency","offset":offset,"limit":1})
                assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
                assert [row["id"] for row in result.json()] == [row["id"] for row in expected[offset:offset+1]]
    for query in ("Private account label", SECRET, f"{search_tag}-missing"):
        assert client.get(path, headers=headers, params={"q":query}).json() == []
    for query in ("", "   ", "x"*81, "a\x00b", "a\x7fb", "a\nb"):
        assert client.get(path, headers=headers, params={"q":query}).status_code == 422


def test_listing_access(client, offer):
    owner, body, key = offer
    other = register(client)
    listed = catalog(client)
    assert key not in listed
    assert client.get(ROOT, headers=other).json() == []
    assert client.get(ROOT, headers=owner).json()[0]["id"] == key
    assert client.post(ROOT, headers=other, json=body).status_code == 404
    assert client.post(ROOT, headers=owner, json=body).status_code == 409
    assert (
        client.post(ROOT, headers=owner, json={**body, "price_eur": 0}).status_code
        == 422
    )
    assert (
        client.post(
            ROOT, headers=owner, json={**body, "price_eur": "1.234"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            ROOT, headers=owner, json={**body, "url": "https://example.org"}
        ).status_code
        == 422
    )
    assert client.get(ROOT, headers={"Authorization": ""}).status_code in (401, 403)
    assert client.get("/v1/ai-models?limit=101").status_code == 422
    path = f"{ROOT}/{key}"
    assert client.post(path + "/checks", headers=owner, json={}).status_code == 422
    assert (
        client.post(
            path + "/checks", headers=other, json={"confirm_provider_call": True}
        ).status_code
        == 404
    )
    denied = client.delete(path, headers=other)
    assert denied.status_code == 404
    removed = client.delete(path, headers=owner)
    assert removed.status_code == 204
    assert client.post(ROOT, headers=owner, json=body).status_code == 201


def test_probe_publish_expiry_and_revoke(client, offer, monkeypatch):
    owner, body, key = offer
    path = f"{ROOT}/{key}/checks"
    params = {"confirm_provider_call": True}

    async def echo(kind, api_key, model, prompt, *, max_tokens, timeout):
        assert api_key == SECRET and model == "test-model"
        code = prompt.split()[-1]
        return code, {
            "role": "assistant",
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": code}],
        }

    monkeypatch.setattr(providers, "call_hosted", echo)
    assert client.post(path, headers=owner, json=params).json()["status"] == "verified"
    verified_catalog = catalog(client)
    assert key not in verified_catalog
    params["publish_on_success"] = True
    assert client.post(path, headers=owner, json=params).json()["status"] == "published"
    public_catalog = catalog(client)
    public = public_catalog[key]
    assert public["paid_available"] is False
    assert set(public) == {
        "paid_available",
        "id",
        "model",
        "price_eur",
        "checked_at",
        "latency_ms",
        "per_request",
        "runtime",
        "check_fresh",
    }
    assert public["runtime"] == "hosted"
    assert public["check_fresh"] is True
    assert public["per_request"] == {
        "estimate_only": True,
        "charge_acp": "13.00",
        "racp_equivalent": "130.00",
        "fee_acp": "1.30",
        "provider_acp": "11.70",
    }
    assert public["price_eur"] == "0.13"
    buyer = register(client)
    endpoint = "/v1/ai-models/estimate"
    draft = {"offer_ids": [key, key], "rows": 3}
    assert client.post(endpoint, headers=owner, json=draft).status_code == 409
    for bad in ({"rows": 21}, {"price_eur": "0.01"}, {"offer_ids": [key] * 6}):
        assert (
            client.post(endpoint, headers=buyer, json={**draft, **bad}).status_code
            == 422
        )
    quote = client.post(endpoint, headers=buyer, json=draft)
    assert quote.status_code == 200, quote.text
    assert quote.json() == {
        "estimate_only": True,
        "price_eur": "0.78",
        "requests": 6,
        "charge_acp": "78.00",
        "racp_equivalent": "780.00",
        "fee_acp": "7.80",
        "provider_acp": "70.20",
    }
    future = providers.now() + timedelta(days=2)
    with monkeypatch.context() as patch:
        patch.setattr(providers, "now", lambda: future)
        assert client.post(endpoint, headers=buyer, json=draft).status_code == 409
        expired_catalog = catalog(client)
        assert key not in expired_catalog
        assert client.get(ROOT, headers=owner).json()[0]["status"] == "expired"
    removed = client.delete(CONNECTIONS + "/" + body["connection_id"], headers=owner)
    assert removed.status_code == 200
    revoked_catalog = catalog(client)
    assert key not in revoked_catalog


def test_failed_recheck_hides_listing(client, offer, monkeypatch):
    owner, _, key = offer
    path = f"{ROOT}/{key}/checks"
    params = {"confirm_provider_call": True, "publish_on_success": True}

    async def error(kind, api_key, model, prompt, *, max_tokens, timeout):
        raise TimeoutError(SECRET)

    async def wrong(kind, api_key, model, prompt, *, max_tokens, timeout):
        return "incorrect", {
            "role": "assistant",
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "incorrect"}],
        }

    async def echo(kind, api_key, model, prompt, *, max_tokens, timeout):
        code = prompt.split()[-1]
        return code, {
            "role": "assistant",
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": code}],
        }

    for fake in (wrong, error):
        monkeypatch.setattr(providers, "call_hosted", echo)
        assert (
            client.post(path, headers=owner, json=params).json()["status"]
            == "published"
        )
        monkeypatch.setattr(providers, "call_hosted", fake)
        res = client.post(path, headers=owner, json=params)
        assert res.json()["status"] == "failed"
        failed_catalog = catalog(client)
        assert SECRET not in res.text and key not in failed_catalog


def test_parallel_repeat_and_synthesis(client, offer, monkeypatch):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    from app.config import get_settings
    from app.db.models import AIModelQuote, LedgerEventTypeEnum
    from app.db.session import SessionLocal
    from app.services import ai_execution, ledger

    owner, _, listing = offer
    buyer = register(client)
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    assert (
        client.post(
            f"{ROOT}/{listing}/checks",
            headers=owner,
            json={"confirm_provider_call": True, "publish_on_success": True},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{ROOT}/{listing}/budget", headers=owner, json={"calls": 10}
        ).status_code
        == 200
    )

    async def fund(key):
        async with SessionLocal.begin() as s:
            q = await s.get(AIModelQuote, key)
            acc = await ledger.get_or_create_account(s, "user", UUID(str(q.buyer_id)))
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(130),
                dst_account_id=acc.id,
            )

    async def buyer_balance(key):
        async with SessionLocal.begin() as s:
            q = await s.get(AIModelQuote, key)
            account = await ledger.get_or_create_account(s, "user", UUID(str(q.buyer_id)))
            return (await ledger.balance_for_account(s, account.id, "ACP")).get("ACP", Decimal(0))

    def metrics(user):
        r = client.get("/v1/compute/network", headers=user)
        assert r.status_code == 200, r.text
        return r.json()

    for i, mode in enumerate(("parallel", "parallel", "synthesis", "parallel")):
        gate = asyncio.Event()
        calls = []

        async def invoke(secret, model, prompt, gate=gate, calls=calls, i=i, kind="anthropic"):
            calls.append(prompt)
            if prompt == "A":
                await asyncio.wait_for(gate.wait(), 5)
                return "first" if i != 3 else None
            if prompt == "B":
                gate.set()
                return "second"
            assert prompt == "merge\n\n[1] first\n\n[2] second"
            return "combined"

        monkeypatch.setattr(ai_execution, "invoke", invoke)
        steps = [
            {"offer_id": listing, "instruction": x}
            for x in (["A", "B", "merge"] if mode == "synthesis" else ["A", "B"])
        ]
        url = "/v1/ai-models/quotes"
        key = client.post(
            url,
            headers=buyer,
            json={"request_id": str(uuid4()), "offer_ids": [listing] * len(steps)},
        ).json()["id"]
        if not i:
            asyncio.run(fund(key))
        before_balance = asyncio.run(buyer_balance(key))
        body = {
            "mode": mode,
            "steps": steps,
            "confirmed_acp": 13 * len(steps),
            "confirm_external_review_48h": True,
        }
        if i == 1:
            from app.db.models import AIModelOrder
            from app.services import paid_workflows

            original = paid_workflows.claim

            async def interrupted(key, index, oid, lease, original=original):
                if index == 1:
                    raise RuntimeError("Interrupted branch")
                return await original(key, index, oid, lease)

            gate.set()
            with monkeypatch.context() as patch:
                patch.setattr(paid_workflows, "claim", interrupted)
                with pytest.raises(RuntimeError, match="Interrupted branch"):
                    client.post(f"{url}/{key}/workflow", headers=buyer, json=body)

            partial = client.get(f"/v1/ai-models/orders/{key}", headers=buyer)
            assert partial.status_code == 200
            assert partial.json()["status"] == "reserved"
            assert [step["recorded_offer_id"] for step in partial.json()["step_receipts"]] == [listing, None]
            assert partial.json()["answer"] is None
            assert client.get(f"/v1/ai-models/orders/{key}", headers=owner).status_code == 404

            async def recover(key):
                async with SessionLocal.begin() as s:
                    saved = await s.get(AIModelOrder, key)
                    assert "0" in saved.routing["branches"] and "first" not in str(
                        saved.routing["branches"]
                    )
                    saved.ready_at = providers.now() - timedelta(seconds=1)
                await paid_workflows.run(key)

            asyncio.run(recover(key))
        else:
            response = client.post(f"{url}/{key}/workflow", headers=buyer, json=body)
            assert response.status_code == 202, response.text
        row = next(
            r
            for r in client.get("/v1/ai-models/orders", headers=buyer).json()
            if r["quote_id"] == key
        )
        assert row["mode"] == mode and len(calls) == len(steps)
        detail = client.get(f"/v1/ai-models/orders/{key}", headers=buyer)
        assert detail.status_code == 200 and detail.json() == row
        assert detail.headers["Cache-Control"] == "private, no-store"
        assert client.get(f"/v1/ai-models/orders/{key}", headers=owner).status_code == 404
        assert [step["position"] for step in row["step_receipts"]] == list(range(1, len(steps) + 1))
        assert [step["planned_offer_id"] for step in row["step_receipts"]] == [listing] * len(steps)
        if i == 3:
            assert row["status"] == "refunded" and not row["answer"]
            assert row["executed_offers"] == []  # never changes the settlement path
            assert [step["recorded_offer_id"] for step in row["step_receipts"]] == [None, listing]
            assert "second" not in str(row["step_receipts"])
            assert asyncio.run(buyer_balance(key)) == before_balance
            break
        assert [step["recorded_offer_id"] for step in row["step_receipts"]] == [listing] * len(steps)
        assert row["answer"] == ("combined" if i == 2 else "[1] first\n\n[2] second")
        assert metrics(buyer)["my_paid"] == i
        for _ in range(2):
            assert (
                client.post(
                    f"/v1/ai-models/orders/{key}/decision",
                    headers=buyer,
                    json={"action": "accept"},
                ).json()["status"]
                == "paid"
            )

    async def buyer_id():
        async with SessionLocal() as s:
            return str((await s.get(AIModelQuote, key)).buyer_id)

    endpoint = "/v1/compute/network/demand"
    monkeypatch.setattr(get_settings(), "platform_admin_emails", "")
    monkeypatch.setattr(get_settings(), "platform_admin_user_ids", "")
    assert client.get(endpoint, headers=buyer).status_code == 503
    monkeypatch.setattr(
        get_settings(), "platform_admin_user_ids", asyncio.run(buyer_id())
    )
    assert client.get(endpoint, headers=owner).status_code == 403
    response = client.get(endpoint, headers=buyer)
    assert response.status_code == 200
    overall = response.json()
    assert overall["repeats"] >= 1 and overall["returning_buyers"] >= 1
    report = metrics(buyer)
    assert (
        report["my_paid"] == 3
        and report["my_repeats"] == report["my_repeat_workflows"] == 1
    )
    assert Decimal(report["my_repeat_acp"]) == 26 and metrics(owner)["my_paid"] == 0


def test_public_workflow_subscription(client, offer, monkeypatch):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    from app.config import get_settings
    from app.db.models import (
        AIModelQuote,
        AIProviderListing,
        LedgerEventTypeEnum,
        WorkflowSubscription,
    )
    from app.db.session import SessionLocal
    from app.services import ai_execution, ledger, paid_workflows, workflow_market

    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    owner, _, listing = offer
    other, _, second = make_offer(client, SECRET + "2")
    author = register(client)
    buyer = register(client)

    async def passed(*args):
        return True

    async def invoke(*args, **kwargs):
        return "Delivered"

    monkeypatch.setattr(providers, "probe", passed)
    monkeypatch.setattr(ai_execution, "invoke", invoke)
    for seller, oid in [(owner, listing), (other, second)]:
        assert (
            client.post(
                f"{ROOT}/{oid}/checks",
                headers=seller,
                json={"confirm_provider_call": True, "publish_on_success": True},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"{ROOT}/{oid}/budget", headers=seller, json={"calls": 8}
            ).status_code
            == 200
        )
    base = "/v1/ai-models"
    recipe = client.post(
        base + "/recipes",
        headers=author,
        json={
            "steps": [{"offer_id": listing, "instruction": "private instruction"}] * 2,
            "price_eur": "0.01",
        },
    ).json()["id"]
    path = base + "/recipes/" + recipe

    def catalog_rows():
        result = client.get(base + "/market", headers={"Authorization": ""})
        assert "private instruction" not in result.text
        return {r["id"]: r for r in result.json()}

    unpublished = catalog_rows()
    assert recipe not in unpublished
    publication = {"public": True, "title": "Public workflow"}
    assert (
        client.post(path + "/publication", headers=buyer, json=publication).status_code
        == 409
    )
    pub = client.post(path + "/publication", headers=author, json=publication).json()[
        "publication"
    ]
    published_rows = catalog_rows()
    assert Decimal(published_rows[recipe]["total_acp"]) == 27
    inspected = client.get(path, headers=buyer).json()
    assert Decimal(inspected["total_acp"]) == 27
    assert [term["id"] for term in inspected["offer_terms"]] == [listing, listing]
    assert all(
        set(term) == {"id", "model", "price_eur"}
        and term["model"] == "test-model"
        and Decimal(term["price_eur"]) == Decimal("0.13")
        for term in inspected["offer_terms"]
    )
    own_offer = client.get(path, headers=owner).json()
    assert own_offer["total_acp"] is None and own_offer["offer_terms"] == []
    quote = client.post(
        base + "/quotes",
        headers=buyer,
        json={"request_id": str(uuid4()), "offer_ids": [listing]},
    ).json()

    async def setup():
        async with SessionLocal.begin() as s:
            q = await s.get(AIModelQuote, quote["id"])
            acc = await ledger.get_or_create_account(s, "user", UUID(str(q.buyer_id)))
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(100),
                dst_account_id=acc.id,
            )
            cheaper = await s.get(AIProviderListing, second)
            cheaper.price_eur = Decimal("0.09")

    asyncio.run(setup())
    optimize_body = {"offer_ids": [listing, listing], "priority": "price"}
    optimized_response = client.post(base + "/optimize", headers=buyer, json=optimize_body)
    assert optimized_response.status_code == 200
    assert optimized_response.headers["cache-control"] == "private, no-store"
    optimized = optimized_response.json()
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", False)
    disabled = client.post(base + "/optimize", headers=buyer, json=optimize_body)
    assert disabled.status_code == 409
    assert disabled.json()["detail"] == "Paid model calls are disabled"
    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    assert Decimal(optimized["saving_acp"]) >= 8
    assert Decimal(optimized["initial_price_eur"]) == Decimal("0.26")
    assert [str(o["id"]) for o in optimized["original_offers"]] == [listing, listing]
    assert all(Decimal(o["price_eur"]) == Decimal("0.13") for o in optimized["original_offers"])
    assert Decimal(optimized["price_eur"]) == sum(Decimal(o["price_eur"]) for o in optimized["offers"])
    for item in optimized["original_offers"] + optimized["offers"]:
        assert {"paid", "refunded", "rating", "latency_ms"} <= item.keys()

    request = {
        "request_id": str(uuid4()),
        "publication": pub,
        "interval_hours": 24,
        "runs": 2,
        "per_run": 27,
        "cap_acp": 54,
        "confirm_external_review_48h": True,
    }

    def subscribe(**changes):
        return client.post(
            path + "/subscriptions", headers=buyer, json={**request, **changes}
        )

    assert subscribe(cap_acp=53).status_code == 409
    assert subscribe(confirm_external_review_48h=False).status_code == 409
    terms = inspected["offer_terms"]
    for changed_terms in (
        terms[:1],
        [{**terms[0], "price_eur": "0.12"}, {**terms[1], "price_eur": "0.14"}],
        [{**terms[0], "model": "other-model"}, terms[1]],
        [{**terms[0], "id": second}, terms[1]],
    ):
        rejected = subscribe(inspected_offer_terms=changed_terms)
        assert rejected.status_code == 409
        assert "Inspected offer terms changed" in rejected.text
    assert client.get(base + "/subscriptions", headers=buyer).json() == []
    assert subscribe(inspected_offer_terms=terms).json()["id"] == request["request_id"]
    # A legacy/replayed request does not create another schedule.
    for _ in range(2):
        assert subscribe().json()["id"] == request["request_id"]
    assert subscribe(request_id=str(uuid4())).status_code == 409

    async def due(key, change=False):
        async with SessionLocal.begin() as s:
            row = await s.get(WorkflowSubscription, key)
            row.next_at = providers.now() - timedelta(seconds=5)
            if change:
                provider = await s.get(AIProviderListing, listing)
                provider.price_eur = Decimal("0.14")
        await asyncio.gather(
            workflow_market.schedule_due(2), workflow_market.schedule_due(2)
        )

    def status():
        return client.get(base + "/subscriptions", headers=buyer).json()[0]

    assert status()["last_quote_id"] is None
    asyncio.run(due(request["request_id"]))
    key = status()["last_quote_id"]
    assert key and status()["remaining"] == 1 and Decimal(status()["used_acp"]) == 27
    asyncio.run(paid_workflows.drain())
    asyncio.run(due(request["request_id"]))
    assert status()["last_quote_id"] == key
    assert (
        client.post(
            base + "/orders/" + key + "/decision",
            headers=buyer,
            json={"action": "accept"},
        ).json()["status"]
        == "paid"
    )
    paid_rows = catalog_rows()
    assert paid_rows[recipe]["author"]["paid"] == 1
    assert paid_rows[recipe]["providers"][0]["paid"] >= 1
    for who, amount in [(owner, "23.4"), (author, "0.85"), (buyer, "0")]:
        assert Decimal(
            client.get(base + "/earnings", headers=who).json()["total_acp"]
        ) == Decimal(amount)
    asyncio.run(due(request["request_id"], True))
    assert status()["pause_reason"] == "price"
    assert status()["status"] == "paused" and status()["remaining"] == 1
    cancel = base + "/subscriptions/" + request["request_id"]
    author_cancel = client.delete(cancel, headers=author)
    assert author_cancel.status_code == 409
    buyer_cancel = client.delete(cancel, headers=buyer)
    assert buyer_cancel.json()["status"] == "cancelled"
    asyncio.run(due(request["request_id"]))
    assert status()["last_quote_id"] == key
    assert (
        client.post(
            path + "/publication", headers=author, json={"public": False}
        ).status_code
        == 200
    )
    hidden_rows = catalog_rows()
    assert recipe not in hidden_rows


def test_local_qwen_failover_and_repeat_earnings(client, monkeypatch):
    import asyncio
    from decimal import Decimal
    from uuid import UUID

    from app.config import get_settings
    from app.db.models import (
        AIModelOrder,
        AIModelQuote,
        AIProviderListing,
        LedgerEventTypeEnum,
        WorkflowConnection,
        WorkflowRecipe,
        WorkflowSubscription,
    )
    from app.db.session import SessionLocal
    from app.services import ledger
    from app.services import pc_provider as pc
    from app.services.workflow_ops_support import seal
    from scripts.qwen_demand_pricing import count_recent_buyers, has_live_subscription

    monkeypatch.setattr(get_settings(), "ff_ai_paid_calls", True)
    base = "/v1/ai-models"
    buyer = register(client)
    author, _, a = make_offer(client, SECRET + "primary")
    backup, _, b = make_offer(client, SECRET + "reserve")
    rid = str(uuid4())

    async def configure():
        async with SessionLocal.begin() as s:
            for oid, model in [(b, pc.CPU_MODEL), (a, pc.MODEL)]:
                row = await s.get(AIProviderListing, oid)
                conn = await s.get(WorkflowConnection, row.connection_id)
                node = str(uuid4())
                conn.kind = "pc_qwen"
                conn.config_json = {
                    "model": model, "node": node,
                    "qwen_demand_pricing": {
                        "primary": a, "reserve": b,
                        "role": "primary" if oid == a else "reserve",
                        "cap_acp": 3,
                    },
                }
                conn.secret_box = seal(node, conn.owner_user_id)
                row.model = model
                row.status = "published"
                row.checked_at = row.paid_consent_at = providers.now()
                row.calls_left = 10
                row.latency_ms = 1
            s.add(
                WorkflowRecipe(
                    id=rid,
                    author_id=conn.owner_user_id,
                    title="Backup",
                    publication=str(uuid4()),
                    price_eur=Decimal(".01"),
                    steps={
                        "qwen_pair": {
                            "primary": a,
                            "reserve": b,
                            "price": "0.13",
                            "input_label": "Text",
                        },
                        "mode": "sequential",
                        "steps": [
                            {"offer_id": a, "fallback_id": b, "instruction": x}
                            for x in ["Rewrite {{input}}", "Review"]
                        ],
                    },
                )
            )

    async def fund(qid):
        async with SessionLocal.begin() as s:
            q = await s.get(AIModelQuote, qid)
            acc = await ledger.get_or_create_account(s, "user", UUID(str(q.buyer_id)))
            await ledger.append_event(
                s,
                LedgerEventTypeEnum.deposit,
                "ACP",
                Decimal(54),
                dst_account_id=acc.id,
            )

    async def respond(worker, model, prompt):
        assert worker.model == model
        if model == pc.MODEL:
            return None
        assert "test input" in prompt
        return "test input from CPU"

    asyncio.run(configure())
    public_offers = catalog(client)
    assert public_offers[a]["demand_price_cap_acp"] == 3
    assert public_offers[b]["demand_price_cap_acp"] == 3
    async def simulated_host(_session, worker, model):
        return worker.model == model

    monkeypatch.setattr("app.services.compute_model_pool.direct_host_available", simulated_host)
    monkeypatch.setattr(pc, "generate", respond)
    primary_owner = client.get(f"{base}/recipes/{rid}", headers=author).json()
    assert [term["id"] for term in primary_owner["offer_terms"]] == [b, b]
    assert all(term["model"] == pc.CPU_MODEL for term in primary_owner["offer_terms"])
    assert Decimal(primary_owner["total_acp"]) == 27
    for i in range(2):
        if i:
            assert client.post(
                f"{ROOT}/{a}/budget", headers=author, json={"calls": 0}
            ).is_success
        data = client.get(f"{base}/recipes/{rid}", headers=buyer).json()
        assert data["steps"][0]["offer_id"] == (b if i else a)
        assert [term["id"] for term in data["offer_terms"]] == [b if i else a] * 2
        assert all(
            term["model"] == (pc.CPU_MODEL if i else pc.MODEL)
            and Decimal(term["price_eur"]) == Decimal("0.13")
            for term in data["offer_terms"]
        )
        assert Decimal(data["total_acp"]) == 27
        qid = client.post(
            base + "/quotes",
            headers=buyer,
            json={
                "request_id": str(uuid4()),
                "offer_ids": [x["offer_id"] for x in data["steps"]],
            },
        ).json()["id"]
        if not i:
            first_qid = qid
            asyncio.run(fund(qid))
        result = client.post(
            f"{base}/quotes/{qid}/workflow",
            headers=buyer,
            json={
                "recipe_id": rid,
                "steps": data["steps"],
                "input_text": "test input",
                "confirmed_acp": "27",
                "confirm_external_review_48h": True,
            },
        )
        assert result.status_code == 202, result.text
        latest = client.get(base + "/orders", headers=buyer).json()[0]
        assert latest["executed_offers"] == [b, b] and latest["model"] == " → ".join(
            [pc.CPU_MODEL] * 2
        )
        assert (
            client.post(
                f"{base}/orders/{qid}/decision",
                headers=buyer,
                json={"action": "accept"},
            ).json()["status"]
            == "paid"
        )
    for headers, earned in [(author, "1.70"), (backup, "46.80")]:
        sales = client.get(base + "/earnings", headers=headers).json()["sales"]
        assert (
            sales["paid"] == 2
            and sales["repeat"] == 1
            and Decimal(sales["earned"]) == Decimal(earned)
        )

    async def verify_demand_and_subscription():
        async with SessionLocal.begin() as s:
            order = await s.get(AIModelOrder, qid)
            order.created_at = providers.now() - timedelta(hours=49)
            quote = await s.get(AIModelQuote, qid)
            original = await s.get(WorkflowRecipe, rid)
            regular = WorkflowRecipe(
                id=str(uuid4()), author_id=original.author_id, title="Ordinary fallback",
                publication=str(uuid4()), price_eur=original.price_eur,
                steps={"mode": "sequential", "steps": [
                    {"offer_id": str(uuid4()), "fallback_id": b, "instruction": "Test"}
                ]},
            )
            await s.flush()
            assert await count_recent_buyers(s, providers.now(), [rid], [], [first_qid]) == 1
            assert not await has_live_subscription(s, [a, b], [rid])
            s.add(regular)
            await s.flush()
            s.add(WorkflowSubscription(
                id=str(uuid4()), buyer_id=quote.buyer_id, recipe_id=regular.id,
                publication=regular.publication, interval_hours=24, remaining=1,
                requested_runs=1, cap_acp=27, used_acp=0, per_run=27,
                next_at=providers.now(), status="paused",
            ))
            await s.flush()
            assert await has_live_subscription(s, [a, b], [rid])

    asyncio.run(verify_demand_and_subscription())


def test_team_terms_are_fresh_buyer_scoped_and_read_only(client, monkeypatch):
    from app.config import get_settings

    async def passed(*args):
        return True

    monkeypatch.setattr(providers, "probe", passed)
    settings = get_settings()
    monkeypatch.setattr(settings, "ff_ai_paid_calls", True)
    owner_a, connection_a, a = make_offer(client, SECRET + "-a")
    owner_b, connection_b, b = make_offer(client, SECRET + "-b")
    _, _, private = make_offer(client, SECRET + "-private")
    buyer = register(client)
    for owner, key in [(owner_a, a), (owner_b, b)]:
        response = client.post(f"{ROOT}/{key}/checks", headers=owner,
                               json={"confirm_provider_call": True, "publish_on_success": True})
        assert response.status_code == 200
        response = client.post(f"{ROOT}/{key}/consent", headers=owner,
                               json={"allow_one_call": True})
        assert response.status_code == 200, response.text

    path = "/v1/ai-models/team-offers"
    def inspect(headers, ids):
        return client.get(path, headers=headers, params=[("offer_id", key) for key in ids])

    before_a = client.get(ROOT, headers=owner_a).json()
    before_b = client.get(ROOT, headers=owner_b).json()
    result = inspect(buyer, [b, a])
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "private, no-store"
    assert [row["id"] for row in result.json()] == [b, a]
    assert all(row["paid_available"] and row["check_fresh"] for row in result.json())
    assert all(row["price_eur"] == "0.13" and row["model"] == "test-model" for row in result.json())
    for hidden in [SECRET, connection_a["connection_id"], connection_b["connection_id"], "Private account label"]:
        assert hidden not in result.text
    assert client.get(ROOT, headers=owner_a).json() == before_a
    assert client.get(ROOT, headers=owner_b).json() == before_b
    assert [row["id"] for row in inspect(owner_a, [a, b]).json()] == [b]
    assert [row["id"] for row in inspect(buyer, [private, a, str(uuid4())]).json()] == [a]
    assert inspect(buyer, [a, a]).status_code == 422
    assert inspect(buyer, [a]).status_code == 422
    assert inspect(buyer, [str(uuid4()) for _ in range(6)]).status_code == 422
    assert inspect(buyer, [a, "not-a-uuid"]).status_code == 422
    assert inspect({"Authorization": ""}, [a, b]).status_code in (401, 403)

    monkeypatch.setattr(settings, "ff_ai_paid_calls", False)
    assert inspect(buyer, [a, b]).json() == []
    monkeypatch.setattr(settings, "ff_ai_paid_calls", True)
    assert client.post(f"{ROOT}/{b}/consent", headers=owner_b,
                       json={"allow_one_call": False}).status_code == 200
    assert [row["id"] for row in inspect(buyer, [b, a]).json()] == [a]
    future = providers.now() + timedelta(hours=25)
    monkeypatch.setattr(providers, "now", lambda: future)
    assert inspect(buyer, [a, b]).json() == []
