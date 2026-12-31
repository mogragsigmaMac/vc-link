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


class EntityKind(StrEnum):
    RAW_REQUIREMENT = "raw_requirement"
    PRD_ITEM = "prd_item"
    UI_SPEC = "ui_spec"
    SYSTEM_DESIGN = "system_design"
    DEV_TASK = "dev_task"
    TEST_CASE = "test_case"


class RawRequirementStatus(StrEnum):
    CAPTURED = "captured"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class PrdItemStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    NEEDS_REVISION = "needs_revision"
    SUPERSEDED = "superseded"


class UiSpecStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    NEEDS_REVISION = "needs_revision"
    SUPERSEDED = "superseded"


class SystemDesignKind(StrEnum):
    ARCHITECTURE = "architecture"
    MODULE = "module"
    API_CONTRACT = "api_contract"
    DATA_MODEL = "data_model"
    UI_TOKEN_MAPPING = "ui_token_mapping"


class SystemDesignStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    NEEDS_REVISION = "needs_revision"
    SUPERSEDED = "superseded"


class DevTaskOrigin(StrEnum):
    PLANNED = "planned"
    FEEDBACK = "feedback"


class DevTaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    IN_REVIEW = "in_review"
    DONE = "done"
    CANCELLED = "cancelled"


class TestCaseStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    DEPRECATED = "deprecated"


class TestCaseResult(StrEnum):
    UNTESTED = "untested"
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"


class TraceRel(StrEnum):
    DERIVES = "derives"
    SPECIFIES = "specifies"
    CONSTRAINS = "constrains"
    DESIGNS = "designs"
    IMPLEMENTS = "implements"
    VERIFIES = "verifies"
    REPORTS = "reports"
    ADDRESSES = "addresses"


class RefMatch(StrEnum):
    CODE = "code"
    TITLE = "title"
    SUBSTRING = "substring"


class RefIntent(StrEnum):
    READ = "read"
    WRITE = "write"
