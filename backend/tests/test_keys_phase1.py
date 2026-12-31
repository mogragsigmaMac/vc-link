"""Key revocation, last-admin guards, and web session invalidation."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session, select
from tests.helpers import auth_header, bootstrap_team, client

from vcl.db.models import ApiKey, WebSession
from vcl.domain.keys import parse_key


def test_revoke_rejects_api_mcp_cli_and_web_session(session: Session, live_server: str) -> None:
    import os
    import subprocess
    from pathlib import Path

    team = bootstrap_team(session)
    pm_key = team["keys"]["pm"]
    parsed = parse_key(pm_key)
    assert parsed is not None

    with client() as http:
        login = http.post("/api/v1/auth/login", json={"api_key": pm_key})
        assert login.status_code == 200, login.text
        cookie = login.cookies.get("vcl_session")
        assert cookie
        whoami = http.get("/api/v1/auth/whoami", cookies={"vcl_session": cookie})
        assert whoami.status_code == 200

        revoked = http.post(
            "/api/v1/admin/keys/revoke",
            headers=auth_header(team["keys"]["admin"]),
            json={"prefix": parsed.prefix},
        )
        assert revoked.status_code == 200, revoked.text

        api = http.get("/api/v1/auth/whoami", headers=auth_header(pm_key))
        assert api.status_code == 401
        assert api.json()["error"]["code"] == "KEY_REVOKED"

        web = http.get("/api/v1/auth/whoami", cookies={"vcl_session": cookie})
        assert web.status_code == 401
        assert web.json()["error"]["code"] == "KEY_REVOKED"

        mcp = http.post(
            "/mcp",
            headers={
                **auth_header(pm_key, "mcp"),
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert mcp.status_code == 401

    backend = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["VCL_API_KEY"] = pm_key
    env["VCL_BASE_URL"] = live_server
    cli = subprocess.run(
        ["uv", "run", "vcl", "auth", "whoami", "--json"],
        cwd=backend,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert cli.returncode == 3
    assert "KEY_REVOKED" in cli.stdout

    session.expire_all()
    stored = session.exec(select(ApiKey).where(ApiKey.prefix == parsed.prefix)).one()
    assert stored.revoked_at is not None
    sessions = session.exec(select(WebSession).where(WebSession.api_key_id == stored.id)).all()
    assert sessions
    assert all(row.revoked_at is not None for row in sessions)


def test_last_admin_key_and_disable_are_refused(session: Session) -> None:
    team = bootstrap_team(session)
    with client() as http:
        refused = http.post(
            "/api/v1/admin/keys/revoke",
            headers=auth_header(team["keys"]["admin"]),
            json={"prefix": team["admin_prefix"]},
        )
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "LAST_ADMIN_KEY"

        disabled = http.post(
            "/api/v1/admin/users/disable",
            headers=auth_header(team["keys"]["admin"]),
            json={"user": "Admin"},
        )
        assert disabled.status_code == 409
        assert disabled.json()["error"]["code"] == "LAST_ADMIN"

        extra = http.post(
            "/api/v1/admin/keys",
            headers=auth_header(team["keys"]["admin"]),
            json={"user": "Admin", "label": "daily"},
        )
        assert extra.status_code == 200, extra.text
        ok = http.post(
            "/api/v1/admin/keys/revoke",
            headers=auth_header(team["keys"]["admin"]),
            json={"prefix": team["admin_prefix"]},
        )
        assert ok.status_code == 200, ok.text


def test_web_login_logout_and_csrf_origin(session: Session) -> None:
    team = bootstrap_team(session)
    with TestClient(client().app) as http:  # type: ignore[attr-defined]
        login = http.post("/api/v1/auth/login", json={"api_key": team["keys"]["pm"]})
        assert login.status_code == 200, login.text
        set_cookie = login.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie or "samesite=lax" in set_cookie.lower()
        cookie = login.cookies.get("vcl_session")
        assert cookie

        missing_origin = http.post(
            "/api/v1/prd-items",
            cookies={"vcl_session": cookie},
            json={"project": "VCL", "title": "Cookie write"},
        )
        assert missing_origin.status_code == 403
        assert missing_origin.json()["error"]["code"] == "CSRF_REJECTED"

        bad_origin = http.post(
            "/api/v1/prd-items",
            cookies={"vcl_session": cookie},
            headers={"Origin": "http://evil.example"},
            json={"project": "VCL", "title": "Cookie write"},
        )
        assert bad_origin.status_code == 403

        good = http.post(
            "/api/v1/prd-items",
            cookies={"vcl_session": cookie},
            headers={"Origin": "http://testserver"},
            json={"project": "VCL", "title": "Cookie write"},
        )
        assert good.status_code == 200, good.text

        forged_logout = http.post(
            "/api/v1/auth/logout",
            cookies={"vcl_session": cookie},
            headers={"Origin": "http://evil.example"},
        )
        assert forged_logout.status_code == 403
        assert forged_logout.json()["error"]["code"] == "CSRF_REJECTED"

        logout = http.post(
            "/api/v1/auth/logout",
            cookies={"vcl_session": cookie},
            headers={"Origin": "http://testserver"},
        )
        assert logout.status_code == 200
        after = http.get("/api/v1/auth/whoami", cookies={"vcl_session": cookie})
        assert after.status_code == 401
