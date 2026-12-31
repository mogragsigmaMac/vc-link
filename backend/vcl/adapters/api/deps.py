"""Request-scoped database session and channel detection."""

from collections.abc import Iterator

from fastapi import Header
from sqlmodel import Session

from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel


def get_session() -> Iterator[Session]:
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
