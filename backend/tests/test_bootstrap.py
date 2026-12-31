"""bootstrap success, repeat refusal, and reset-key."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from sqlmodel import Session, select

from vcl.db.models import ApiKey, AuditEvent, User
from vcl.domain.keys import parse_key

BACKEND = Path(__file__).resolve().parents[1]


def _admin(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl")
    return subprocess.run(
        ["uv", "run", "vcl-admin", *args],
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def test_bootstrap_creates_admin_and_prints_key_once(session: Session) -> None:
    result = _admin("bootstrap", "--name", "Admin", "--json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    parsed = parse_key(payload["initial_key"])
    assert parsed is not None
    assert payload["admin_user"] == "Admin"
    assert payload["role"] == "admin"

    users = session.exec(select(User)).all()
    assert len(users) == 1
    assert users[0].name == "Admin"
    assert users[0].role == "admin"

    keys = session.exec(select(ApiKey)).all()
    assert len(keys) == 1
    assert keys[0].prefix == parsed.prefix
    assert keys[0].secret_hash != payload["initial_key"]
    assert payload["initial_key"] not in keys[0].secret_hash

    events = session.exec(select(AuditEvent)).all()
    assert any(
        event.channel == "bootstrap" and event.action == "admin.bootstrap" for event in events
    )


def test_bootstrap_refuses_when_any_user_exists() -> None:
    first = _admin("bootstrap", "--name", "Admin")
    assert first.returncode == 0, first.stderr
    second = _admin("bootstrap", "--name", "Admin2")
    assert second.returncode != 0
    assert "bootstrap refused" in second.stderr


def test_reset_key_issues_another_key_without_revoking(session: Session) -> None:
    first = _admin("bootstrap", "--name", "Admin", "--json")
    assert first.returncode == 0, first.stderr
    original = json.loads(first.stdout)["initial_key"]

    reset = _admin("reset-key", "--name", "Admin", "--json")
    assert reset.returncode == 0, reset.stderr
    payload = json.loads(reset.stdout)
    assert payload["new_key"] != original
    assert parse_key(payload["new_key"]) is not None

    session.expire_all()
    keys = session.exec(select(ApiKey)).all()
    assert len(keys) == 2
    assert all(key.revoked_at is None for key in keys)
    events = session.exec(select(AuditEvent)).all()
    assert any(event.channel == "reset" and event.action == "admin.reset_key" for event in events)


def test_admin_help_includes_examples() -> None:
    root = _admin("--help")
    assert root.returncode == 0
    assert "Examples:" in root.stdout
    assert 'vcl-admin bootstrap --name "Admin"' in root.stdout

    bootstrap = _admin("bootstrap", "--help")
    assert bootstrap.returncode == 0
    assert "Examples:" in bootstrap.stdout
    assert 'vcl-admin bootstrap --name "Admin"' in bootstrap.stdout
