"""Mocked EVM RPC and real snapshot route; no provider, Redis or DB calls."""
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import token_snapshot as snapshot

ADDRESS = "0x" + "a" * 40
RPC = "https://rpc.example.test/"


def word(value):
    return value.to_bytes(32, "big")


def data(raw):
    return "0x" + raw.hex()


def abi_string(value):
    return data(word(32) + word(len(value)) + value + bytes(-len(value) % 32))


def reply(result):
    return {"jsonrpc": "2.0", "id": 1, "result": result}


@pytest.fixture
def run_snapshot(monkeypatch):
    def run(handler):
        calls = []
        real_async_client = httpx.AsyncClient

        def mock_rpc(request):
            assert str(request.url) == RPC
            assert request.method == "POST"
            body = json.loads(request.content)
            assert body["jsonrpc"] == "2.0" and body["id"] == 1
            if body["method"] == "eth_getCode":
                assert body["params"] == [ADDRESS, "latest"]
            else:
                assert body["method"] == "eth_call"
                assert body["params"][0]["to"] == ADDRESS
                assert body["params"][1] == "latest"
            calls.append(body["method"])
            return handler(body)

        monkeypatch.setattr(snapshot, "_rpc_url_for_chain", lambda _: RPC)
        monkeypatch.setattr(snapshot, "enforce_rate_limit", AsyncMock())
        monkeypatch.setattr(
            snapshot.httpx, "AsyncClient",
            lambda **kwargs: real_async_client(transport=httpx.MockTransport(mock_rpc), **kwargs),
        )
        app = FastAPI()
        app.include_router(snapshot.router, prefix="/v1")
        with TestClient(app) as client:
            response = client.post("/v1/token-snapshot", json={"subject": ADDRESS, "chain": "BSC"})
        assert response.status_code == 200, response.text
        snapshot.enforce_rate_limit.assert_awaited_once()
        result = response.json()
        assert result["subject"] == ADDRESS and result["chain"] == "BSC"
        return result, {check["key"]: check for check in result["checks"]}, calls

    return run


