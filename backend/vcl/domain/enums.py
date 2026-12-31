"""Enumerations shared by every entry point."""

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    PM = "pm"
    DEV = "dev"
    QA = "qa"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class Channel(StrEnum):
    """Audit and request entry. Bootstrap and reset are local admin channels."""

    WEB = "web"
    MCP = "mcp"
    CLI = "cli"
    BOOTSTRAP = "bootstrap"
    RESET = "reset"


class KeyChannel(StrEnum):
    """Channels recorded on ApiKey.last_channel after a successful use."""

    WEB = "web"
    MCP = "mcp"
    CLI = "cli"
