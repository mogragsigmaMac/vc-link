"""SQLModel tables for identity, access, audit, and Phase 1 traceability."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlmodel import Field, SQLModel

from vcl.domain.clock import utcnow


def _utcnow() -> datetime:
    return utcnow()


class Project(SQLModel, table=True):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    key: str = Field(index=True, unique=True, max_length=32)
    name: str = Field(max_length=200)
    status: str = Field(default="active", max_length=16)
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class User(SQLModel, table=True):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'pm', 'dev', 'qa')", name="ck_users_role"),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str = Field(index=True, unique=True, max_length=200)
    role: str = Field(max_length=16)
    status: str = Field(default="active", max_length=16)
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class ProjectMember(SQLModel, table=True):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_members_pair"),)

    project_id: UUID = Field(foreign_key="projects.id", primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", primary_key=True)


class ApiKey(SQLModel, table=True):
    __tablename__ = "api_keys"
    __table_args__ = (
        CheckConstraint(
            "last_channel IS NULL OR last_channel IN ('web', 'mcp', 'cli')",
            name="ck_api_keys_last_channel",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    label: str = Field(max_length=100)
    prefix: str = Field(index=True, unique=True, max_length=8)
    secret_hash: str = Field(max_length=64)
    expires_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    last_used_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    last_channel: str | None = Field(default=None, max_length=8)
    revoked_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_by: UUID | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class WebSession(SQLModel, table=True):
    __tablename__ = "web_sessions"

    id_hash: str = Field(primary_key=True, max_length=64)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    api_key_id: UUID = Field(foreign_key="api_keys.id", index=True)
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    revoked_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('web', 'mcp', 'cli', 'bootstrap', 'reset')",
            name="ck_audit_events_channel",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID | None = Field(default=None, foreign_key="projects.id")
    actor_user_id: UUID | None = Field(default=None, foreign_key="users.id")
    api_key_id: UUID | None = Field(default=None, foreign_key="api_keys.id")
    channel: str = Field(max_length=16)
    action: str = Field(max_length=64)
    target_kind: str | None = Field(default=None, max_length=64)
    target_id: str | None = Field(default=None, max_length=64)
    summary: str = Field(max_length=2000)
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class CodeCounter(SQLModel, table=True):
    __tablename__ = "code_counters"
    __table_args__ = (
        UniqueConstraint("project_id", "entity_kind", name="uq_code_counters_project_kind"),
        CheckConstraint("next_value >= 1", name="ck_code_counters_next_value"),
    )

    project_id: UUID = Field(foreign_key="projects.id", primary_key=True)
    entity_kind: str = Field(primary_key=True, max_length=32)
    next_value: int = Field(default=1)


class RawRequirement(SQLModel, table=True):
    __tablename__ = "raw_requirements"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_raw_requirements_project_code"),
        CheckConstraint(
            "status IN ('captured', 'accepted', 'rejected', 'superseded')",
            name="ck_raw_requirements_status",
        ),
        CheckConstraint("version >= 1", name="ck_raw_requirements_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    source: str = Field(default="", max_length=200)
    status: str = Field(default="captured", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class PrdItem(SQLModel, table=True):
    __tablename__ = "prd_items"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_prd_items_project_code"),
        CheckConstraint(
            "status IN ('draft', 'ready', 'needs_revision', 'superseded')",
            name="ck_prd_items_status",
        ),
        CheckConstraint("version >= 1", name="ck_prd_items_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    acceptance_md: str = Field(
        default="",
        sa_column=Column(Text, nullable=False, server_default=""),
    )
    status: str = Field(default="draft", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class UiSpec(SQLModel, table=True):
    __tablename__ = "ui_specs"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_ui_specs_project_code"),
        CheckConstraint(
            "status IN ('draft', 'ready', 'needs_revision', 'superseded')",
            name="ck_ui_specs_status",
        ),
        CheckConstraint("version >= 1", name="ck_ui_specs_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    prd_item_id: UUID = Field(foreign_key="prd_items.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    status: str = Field(default="draft", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class UiSpecImage(SQLModel, table=True):
    __tablename__ = "ui_spec_images"
    __table_args__ = (CheckConstraint("sort_order >= 0", name="ck_ui_spec_images_sort_order"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    ui_spec_id: UUID = Field(foreign_key="ui_specs.id", index=True)
    path: str = Field(max_length=500)
    sha256: str = Field(max_length=64)
    caption: str = Field(default="", max_length=300)
    sort_order: int = Field(default=0)
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class SystemDesign(SQLModel, table=True):
    __tablename__ = "system_designs"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_system_designs_project_code"),
        CheckConstraint(
            "kind IN ('architecture', 'module', 'api_contract', 'data_model', 'ui_token_mapping')",
            name="ck_system_designs_kind",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'needs_revision', 'superseded')",
            name="ck_system_designs_status",
        ),
        CheckConstraint("version >= 1", name="ck_system_designs_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    kind: str = Field(default="module", max_length=32)
    status: str = Field(default="draft", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class DevTask(SQLModel, table=True):
    __tablename__ = "dev_tasks"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_dev_tasks_project_code"),
        CheckConstraint("origin IN ('planned', 'feedback')", name="ck_dev_tasks_origin"),
        CheckConstraint(
            "status IN ('todo', 'in_progress', 'blocked', 'in_review', 'done', 'cancelled')",
            name="ck_dev_tasks_status",
        ),
        CheckConstraint(
            "(origin = 'planned' AND source_feedback_id IS NULL) OR "
            "(origin = 'feedback' AND source_feedback_id IS NOT NULL)",
            name="ck_dev_tasks_origin_feedback",
        ),
        CheckConstraint("version >= 1", name="ck_dev_tasks_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    assignee_id: UUID | None = Field(default=None, foreign_key="users.id", index=True)
    origin: str = Field(default="planned", max_length=16)
    source_feedback_id: UUID | None = Field(default=None)
    status: str = Field(default="todo", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class TestCase(SQLModel, table=True):
    __test__ = False
    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_test_cases_project_code"),
        CheckConstraint(
            "status IN ('draft', 'ready', 'deprecated')",
            name="ck_test_cases_status",
        ),
        CheckConstraint(
            "last_result IN ('untested', 'passed', 'failed', 'blocked')",
            name="ck_test_cases_last_result",
        ),
        CheckConstraint(
            "last_result <> 'passed' OR last_run_id IS NOT NULL",
            name="ck_test_cases_passed_requires_run",
        ),
        CheckConstraint("version >= 1", name="ck_test_cases_version"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    code: str = Field(max_length=32, index=True)
    title: str = Field(max_length=300)
    steps_md: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    expected_md: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    last_result: str = Field(default="untested", max_length=16)
    last_run_id: UUID | None = Field(default=None)
    status: str = Field(default="draft", max_length=32)
    version: int = Field(default=1)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    updated_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class Build(SQLModel, table=True):
    __tablename__ = "builds"
    __table_args__ = (
        UniqueConstraint("project_id", "build_ref", name="uq_builds_project_build_ref"),
        Index(
            "uq_builds_one_baseline_per_project",
            "project_id",
            unique=True,
            postgresql_where=text("is_baseline IS TRUE"),
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    build_ref: str = Field(max_length=200)
    env_url: str | None = Field(default=None, max_length=500)
    is_baseline: bool = Field(default=False)
    notes_md: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    registered_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class Revision(SQLModel, table=True):
    __tablename__ = "revisions"
    __table_args__ = (
        UniqueConstraint("entity_kind", "entity_id", "version", name="uq_revisions_entity_version"),
        CheckConstraint("version >= 1", name="ck_revisions_version"),
        CheckConstraint(
            "entity_kind IN ("
            "'raw_requirement', 'prd_item', 'ui_spec', "
            "'system_design', 'dev_task', 'test_case')",
            name="ck_revisions_entity_kind",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    entity_kind: str = Field(max_length=32, index=True)
    entity_id: UUID = Field(index=True)
    version: int
    title: str = Field(max_length=300)
    body_md: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    author_id: UUID = Field(foreign_key="users.id")
    change_note: str = Field(default="", max_length=500)
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )


class TraceLink(SQLModel, table=True):
    __tablename__ = "trace_links"
    __table_args__ = (
        UniqueConstraint(
            "from_kind",
            "from_id",
            "to_kind",
            "to_id",
            "rel",
            name="uq_trace_links_edge",
        ),
        CheckConstraint(
            "rel IN ("
            "'derives', 'specifies', 'constrains', 'designs', "
            "'implements', 'verifies', 'reports', 'addresses')",
            name="ck_trace_links_rel",
        ),
        CheckConstraint(
            "from_kind IN ("
            "'raw_requirement', 'prd_item', 'ui_spec', "
            "'system_design', 'dev_task', 'test_case')",
            name="ck_trace_links_from_kind",
        ),
        CheckConstraint(
            "to_kind IN ("
            "'raw_requirement', 'prd_item', 'ui_spec', "
            "'system_design', 'dev_task', 'test_case')",
            name="ck_trace_links_to_kind",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    project_id: UUID = Field(foreign_key="projects.id", index=True)
    from_kind: str = Field(max_length=32)
    from_id: UUID
    to_kind: str = Field(max_length=32)
    to_id: UUID
    rel: str = Field(max_length=32)
    created_by: UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
