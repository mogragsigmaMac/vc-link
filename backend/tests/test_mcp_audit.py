"""MCP middleware audit action must not duplicate auth.whoami."""

from __future__ import annotations

from sqlmodel import Session, select
from tests.helpers import bootstrap_team, client

from vcl.db.models import AuditEvent

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def test_mcp_tool_call_does_not_write_redundant_whoami(session: Session) -> None:
    team = bootstrap_team(session)
    with client() as http:
        initialize = http.post(
            "/mcp",
            headers={
                **MCP_HEADERS,
                "Authorization": f"Bearer {team['keys']['admin']}",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "phase1", "version": "0"},
                },
            },
        )
        assert initialize.status_code == 200, initialize.text
    session.expire_all()
    events = session.exec(select(AuditEvent)).all()
    actions = [event.action for event in events]
    assert "mcp.auth" in actions
    assert actions.count("auth.whoami") == 0
