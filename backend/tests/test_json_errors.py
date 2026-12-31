"""--json error paths must emit a parseable error object."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select

from vcl.db.models import ApiKey
from vcl.services.admin import bootstrap_admin

BACKEND = Path(__file__).resolve().parents[1]


def _run(cmd: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    merged.setdefault("DATABASE_URL", "postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl")
    if env:
        merged.update(env)
    return subprocess.run(
        cmd,
        cwd=BACKEND,
        env=merged,
        check=False,
        capture_output=True,
        text=True,
    )


def _assert_json_error(
    result: subprocess.CompletedProcess[str], *, exit_code: int
) -> dict[str, object]:
    assert result.returncode == exit_code, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert isinstance(payload, dict)
    error = payload.get("error")
    assert isinstance(error, dict)
    assert isinstance(error.get("code"), str) and error["code"]
    assert isinstance(error.get("message"), str) and error["message"]
    assert "hint" in error
    return payload


def test_vcl_json_missing_key(live_server: str) -> None:
    env = os.environ.copy()
    env.pop("VCL_API_KEY", None)
    env["VCL_BASE_URL"] = live_server
    env["HOME"] = str(BACKEND / ".tmp-home-json-missing-key")
    result = _run(["uv", "run", "vcl", "auth", "whoami", "--json"], env=env)
    payload = _assert_json_error(result, exit_code=3)
    assert payload["error"]["code"] == "UNAUTHENTICATED"


def test_vcl_json_invalid_key(live_server: str) -> None:
    result = _run(
        ["uv", "run", "vcl", "auth", "whoami", "--json"],
        env={
            "VCL_API_KEY": "vcl_abcd1234_this-is-not-a-real-secret-value",
            "VCL_BASE_URL": live_server,
        },
    )
    payload = _assert_json_error(result, exit_code=3)
    assert payload["error"]["code"] == "UNAUTHENTICATED"


def test_vcl_json_revoked_key(session: Session, live_server: str) -> None:
    issued = bootstrap_admin(session, "Admin")
    stored = session.exec(select(ApiKey)).one()
    stored.revoked_at = datetime.now(UTC)
    session.add(stored)
    session.commit()

    result = _run(
        ["uv", "run", "vcl", "auth", "whoami", "--json"],
        env={"VCL_API_KEY": issued.plaintext, "VCL_BASE_URL": live_server},
    )
    payload = _assert_json_error(result, exit_code=3)
    assert payload["error"]["code"] == "KEY_REVOKED"


def test_admin_json_repeat_bootstrap() -> None:
    first = _run(["uv", "run", "vcl-admin", "bootstrap", "--name", "Admin", "--json"])
    assert first.returncode == 0, first.stderr
    second = _run(["uv", "run", "vcl-admin", "bootstrap", "--name", "Second Admin", "--json"])
    payload = _assert_json_error(second, exit_code=7)
    assert payload["error"]["code"] == "BOOTSTRAP_REFUSED"


def test_admin_json_reset_key_missing_user() -> None:
    result = _run(["uv", "run", "vcl-admin", "reset-key", "--name", "Nobody", "--json"])
    payload = _assert_json_error(result, exit_code=6)
    assert payload["error"]["code"] == "NOT_FOUND"
