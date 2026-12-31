"""Health and whoami against the FastAPI app."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from vcl.adapters.api.app import app
from vcl.db.models import ApiKey
from vcl.services.admin import bootstrap_admin


def test_health_reports_app_and_database() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "ok", "database": "ok"}


def test_whoami_requires_bearer_key(session: Session) -> None:
    issued = bootstrap_admin(session, "Admin")
    session.commit()

    with TestClient(app) as client:
        missing = client.get("/api/v1/auth/whoami")
        assert missing.status_code == 401

        ok = client.get(
            "/api/v1/auth/whoami",
            headers={
                "Authorization": f"Bearer {issued.plaintext}",
                "X-VCL-Channel": "cli",
            },
        )
    assert ok.status_code == 200
    body = ok.json()
    assert body["user"]["name"] == "Admin"
    assert body["role"] == "admin"
    assert body["projects"] == []
    assert body["key_id"] == issued.key_id
    assert body["channel"] == "cli"

    session.expire_all()
    stored = session.exec(select(ApiKey)).one()
    assert stored.last_used_at is not None
    assert stored.last_channel == "cli"
