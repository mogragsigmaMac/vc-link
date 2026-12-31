"""Call MCP tools on the mounted /mcp endpoint in-process."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError
from fastmcp.utilities.asgi_transport import StreamingASGITransport, run_asgi_lifespan

from vcl.adapters.api.app import app


def _httpx_factory(**kwargs: object) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=StreamingASGITransport(app), **kwargs)  # type: ignore[arg-type]


@asynccontextmanager
async def mcp_client(*keys: str) -> AsyncIterator[list[Client[Any]]]:
    """One connected client per API key. The app lifespan can only run once at a time."""
    async with run_asgi_lifespan(app):
        clients = [
            Client(
                StreamableHttpTransport(
                    "http://vcl.test/mcp",
                    headers={"Authorization": f"Bearer {key}"},
                    httpx_client_factory=_httpx_factory,
                )
            )
            for key in keys
        ]
        for client in clients:
            await client.__aenter__()
        try:
            yield clients
        finally:
            for client in reversed(clients):
                await client.__aexit__(None, None, None)


async def mcp_error(client: Client[Any], tool: str, **arguments: Any) -> dict[str, Any]:
    """Expect a tool call to fail, and return the structured error it carries."""
    with pytest.raises(ToolError) as caught:
        await client.call_tool(tool, arguments)
    headline, body = str(caught.value).split("\n", 1)
    error = dict(json.loads(body)["error"])
    assert headline == f"{error['code']}: {error['message']}"
    return error
