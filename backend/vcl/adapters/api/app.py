"""FastAPI application: /health, /api/v1, and mounted /mcp."""

from fastapi import Depends, FastAPI, Header
from sqlmodel import Session

from vcl.adapters.api.deps import detect_api_channel, get_session
from vcl.adapters.api.errors import domain_error_handler
from vcl.adapters.api.schemas import HealthResponse, PrincipalOut
from vcl.adapters.mcp.auth import McpAuthMiddleware
from vcl.adapters.mcp.server import mcp
from vcl.domain.enums import KeyChannel
from vcl.domain.errors import DomainError
from vcl.services.auth import authenticate_api_key
from vcl.services.health import check_health

mcp_app = mcp.http_app(path="/mcp")
mcp_app.add_middleware(McpAuthMiddleware)

app = FastAPI(
    title="VC Link",
    version="0.1.0",
    description="VC Link Phase 0 API. Business CRUD arrives in later phases.",
    lifespan=mcp_app.lifespan,
)
app.add_exception_handler(DomainError, domain_error_handler)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health(session: Session = Depends(get_session)) -> HealthResponse:
    payload = check_health(session)
    return HealthResponse(
        status=str(payload["status"]),
        app=str(payload["app"]),
        database=str(payload["database"]),
    )


@app.get("/api/v1/auth/whoami", response_model=PrincipalOut, tags=["auth"])
def whoami(
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
    channel: KeyChannel = Depends(detect_api_channel),
) -> PrincipalOut:
    principal = authenticate_api_key(
        session,
        None,
        channel=channel,
        authorization=authorization,
    )
    data = principal.to_dict()
    return PrincipalOut.model_validate(data)


app.mount("/", mcp_app)
