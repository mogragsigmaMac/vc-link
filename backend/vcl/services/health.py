"""Application and database health."""

from sqlalchemy import text
from sqlmodel import Session

from vcl.domain.errors import DomainError, ErrorCode


def check_health(session: Session) -> dict[str, object]:
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        raise DomainError(
            ErrorCode.DATABASE_UNAVAILABLE,
            "database health check failed",
            hint="Confirm PostgreSQL is running and DATABASE_URL is correct.",
        ) from exc
    return {"status": "ok", "app": "ok", "database": "ok"}
