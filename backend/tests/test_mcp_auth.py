"""MCP initialize and tools/list require a valid Bearer API key."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from vcl.adapters.api.app import app
from vcl.db.models import ApiKey
from vcl.services.admin import bootstrap_admin

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "phase0-test", "version": "0"},
    },
}

TOOLS_LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}


def _post(client: TestClient, payload: dict[str, Any], token: str | None = None) -> Any:
    headers = dict(MCP_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return client.post("/mcp", json=payload, headers=headers)


def test_mcp_initialize_and_tools_list_reject_missing_key() -> None:
    with TestClient(app) as client:
        initialize = _post(client, INITIALIZE)
        tools = _post(client, TOOLS_LIST)
    assert initialize.status_code == 401
    assert tools.status_code == 401
    assert initialize.json()["error"]["code"] == "UNAUTHENTICATED"
    assert tools.json()["error"]["code"] == "UNAUTHENTICATED"


def test_mcp_initialize_and_tools_list_reject_invalid_key() -> None:
    with TestClient(app) as client:
        initialize = _post(client, INITIALIZE, "vcl_abcd1234_not-a-real-secret")
        tools = _post(client, TOOLS_LIST, "vcl_abcd1234_not-a-real-secret")
    assert initialize.status_code == 401
    assert tools.status_code == 401
    assert initialize.json()["error"]["code"] == "UNAUTHENTICATED"


def test_mcp_initialize_and_tools_list_reject_revoked_key(session: Session) -> None:
    issued = bootstrap_admin(session, "Admin")
    stored = session.exec(select(ApiKey)).one()
    stored.revoked_at = datetime.now(UTC)
    session.add(stored)
    session.commit()

    with TestClient(app) as client:
        initialize = _post(client, INITIALIZE, issued.plaintext)
        tools = _post(client, TOOLS_LIST, issued.plaintext)
    assert initialize.status_code == 401
    assert tools.status_code == 401
    assert initialize.json()["error"]["code"] == "KEY_REVOKED"


def test_mcp_initialize_and_tools_list_accept_valid_key(session: Session) -> None:
    issued = bootstrap_admin(session, "Admin")
    session.commit()

    with TestClient(app) as client:
        initialize = _post(client, INITIALIZE, issued.plaintext)
        assert initialize.status_code == 200
        session_id = initialize.headers.get("mcp-session-id")
        headers = dict(MCP_HEADERS)
        headers["Authorization"] = f"Bearer {issued.plaintext}"
        if session_id:
            headers["mcp-session-id"] = session_id
        tools = client.post("/mcp", json=TOOLS_LIST, headers=headers)
    assert tools.status_code == 200
    assert "whoami" in tools.text
