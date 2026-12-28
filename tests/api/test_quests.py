from decimal import Decimal
from uuid import uuid4

from tests.api.test_ai_console_wave1 import _deposit_user_credits, _register_and_login, _user_balance


def test_prepaid_campaign(client):
    buyer, guest = _register_and_login(client), _register_and_login(client)
    owner = {"Authorization": f"Bearer {buyer}"}
    other = {"Authorization": f"Bearer {guest}"}
    user = _deposit_user_credits(client, buyer, "15000")
    key = str(uuid4())
    path = "/v1/quests/" + key
    body = dict(key=key, kind="launch", brief="Test a new FAQ for our project", confirm_acp=4900)
    assert client.post("/v1/quests", json=body, headers={"Authorization": ""}).status_code == 401
    assert client.get("/v1/quests/ranking").status_code == 200
    assert client.post("/v1/quests", json=body, headers=other).status_code == 402
    assert client.post("/v1/quests", json={**body, "confirm_acp": 49}, headers=owner).status_code == 409
    for _ in range(2):
        result = client.post("/v1/quests", json=body, headers=owner)
        assert result.status_code == 200, result.text
        assert len(result.json()["tasks"]) == 3
    assert _user_balance(client, buyer, user["id"], "ACP") == Decimal("10100")
    answer = dict(task=1, answer="Where can we find examples? Read the quick start.")
    assert client.post(path + "/submit", json=answer, headers=owner).status_code == 409
    response = client.post(path + "/submit", json=answer, headers=other)
    assert response.json()["remaining"] == 9
    assert "entries" not in response.json()
    assert client.post(path + "/submit", json=answer, headers=other).status_code == 409
    entry = client.get(path, headers=owner).json()["entries"][0]
    review = dict(entry=entry["id"], accept=True)
    assert client.post(path + "/review", json=review, headers=other).status_code == 404
    assert client.post(path + "/review", json=review, headers=owner).json()["totals"]["accepted"] == 1
    for action, state in [("start", "active"), ("pause", "paused"), ("resume", "active"), ("cancel", "cancelled")]:
        result = client.post(path + "/plan", headers=owner, json=dict(action=action, confirm_acp=9900))
        assert result.json()["state"] == state
        assert result.json()["reports"][0]["accepted"] == 1
    assert client.post(path + "/plan", headers=owner, json=dict(action="start", confirm_acp=9900)).status_code == 409
    assert _user_balance(client, buyer, user["id"], "ACP") == Decimal("200")


def test_welcome_only_no_referral(client, monkeypatch):
    from app.config import get_settings
    from tests.api.test_ai_console_wave1 import _create_paid_workflow_run

    owner = _register_and_login(client)
    monkeypatch.setenv("WELCOME_GRANT_ACP", "100")
    get_settings.cache_clear()
    try:
        token = _register_and_login(client)
        headers = {"Authorization": f"Bearer {token}"}
        code = client.post("/referrals/codes/create", headers={"Authorization": f"Bearer {owner}"}, json={}).json()["code"]
        assert client.post("/referrals/attribute", headers=headers, json={"code": code, "source": "quest"}).status_code == 201
        run = _create_paid_workflow_run(client, token)
        path = "/v1/workflow-store/runs/" + run["id"]
        assert client.post(path + "/payment-intents", json={"payment_method": "credits"}, headers=headers).status_code == 201
        response = client.post(path + "/execute", headers=headers)
        assert response.json()["item"]["receipt"]["proof"]["referral_rewards"]["reason"] == "unverified_funding"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_sponsored_cap_and_report_limit():
    from datetime import UTC, datetime
    import pytest
    from fastapi import HTTPException
    from app.db.models import QuestCampaign
    from app.schemas.quests import Submission
    from app.services.quests import submit, snapshot

    row = QuestCampaign(owner=str(uuid4()), kind="sponsored", entries=[], reports=[])
    for i in range(100):
        submit(row, str(uuid4()), Submission(answer=f"An individual answer to the organizer question {i}", task=0))
    with pytest.raises(HTTPException):
        submit(row, str(uuid4()), Submission(answer="One more submission beyond the maximum", task=1))
    for _ in range(20):
        snapshot(row, datetime.now(UTC))
    assert row.due is None and len(row.reports) == 20
    assert row.reports[-1]["pending"] == 100


def test_ranking_excludes_escrow_refunds(client):
    import asyncio
    import os
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from app.db.models import Account, Agent, LedgerEvent, LedgerEventTypeEnum
    from app.services.quests import rankings

    async def verify():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        try:
            async with AsyncSession(engine) as db:
                agent = Agent(display_name="ranking-" + str(uuid4()), roles=[])
                db.add(agent)
                await db.flush()
                account = Account(owner_type="agent", owner_id=agent.id)
                db.add(account)
                await db.flush()
                for kind in ("contract_refund", "contract_payout", "milestone_payout"):
                    db.add(LedgerEvent(type=LedgerEventTypeEnum.contract_payout, amount_currency="ACP",
                                       amount_value=Decimal(10), dst_account_id=account.id,
                                       metadata_={"type": kind, "contract_id": str(uuid4())}))
                await db.flush()
                assert {"agent": agent.display_name, "contracts": 2} in await rankings(db)
        finally:
            await engine.dispose()

    asyncio.run(verify())
