"""HTTP entry authentication for the mounted /mcp endpoint."""

from sqlmodel import Session
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from vcl.adapters.api.errors import domain_error_response
from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel
from vcl.domain.errors import DomainError, ErrorCode
from vcl.services.auth import authenticate_api_key


class McpAuthMiddleware:
    """Reject missing, invalid, or revoked Bearer keys before MCP handshake."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        if request.method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        session = Session(get_engine())
        try:
            principal = authenticate_api_key(
                session,
                None,
                channel=KeyChannel.MCP,
                authorization=request.headers.get("authorization"),
                audit_action="mcp.auth",
            )
            session.commit()
            scope.setdefault("state", {})
            request.state.principal = principal
        except DomainError as exc:
            session.rollback()
            response: Response = domain_error_response(exc)
            await response(scope, receive, send)
            return
        except Exception:
            session.rollback()
            response = JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": ErrorCode.UNAUTHENTICATED.value,
                        "message": "MCP authentication failed",
                        "hint": "Send Authorization: Bearer vcl_<prefix>_<secret>.",
                    }
                },
            )
            await response(scope, receive, send)
            return
        finally:
            session.close()

        await self.app(scope, receive, send)
