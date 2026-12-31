"""CLI JSON errors, dry-run flags, and AMBIGUOUS_REF exit code 8."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from sqlmodel import Session
from tests.helpers import auth_header, bootstrap_team, client

BACKEND = Path(__file__).resolve().parents[1]


def _vcl(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    merged.update(env)
    return subprocess.run(
        ["uv", "run", "vcl", *args],
        cwd=BACKEND,
        env=merged,
        check=False,
        capture_output=True,
        text=True,
    )


def test_cli_json_ambiguous_ref_exit_8(session: Session, live_server: str) -> None:
    team = bootstrap_team(session)
    with client() as http:
        for title in ("Key revoke page behavior", "Key revoke session drop"):
            created = http.post(
                "/api/v1/prd-items",
                headers=auth_header(team["keys"]["pm"]),
                json={"project": "VCL", "title": title, "body_md": title},
            )
            assert created.status_code == 200, created.text
    result = _vcl(
        "prd",
        "upsert",
        "--project",
        "VCL",
        "--ref",
        "Key revoke",
        "--expected-version",
        "1",
        "--body",
        "mutated",
        "--json",
        env={"VCL_API_KEY": team["keys"]["pm"], "VCL_BASE_URL": live_server},
    )
    assert result.returncode == 8, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["error"]["code"] == "AMBIGUOUS_REF"
    assert payload["error"]["message"]
    assert "hint" in payload["error"]


def test_cli_admin_missing_flag_json_error(live_server: str) -> None:
    result = _vcl(
        "admin",
        "project",
        "create",
        "--json",
        env={"VCL_API_KEY": "vcl_abcd1234_not-a-real-secret", "VCL_BASE_URL": live_server},
    )
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert "hint" in payload["error"]
