"""Domain types, enums, and pure rules. No FastAPI, FastMCP, or Typer imports."""

from vcl.domain.enums import Channel, KeyChannel, ProjectStatus, UserRole, UserStatus
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal, ProjectAccess, UserIdentity

__all__ = [
    "Channel",
    "DomainError",
    "ErrorCode",
    "KeyChannel",
    "Principal",
    "ProjectAccess",
    "ProjectStatus",
    "UserIdentity",
    "UserRole",
    "UserStatus",
]
