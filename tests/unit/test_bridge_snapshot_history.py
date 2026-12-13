import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import bridge_rail as rail
from app.services.bridge_reconciliation import _write_reserve_snapshot


@pytest.mark.parametrize("value", [0, None])
def test_snapshot_history(monkeypatch, value):
    session = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock(return_value=MagicMock())
    asyncio.run(_write_reserve_snapshot(session, {
        "backing_ratio": value,
        "last_acp_block_height": value,
        "last_bsc_block_number": value,
    }))
    session.flush.assert_awaited_once()
    row = session.add.call_args.args[0]
    session.execute.return_value.scalars.return_value.all.return_value = [row]
    monkeypatch.setattr(rail, "get_settings", lambda: SimpleNamespace(bridge_operator_secret="test"))
    app = FastAPI()
    app.include_router(rail.router)
    app.dependency_overrides[rail.get_db] = lambda: session
    app.dependency_overrides[rail.require_platform_admin] = lambda: "admin"
    path = "/bridge/admin/snapshots"
    with TestClient(app) as client:
        assert client.get(path).status_code == 403
        client.headers.update({"X-Bridge-Operator-Secret": "test"})
        for query in ("limit=0", "limit=501", "offset=-1"):
            assert client.get(f"{path}?{query}").status_code == 422
        result = client.get(f"{path}?limit=2&offset=3")
        assert result.status_code == 200
        for key in ("backing_ratio", "last_acp_block_height", "last_bsc_block_number"):
            assert result.json()[0][key] == value
    session.execute.assert_awaited_once()
    query = session.execute.call_args.args[0]
    sql = " ".join(str(query.compile(compile_kwargs={"literal_binds": True})).split())
    assert "snapshot_at DESC, bridge_reserve_snapshots.id DESC" in sql
    assert "LIMIT 2 OFFSET 3" in sql
