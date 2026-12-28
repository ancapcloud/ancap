from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db, require_auth
from app.api.routers.business_inbox import router
from app.db.models import BusinessInquiry, OrganizationMember
from app.services import business_inbox


def test_inbox_isolation_and_review():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    for table in (BusinessInquiry, OrganizationMember):
        table.__table__.create(engine)
    user, org, other, viewer = [str(uuid4()) for _ in range(4)]
    with Session(engine) as db:
        for company, role in [(org, "owner"), (other, "admin"), (viewer, "viewer")]:
            db.add(OrganizationMember(id=str(uuid4()), org_id=company, user_id=user, role=role))
        db.commit()

    async def session():
        with Session(engine) as db:
            yield SimpleNamespace(add=db.add, **{
                name: AsyncMock(wraps=getattr(db, name))
                for name in ("scalar", "scalars", "flush", "refresh", "execute", "rollback")
            })
            db.commit()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = session
    app.dependency_overrides[require_auth] = lambda: user
    path = f"/business/{org}/inquiries"
    with TestClient(app) as client:
        assert client.get(path.replace(org, viewer)).status_code == 403
        assert client.post(path, json={"message": " "}).status_code == 422
        row = client.post(path, json={"message": "Heizung defekt"}).json()
        url = path + "/" + row["id"]
        assert client.get(path.replace(org, other)).json() == []
        assert client.post(url.replace(org, other) + "/approve", json={"version": 1, "draft": "X"}).status_code == 409
        settings = SimpleNamespace(ollama_base_url="http://localhost:11434", business_ollama_model="test")
        with patch.object(business_inbox, "get_settings", return_value=settings), patch.object(
            httpx.AsyncClient, "post", new_callable=AsyncMock
        ) as post:
            request = httpx.Request("POST", settings.ollama_base_url)
            post.return_value = httpx.Response(200, request=request, json={"response": "invalid"})
            assert client.post(url + "/analyze", json={"version": 1}).status_code == 502
            post.return_value = httpx.Response(200, request=request, json={"response":
                '{"category":"Heizung","urgency":"Unklar","summary":"Defekt","missing":"Ort","draft":"Wo?"}'})
            result = client.post(url + "/analyze", json={"version": 1}).json()
            assert result["draft"] == "Wo?" and result["analysis"]["missing"] == "Ort"
        data = {"version": 2, "draft": "Welcher Ort?"}
        assert client.post(url + "/approve", json=data).json()["approved_by"] == user
        assert client.post(url + "/approve", json=data).status_code == 409
        assert client.get(path).json()[0]["draft"] == data["draft"]
        assert client.delete(url + "?version=3").status_code == 204
        assert client.get(path).json() == []
    engine.dispose()
