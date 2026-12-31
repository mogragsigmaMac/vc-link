"""Failed web logins leave a committed audit row."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlmodel import Session, select
from tests.helpers import bootstrap_team, client

from vcl.db.models import ApiKey, AuditEvent, User
from vcl.db.session import get_engine
from vcl.domain.keys import parse_key


@pytest.mark.parametrize(
    ("reason", "status", "code"),
    [
        ("invalid", 401, "UNAUTHENTICATED"),
        ("revoked", 401, "KEY_REVOKED"),
        ("expired", 401, "KEY_EXPIRED"),
        ("disabled", 403, "USER_DISABLED"),
    ],
)
def test_failed_login_is_audited(session: Session, reason: str, status: int, code: str) -> None:
    raw_key = bootstrap_team(session)["keys"]["pm"]
    parsed = parse_key(raw_key)
    assert parsed is not None
    key = session.exec(select(ApiKey).where(ApiKey.prefix == parsed.prefix)).one()
    if reason == "invalid":
        raw_key = f"{raw_key}x"
    elif reason == "revoked":
        key.revoked_at = datetime.now(UTC)
    elif reason == "expired":
        key.expires_at = datetime.now(UTC)
    else:
        session.get_one(User, key.user_id).status = "disabled"
    session.commit()

    with client() as http:
        response = http.post("/api/v1/auth/login", json={"api_key": raw_key})
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code

    with Session(get_engine()) as fresh:
        events = fresh.exec(
            select(AuditEvent).where(AuditEvent.action == "auth.login_failed")
        ).all()
        assert [(event.channel, event.summary) for event in events] == [
            ("web", f"login failed: {code}")
        ]
