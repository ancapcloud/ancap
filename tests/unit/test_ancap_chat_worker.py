import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from app.api.routers.compute import claim_ancap_chat
from app.services import home_chat_pc as pc
from scripts.ancap_chat_worker import generate


def test_reject_other_node():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(claim_ancap_chat(None, SimpleNamespace(id="other")))
    assert exc.value.status_code == 403


def test_pc_response(monkeypatch):
    broker = AsyncMock()
    broker.__aenter__.return_value = broker
    monkeypatch.setattr(pc, "online", AsyncMock(return_value=True))
    monkeypatch.setattr(pc.pc, "broker", lambda: broker)
    monkeypatch.setattr(pc.pc, "_publish", AsyncMock(return_value=True))
    monkeypatch.setattr(pc.pc, "_release", AsyncMock())
    monkeypatch.setattr(pc.pc, "unseal", lambda box, context: "42")
    broker.get.return_value = "sealed"
    payload = SimpleNamespace(messages=[{"role":"user","content":"17+25?"}], mode="chat", lang="en")
    got = asyncio.run(pc.answer(payload))
    assert got.reply == "42" and got.model == "ancap-qwen:9b"
    pc.pc._release.assert_awaited_once()


def test_no_wrong_model():
    import httpx

    def respond(request):
        return httpx.Response(200, json={"model":"other","done_reason":"stop","message":{"content":"wrong"}})
    with httpx.Client(transport=httpx.MockTransport(respond), base_url="http://localhost", timeout=1) as local:
        assert generate(local, "test") == ""


def test_chat_lease_blocks_background_only_on_dedicated_node(monkeypatch):
    broker = AsyncMock()
    broker.__aenter__.return_value = broker
    monkeypatch.setattr(pc.pc, "broker", lambda: broker)
    node = SimpleNamespace(id=pc.NODE, owner_id="owner")
    asyncio.run(pc.pc.busy(node))
    assert pc.SLOT in broker.exists.call_args.args
    asyncio.run(pc.pc.busy(node, include_chat=False))
    assert pc.SLOT not in broker.exists.call_args.args


@pytest.mark.parametrize("status,online,reserved,waiting,busy,allowed", [
    ("thin", True, True, False, False, True),
    ("thin", False, True, False, False, False),
    ("thin", True, False, False, False, False),
    ("thin", True, True, True, False, False),
    ("thin", True, True, False, True, False),
    ("sufficient", True, True, False, False, False),
    ("sufficient", True, False, False, False, True),
])
def test_chat_admission(monkeypatch, status, online, reserved, waiting, busy, allowed):
    from app.services import compute_splice
    from app.api.routers import compute
    from app.services import compute_owner, compute_reassembly
    monkeypatch.setattr(compute.compute_consent, "require_active", AsyncMock())
    monkeypatch.setattr(compute_owner, "accepts_new_jobs", lambda node: True)
    monkeypatch.setattr(compute_reassembly, "coordinator_available", lambda: True)
    state = dict(status=status, online_ids={pc.NODE} if online else set(),
                 reserved_ids={pc.NODE} if reserved else set(),
                 remainder_ids={pc.NODE} if not reserved else set())
    monkeypatch.setattr(compute.health_reserve, "refresh", AsyncMock(return_value=state))
    monkeypatch.setattr(pc, "system_work_waiting", AsyncMock(return_value=waiting))
    monkeypatch.setattr(compute_splice, "_busy", AsyncMock(return_value=busy))
    monkeypatch.setattr(pc, "claim", AsyncMock(return_value=None))
    result = asyncio.run(claim_ancap_chat(None, SimpleNamespace(id=pc.NODE, owner_id="owner")))
    assert pc.claim.await_count == int(allowed)
    assert (result is None) == allowed
