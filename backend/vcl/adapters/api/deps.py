"""Request-scoped database session, principal, and CSRF checks."""

from collections.abc import Iterator
from urllib.parse import urlparse

from fastapi import Header, Request
from sqlmodel import Session

from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.keys import extract_bearer
from vcl.domain.principal import Principal
from vcl.services.auth import authenticate_api_key, authenticate_web_session
from vcl.services.web_auth import SESSION_COOKIE, require_csrf_origin


def get_session() -> Iterator[Session]:
    """Depend on this with scope="function", so the commit happens before the response is sent.

    With the default scope, a caller could read a success response and then not find its write.
    """
    session = Session(get_engine())
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def detect_api_channel(
    x_vcl_channel: str | None = Header(default=None, alias="X-VCL-Channel"),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
) -> KeyChannel:
    if x_vcl_channel == KeyChannel.CLI.value:
        return KeyChannel.CLI
    if x_vcl_channel == KeyChannel.WEB.value:
        return KeyChannel.WEB
    if user_agent is not None and user_agent.startswith("vcl-cli/"):
        return KeyChannel.CLI
    return KeyChannel.CLI


def get_principal(
    request: Request,
    session: Session,
    *,
    audit_action: str | None = None,
) -> Principal:
    authorization = request.headers.get("authorization")
    bearer = extract_bearer(authorization)
    if bearer:
        channel = detect_api_channel(
            request.headers.get("x-vcl-channel"),
            request.headers.get("user-agent"),
        )
        return authenticate_api_key(
            session,
            bearer,
            channel=channel,
            audit_action=audit_action,
        )
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        principal = authenticate_web_session(session, token)
        require_same_origin(request)
        return principal
    raise DomainError(
        ErrorCode.UNAUTHENTICATED,
        "missing API key or web session",
        hint="Send Authorization: Bearer vcl_<prefix>_<secret> or log in.",
    )


def require_same_origin(request: Request) -> None:
    """Refuse a cookie-authenticated write that another site's page sent."""
    parsed = urlparse(str(request.base_url))
    require_csrf_origin(
        origin=request.headers.get("origin"),
        request_origin=f"{parsed.scheme}://{parsed.netloc}",
        cookie_authenticated=True,
        method=request.method,
    )
