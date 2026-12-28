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
from app.db.models import BusinessInquiry, BusinessReview, Organization, OrganizationMember
from app.services import business_inbox


def test_inbox_isolation_and_review():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    for table in (Organization, BusinessInquiry, BusinessReview, OrganizationMember):
        table.__table__.create(engine)
    user, org, other, viewer = [str(uuid4()) for _ in range(4)]
    with Session(engine) as db:
        db.add(Organization(id=org, name="Example", slug="example"))
        for company, role in [(org, "owner"), (other, "admin"), (viewer, "viewer")]:
            db.add(OrganizationMember(id=str(uuid4()), org_id=company, user_id=user, role=role))
        db.commit()

    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")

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
        denied = client.get(path.replace(org, viewer))
        invalid = client.post(path, json={"message": " "})
        assert denied.status_code == 403
        assert invalid.status_code == 422
        row = client.post(path, json={"message": "Heizung defekt"}).json()
        url = path + "/" + row["id"]
        separate = client.get(path.replace(org, other))
        cross = client.post(url.replace(org, other) + "/approve", json={"version": 1, "draft": "X"})
        assert separate.json() == []
        assert cross.status_code == 409
        settings = SimpleNamespace(ollama_base_url="http://localhost:11434", business_ollama_model="test")
        with patch.object(business_inbox, "get_settings", return_value=settings), patch.object(
            httpx.AsyncClient, "post", new_callable=AsyncMock
        ) as post:
            request = httpx.Request("POST", settings.ollama_base_url)
            post.return_value = httpx.Response(200, request=request, json={"response": "invalid"})
            failed = client.post(url + "/analyze", json={"version": 1})
            assert failed.status_code == 502
            post.return_value = httpx.Response(200, request=request, json={"response":
                '{"category":"Sanitär","urgency":"Dringend","summary":"Defekt","missing":"Ort","draft":"Wo?"}'})
            result = client.post(url + "/analyze", json={"version": 1}).json()
            assert result["draft"] == "Wo?" and result["analysis"]["missing"] == "Ort"
        data = {"version": 2, "draft": "Welcher Ort?"}
        approved = client.post(url + "/approve", json=data)
        stale = client.post(url + "/approve", json=data)
        saved = client.get(path)
        def find(state, term="", company=org):
            return client.post(path.replace(org, company) + "/search", json={"state": state, "query": term}).json()

        assert len(find("approved", "HEIZUNG")) == 1
        assert not find("approved", company=other)
        assert not find("all", "%")
        for action in ("draft", "approve", "analyze"):
            blocked = client.post(url + "/" + action, json={"version": 3, "draft": "Overwrite"})
            assert blocked.status_code == 409
        reason = {"version": 3, "reason": "Adresse korrigieren"}
        wrong_org = client.post(url.replace(org, other) + "/reopen", json=reason)
        blank = client.post(url + "/reopen", json={"version": 3, "reason": "  "})
        assert wrong_org.status_code == 409 and blank.status_code == 422
        opened = client.post(url + "/reopen", json=reason)
        repeated = client.post(url + "/reopen", json=reason)
        no_approval = client.post(url + "/reopen", json={**reason, "version": 4})
        assert opened.json()["approved_by"] is None
        assert opened.json()["version"] == 4 and opened.json()["draft"] == data["draft"]
        assert repeated.status_code == no_approval.status_code == 409
        changed = client.post(url + "/draft", json={"version": 4, "draft": "Bitte Ort angeben."})
        private = client.get(url.replace(org, other) + "/history")
        previous = client.get(url + "/history")
        assert private.json() == []
        assert previous.headers["cache-control"] == "private, no-store"
        assert len(previous.json()) == 1
        entry = previous.json()[0]
        assert entry["draft"] == data["draft"] and entry["reason"] == reason["reason"]
        assert entry["approved_by"] == entry["reopened_by"] == user
        assert entry["approved_at"] and entry["reopened_at"]
        assert changed.json()["approved_by"] is None
        assert len(find("draft", "angeben")) == 1
        assert not find("approved")
        assert not find("new")
        urgent = find("urgent", "Sanit")
        assert len(urgent) == 1
        second_approval = client.post(url + "/approve", json={"version": 5, "draft": "Neue Fassung"})
        assert second_approval.status_code == 200
        with Session(engine) as db:
            db.get(BusinessInquiry, row["id"]).approved_at = None
            db.commit()
        legacy = client.post(url + "/reopen", json={"version": 6, "reason": "Neue Angaben"})
        assert legacy.status_code == 200
        archive = client.get(url + "/history").json()
        assert [x["version"] for x in archive] == [6, 3]
        assert archive[0]["approved_at"] is None
        older = client.get(url + "/history?before=6").json()
        assert older == [entry]
        removed = client.delete(url + "?version=7")
        empty = client.get(path)
        assert approved.json()["approved_by"] == user
        assert stale.status_code == 409
        assert saved.json()[0]["draft"] == data["draft"]
        assert removed.status_code == 204
        assert empty.json() == []
        with Session(engine) as db:
            assert db.query(BusinessReview).count() == 0
            db.add_all(BusinessInquiry(org_id=org, message=f"Job {n}") for n in range(51))
            db.commit()
        first = find("new")
        second = client.post(path + "/search", json={"state": "new", "offset": 50}).json()
        assert len(first) == 51 and second == first[50:]
    engine.dispose()
