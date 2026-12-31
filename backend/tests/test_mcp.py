"""MCP tool listing and whoami on the mounted /mcp endpoint."""

from __future__ import annotations

import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.utilities.asgi_transport import StreamingASGITransport, run_asgi_lifespan
from sqlmodel import Session, select

from vcl.adapters.api.app import app
from vcl.db.models import ApiKey
from vcl.services.admin import bootstrap_admin


def _httpx_factory(**kwargs: object) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=StreamingASGITransport(app), **kwargs)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_mcp_lists_whoami_and_returns_principal(session: Session) -> None:
    issued = bootstrap_admin(session, "Admin")
    session.commit()

    transport = StreamableHttpTransport(
        "http://vcl.test/mcp",
        headers={"Authorization": f"Bearer {issued.plaintext}"},
        httpx_client_factory=_httpx_factory,
    )
    async with run_asgi_lifespan(app), Client(transport) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools}
        assert "whoami" in names
        result = await client.call_tool("whoami", {})
        data = result.data
        assert isinstance(data, dict)
        assert data["user"]["name"] == "Admin"
        assert data["role"] == "admin"
        assert data["channel"] == "mcp"
        assert data["key_id"] == issued.key_id

    session.expire_all()
    stored = session.exec(select(ApiKey)).one()
    assert stored.last_channel == "mcp"
    assert stored.last_used_at is not None
