"""UTC clock helper so services do not depend on adapter frameworks."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)
