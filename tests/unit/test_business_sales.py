from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db, require_auth
from app.api.routers import business_inbox, business_sales
from app.db.models import BusinessInquiry, Organization, OrganizationMember


def test_company_sales_flow():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    for model in (Organization, BusinessInquiry, OrganizationMember):
        model.__table__.create(engine)
    owner, studio_owner, admin, org, studio = [str(uuid4()) for _ in range(5)]
    with Session(engine) as db:
        db.add_all([Organization(id=org, name="Firma", slug="firma"), Organization(id=studio, name="Studio", slug="studio")])
        for key, user, role in [(org, owner, "owner"), (org, admin, "admin"), (studio, studio_owner, "owner")]:
            db.add(OrganizationMember(id=str(uuid4()), org_id=key, user_id=user, role=role))
        db.commit()

    async def session():
        with Session(engine) as db:
            yield SimpleNamespace(add=db.add, **{
                name: AsyncMock(wraps=getattr(db, name))
                for name in ("scalar", "scalars", "flush", "get", "execute")
            })
            db.commit()

    app = FastAPI()
    app.include_router(business_inbox.router)
    app.include_router(business_sales.router)
    app.dependency_overrides[get_db] = session
    current = owner
    app.dependency_overrides[require_auth] = lambda: current
    base = "/business/" + org
    partner = "/business/" + studio
    with TestClient(app) as client:
        form = client.post(base + "/settings", json={"action": "enable_form"}).json()["form"]
        url = "/business/forms/" + form
        message = dict(contact_email="Test@example.org", contact_name="Alina", message="Tür kaputt")
        missing = client.post(url, data=message)
        assert missing.status_code == 422
        with patch("app.services.business_sales.enforce_rate_limit", new_callable=AsyncMock) as limit:
            for visitor in ("192.0.2.1", "192.0.2.2"):
                sent = client.post(url, data={**message, "consent": "yes"}, headers={"CF-Connecting-IP": visitor})
                assert sent.status_code == 201 and "Alina" not in sent.text
            keys = [call.kwargs["key"] for call in limit.await_args_list]
            assert keys[0] == "business:sender:192.0.2.1" and keys[2] == "business:sender:192.0.2.2"
            assert keys[1] == keys[3] == "business:form:" + org
        contacts = client.get(base + "/customers").json()
        assert len(contacts) == 1 and contacts[0]["count"] == 2
        inbox = client.post(base + "/inquiries/search", json={"customer": "test@example.org"}).json()
        assert len(inbox) == 2 and inbox[0]["source"] == "website"
        save = base + "/sales/" + inbox[0]["id"] + "/save"
        offer = dict(contact_name="Alina", contact_email="test@example.org", version=1, deal_state="quoted",
                     offer_title="Montage", net_cents=10050, tax_bp=1900)
        created = client.post(save, json=offer)
        assert created.json()["version"] == 2
        stale = client.post(save, json=offer)
        assert stale.status_code == 409
        report = client.get(base + "/sales").json()
        assert report["open_gross"] == 11960 and report["paid_gross"] == 0
        paid = client.post(save, json={**offer, "version": 2, "deal_state": "paid"})
        repeated = client.post(save, json={**offer, "version": 3, "deal_state": "paid"})
        assert paid.json()["paid_at"] and repeated.status_code == 409
        report = client.get(base + "/sales").json()
        assert report["paid_net"] == 10050 and report["paid_gross"] == 11960 and not report["open_gross"]
        current = admin
        denied = client.post(base + "/settings", json={"action": "disable_form"})
        assert denied.status_code == 403
        current = studio_owner
        code = client.post(partner + "/settings", json={"action": "studio_code"}).json()["code"]
        current = owner
        linked = client.post(base + "/settings", json={"action": "connect", "code": code, "studio_id": studio})
        assert linked.json()["studio"] == "Studio"
        current = studio_owner
        portfolio = client.get(partner + "/sales").json()["portfolio"]
        assert portfolio == [{"name": "Firma", "inquiries": 2, "website": 2}]
        private = client.get(base + "/customers")
        assert private.status_code == 403
        current = owner
        client.post(base + "/settings", json={"action": "disconnect"})
        client.post(base + "/settings", json={"action": "disable_form"})
        gone = client.post(url, data={**message, "consent": "yes"})
        assert gone.status_code == 404
        current = studio_owner
        unlinked = client.get(partner + "/sales").json()
        assert unlinked["portfolio"] == []
    engine.dispose()
