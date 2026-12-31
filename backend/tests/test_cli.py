"""CLI help and whoami against a live HTTP server."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from sqlmodel import Session

from vcl.services.admin import bootstrap_admin

BACKEND = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def live_server() -> Iterator[str]:
    port = _free_port()
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl")
    process = subprocess.Popen(
        [
            "uv",
            "run",
            "uvicorn",
            "vcl.adapters.api.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--workers",
            "1",
        ],
        cwd=BACKEND,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 20
    last_error = "server did not start"
    while time.time() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise RuntimeError(f"uvicorn exited early: {output}")
        try:
            response = httpx.get(f"{base}/health", timeout=0.5)
            if response.status_code == 200:
                break
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.1)
    else:
        process.terminate()
        raise RuntimeError(last_error)
    try:
        yield base
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def _vcl(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        ["uv", "run", "vcl", *args],
        cwd=BACKEND,
        env=merged,
        check=False,
        capture_output=True,
        text=True,
    )


def test_vcl_help_lists_examples() -> None:
    result = _vcl("--help")
    assert result.returncode == 0, result.stderr
    assert "Examples:" in result.stdout
    assert "vcl auth whoami" in result.stdout

    auth = _vcl("auth", "whoami", "--help")
    assert auth.returncode == 0
    assert "Examples:" in auth.stdout
    assert "VCL_API_KEY=" in auth.stdout


def test_vcl_whoami_returns_admin_principal(session: Session, live_server: str) -> None:
    issued = bootstrap_admin(session, "Admin")
    session.commit()
    result = _vcl(
        "auth",
        "whoami",
        "--json",
        env={"VCL_API_KEY": issued.plaintext, "VCL_BASE_URL": live_server},
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["user"]["name"] == "Admin"
    assert payload["role"] == "admin"
    assert payload["channel"] == "cli"
    assert payload["key_id"] == issued.key_id


def test_vcl_whoami_fails_without_key(live_server: str) -> None:
    env = os.environ.copy()
    env.pop("VCL_API_KEY", None)
    env["VCL_BASE_URL"] = live_server
    env["HOME"] = str(BACKEND / ".tmp-home-missing-key")
    result = subprocess.run(
        ["uv", "run", "vcl", "auth", "whoami"],
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 3
    assert "no API key found" in result.stderr
    assert "VCL_API_KEY=" in result.stderr
