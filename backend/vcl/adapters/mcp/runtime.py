"""The FastMCP server object and the session, auth, and error handling every tool shares."""

from __future__ import annotations

import json
from collections.abc import Callable

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_headers
from sqlmodel import Session

from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel
from vcl.domain.errors import DomainError
from vcl.domain.principal import Principal
from vcl.services.auth import authenticate_api_key

mcp = FastMCP(
    name="vc-link",
    instructions="VC Link MCP server. Authenticate with Authorization: Bearer vcl_...",
)


def _authorization_header() -> str | None:
    headers = get_http_headers(include={"authorization"})
    return headers.get("authorization")


def run[T](handler: Callable[[Session, Principal], T], *, audit_whoami: bool = False) -> T:
    session = Session(get_engine())
    try:
        principal = authenticate_api_key(
            session,
            None,
            channel=KeyChannel.MCP,
            authorization=_authorization_header(),
            audit_action="auth.whoami" if audit_whoami else None,
        )
        payload = handler(session, principal)
        session.commit()
        return payload
    except DomainError as exc:
        session.rollback()
        raise _tool_error(exc) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _tool_error(exc: DomainError) -> ToolError:
    """MCP errors are plain text, so the hint, candidates, and unmet items go in as JSON."""
    body = json.dumps({"error": exc.to_error_body()}, ensure_ascii=False)
    return ToolError(f"{exc.code.value}: {exc.message}\n{body}")
