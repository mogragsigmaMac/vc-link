"""Shared Phase 1 test setup: bootstrap admin, project, and role keys."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from vcl.adapters.api.app import app
from vcl.domain.enums import KeyChannel
from vcl.services.admin import bootstrap_admin
from vcl.services.auth import authenticate_api_key
from vcl.services.keys import issue_user_key
from vcl.services.projects import add_member, create_project


def auth_header(token: str, channel: str = "cli") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-VCL-Channel": channel}


def bootstrap_team(session: Session) -> dict[str, Any]:
    issued = bootstrap_admin(session, "Admin")
    session.commit()
    principal = authenticate_api_key(
        session, issued.plaintext, channel=KeyChannel.CLI, audit_action=None
    )
    create_project(session, principal, key="VCL", name="VC Link")
    create_project(session, principal, key="OTHER", name="Other")
    add_member(session, principal, project_key="VCL", user_name="Pat PM", role="pm")
    add_member(session, principal, project_key="VCL", user_name="Dev Dan", role="dev")
    add_member(session, principal, project_key="VCL", user_name="QA Quinn", role="qa")
    add_member(session, principal, project_key="OTHER", user_name="Other PM", role="pm")
    keys = {
        "admin": issued.plaintext,
        "pm": issue_user_key(session, principal, user_name="Pat PM", label="pm")["api_key"],
        "dev": issue_user_key(session, principal, user_name="Dev Dan", label="dev")["api_key"],
        "qa": issue_user_key(session, principal, user_name="QA Quinn", label="qa")["api_key"],
        "other_pm": issue_user_key(session, principal, user_name="Other PM", label="other")[
            "api_key"
        ],
    }
    session.commit()
    return {"admin_key": issued.plaintext, "keys": keys, "admin_prefix": issued.key_prefix}


def client() -> TestClient:
    return TestClient(app)
