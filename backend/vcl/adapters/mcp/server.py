"""MCP tools mounted at /mcp. Auth uses the same Principal service as the API."""

from typing import Any

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from sqlmodel import Session

from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel
from vcl.domain.errors import DomainError
from vcl.services.auth import authenticate_api_key

mcp = FastMCP(
    name="vc-link",
    instructions="VC Link MCP server. Authenticate with Authorization: Bearer vcl_...",
)


def _authorization_header() -> str | None:
    headers = get_http_headers(include={"authorization"})
    return headers.get("authorization")


@mcp.tool
def whoami() -> dict[str, Any]:
    """Return the current Key's user, role, accessible projects, key id, and channel."""
    session = Session(get_engine())
    try:
        principal = authenticate_api_key(
            session,
            None,
            channel=KeyChannel.MCP,
            authorization=_authorization_header(),
        )
        session.commit()
        return principal.to_dict()
    except DomainError as exc:
        session.rollback()
        raise ValueError(f"{exc.code.value}: {exc.message}") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