@pytest.mark.parametrize("http_status,payload", [
    (200, {"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "unavailable"}}),
    (200, {"jsonrpc": "2.0", "id": 1}),
    (200, reply(None)),
    (200, reply(5)),
    (200, reply("0x0")),
    (200, reply("0xnothex")),
    (200, reply("0x00  ")),
    (200, {"jsonrpc": "2.0", "id": 1, "result": "0x", "error": None}),
    (200, {"jsonrpc": "2.0", "id": 2, "result": "0x"}),
    (200, {"jsonrpc": "2.0", "id": True, "result": "0x"}),
    (200, {"id": 1, "result": "0x"}),
    (200, [reply("0x")]),
    (503, reply("0x")),
])
def test_bad_rpc_response_is_missing_evidence(run_snapshot, http_status, payload):
    result, checks, calls = run_snapshot(lambda _: httpx.Response(http_status, json=payload))
    assert checks["onchain_lookup"]["status"] == "needs_evidence"
    assert "contract_code" not in checks
    assert "Contract presence is unknown" in checks["onchain_lookup"]["note"]
    assert result["score"] == 50 and result["onchain_verified"] is False
    assert calls == ["eth_getCode"]


@pytest.mark.parametrize("failure", ["timeout", "invalid_url", "invalid_json", "nested_json"])
def test_rpc_transport_or_json_failure_is_missing_evidence(run_snapshot, failure):
    def handler(_):
        if failure == "timeout":
            raise httpx.ReadTimeout("mock timeout")
        if failure == "invalid_url":
            raise httpx.InvalidURL("mock invalid RPC URL")
        if failure == "nested_json":
            return httpx.Response(200, content=b"[" * 2000 + b"]" * 2000)
        return httpx.Response(200, content=b"not json")

    result, checks, calls = run_snapshot(handler)
    assert checks["onchain_lookup"]["status"] == "needs_evidence"
    assert "contract_code" not in checks
    assert result["onchain_verified"] is False
    assert calls == ["eth_getCode"]


def test_only_valid_empty_bytecode_is_absence(run_snapshot):
    result, checks, calls = run_snapshot(lambda _: httpx.Response(200, json=reply("0x")))
    assert checks["contract_code"]["status"] == "warn"
    assert "empty bytecode" in checks["contract_code"]["note"]
    assert result["score"] == 20 and result["onchain_verified"] is False
    assert "onchain_lookup" not in checks
    assert calls == ["eth_getCode"]


@pytest.mark.parametrize("code", ["0x00", "0x60", "0x6000", "0xABCD"])
def test_valid_nonempty_bytecode_and_metadata(run_snapshot, code):
    metadata = {
        snapshot._SEL_NAME: abi_string("Пример".encode()),
        snapshot._SEL_SYMBOL: abi_string(b"EX"),
        snapshot._SEL_DECIMALS: data(word(0)),
        snapshot._SEL_TOTAL_SUPPLY: data(word(0)),
    }

    def handler(req):
        value = code if req["method"] == "eth_getCode" else metadata[req["params"][0]["data"]]
        return httpx.Response(200, json=reply(value))

    result, checks, calls = run_snapshot(handler)
    assert result["onchain_verified"] is True
    assert checks["contract_code"]["status"] == checks["erc20_interface"]["status"] == "pass"
    assert result["token_name"] == "Пример" and result["token_symbol"] == "EX"
    assert result["token_decimals"] == 0 and result["total_supply"] == "0"
    assert calls == ["eth_getCode"] + ["eth_call"] * 4
    for key in ["holder_concentration", "liquidity_proof", "treasury_controls", "campaign_disclosure"]:
        assert checks[key]["status"] == "needs_evidence"
        assert "independent evidence" in checks[key]["note"]


@pytest.mark.parametrize("bad_symbol,bad_supply", [
    ("0x" + "g" * 192, data(word(1))),
    (data(word(32) + word(4) + b"EX"), data(word(1))),
    (data(word(64) + word(2) + b"EX" + bytes(30)), data(word(1))),
    (abi_string(b"\xff"), data(word(1))),
    (abi_string(b"EX"), "0x01"),
    (abi_string(b"EX"), "0x" + "ff" * 33),
    (abi_string(b"EX"), "0x-1"),
])
def test_malformed_metadata_does_not_invent_token_or_risk(run_snapshot, bad_symbol, bad_supply):
    def handler(req):
        if req["method"] == "eth_getCode":
            return httpx.Response(200, json=reply("0x6000"))
        selector = req["params"][0]["data"]
        values = {
            snapshot._SEL_NAME: abi_string(b"Example"),
            snapshot._SEL_SYMBOL: bad_symbol,
            snapshot._SEL_DECIMALS: data(word(18)),
            snapshot._SEL_TOTAL_SUPPLY: bad_supply,
        }
        return httpx.Response(200, json=reply(values[selector]))

    result, checks, calls = run_snapshot(handler)
    assert result["onchain_verified"] is True
    assert checks["contract_code"]["status"] == "pass"
    assert checks["erc20_interface"]["status"] == "needs_evidence"
    assert result["token_symbol"] is None or result["total_supply"] is None
    assert result["score"] == 65 and result["risk_level"] == "medium"
    assert calls == ["eth_getCode"] + ["eth_call"] * 4


def test_rpc_error_during_metadata_lookup_preserves_only_contract_evidence(run_snapshot):
    def handler(req):
        if req["method"] == "eth_getCode":
            return httpx.Response(200, json=reply("0x6000"))
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32000}})

    result, checks, calls = run_snapshot(handler)
    assert result["onchain_verified"] is True
    assert result["token_name"] is None and result["token_symbol"] is None
    assert result["token_decimals"] is None and result["total_supply"] is None
    assert checks["erc20_interface"]["status"] == "needs_evidence"
    assert calls == ["eth_getCode"] + ["eth_call"] * 4


def test_abi_boundaries_and_canonical_encoding():
    assert snapshot._decode_string(abi_string(b"x" * 256)) == "x" * 256
    assert snapshot._decode_string(abi_string(b"x" * 257)) is None
    assert snapshot._decode_string(data(word(32) + word(1) + b"x" + b"y" + bytes(30))) is None
    assert snapshot._decode_uint(data(word(2**256 - 1))) == 2**256 - 1
    assert snapshot._decode_uint("0x" + "00" * 31 + "  ") is None
