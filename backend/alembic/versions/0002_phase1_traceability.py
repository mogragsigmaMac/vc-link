"""Phase 1 traceability chain, revisions, builds, and code counters.

Revision ID: 0002_phase1_traceability
Revises: 0001_phase0_identity
Create Date: 2026-12-31 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase1_traceability"
down_revision: str | None = "0001_phase0_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND_CHECK = (
    "entity_kind IN ("
    "'raw_requirement', 'prd_item', 'ui_spec', "
    "'system_design', 'dev_task', 'test_case')"
)
_FROM_KIND_CHECK = (
    "from_kind IN ("
    "'raw_requirement', 'prd_item', 'ui_spec', "
    "'system_design', 'dev_task', 'test_case')"
)
_TO_KIND_CHECK = (
    "to_kind IN ("
    "'raw_requirement', 'prd_item', 'ui_spec', "
    "'system_design', 'dev_task', 'test_case')"
)


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "code_counters",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("next_value", sa.Integer(), nullable=False),
        sa.CheckConstraint("next_value >= 1", name="ck_code_counters_next_value"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("project_id", "entity_kind"),
        sa.UniqueConstraint("project_id", "entity_kind", name="uq_code_counters_project_kind"),
    )

    op.create_table(
        "raw_requirements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('captured', 'accepted', 'rejected', 'superseded')",
            name="ck_raw_requirements_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_raw_requirements_version"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_raw_requirements_project_code"),
    )
    op.create_index("ix_raw_requirements_project_id", "raw_requirements", ["project_id"])
    op.create_index("ix_raw_requirements_code", "raw_requirements", ["code"])

    op.create_table(
        "prd_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("acceptance_md", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'needs_revision', 'superseded')",
            name="ck_prd_items_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_prd_items_version"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_prd_items_project_code"),
    )
    op.create_index("ix_prd_items_project_id", "prd_items", ["project_id"])
    op.create_index("ix_prd_items_code", "prd_items", ["code"])

    op.create_table(
        "ui_specs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("prd_item_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'needs_revision', 'superseded')",
            name="ck_ui_specs_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_ui_specs_version"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["prd_item_id"], ["prd_items.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_ui_specs_project_code"),
    )
    op.create_index("ix_ui_specs_project_id", "ui_specs", ["project_id"])
    op.create_index("ix_ui_specs_prd_item_id", "ui_specs", ["prd_item_id"])
    op.create_index("ix_ui_specs_code", "ui_specs", ["code"])

    op.create_table(
        "ui_spec_images",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ui_spec_id", sa.Uuid(), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("caption", sa.String(length=300), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("sort_order >= 0", name="ck_ui_spec_images_sort_order"),
        sa.ForeignKeyConstraint(["ui_spec_id"], ["ui_specs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ui_spec_images_ui_spec_id", "ui_spec_images", ["ui_spec_id"])

    op.create_table(
        "system_designs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "kind IN ('architecture', 'module', 'api_contract', 'data_model', 'ui_token_mapping')",
            name="ck_system_designs_kind",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'needs_revision', 'superseded')",
            name="ck_system_designs_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_system_designs_version"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_system_designs_project_code"),
    )
    op.create_index("ix_system_designs_project_id", "system_designs", ["project_id"])
    op.create_index("ix_system_designs_code", "system_designs", ["code"])

    op.create_table(
        "dev_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), nullable=True),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("source_feedback_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("origin IN ('planned', 'feedback')", name="ck_dev_tasks_origin"),
        sa.CheckConstraint(
            "status IN ('todo', 'in_progress', 'blocked', 'in_review', 'done', 'cancelled')",
            name="ck_dev_tasks_status",
        ),
        sa.CheckConstraint(
            "(origin = 'planned' AND source_feedback_id IS NULL) OR "
            "(origin = 'feedback' AND source_feedback_id IS NOT NULL)",
            name="ck_dev_tasks_origin_feedback",
        ),
        sa.CheckConstraint("version >= 1", name="ck_dev_tasks_version"),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_dev_tasks_project_code"),
    )
    op.create_index("ix_dev_tasks_project_id", "dev_tasks", ["project_id"])
    op.create_index("ix_dev_tasks_assignee_id", "dev_tasks", ["assignee_id"])
    op.create_index("ix_dev_tasks_code", "dev_tasks", ["code"])

    op.create_table(
        "test_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("steps_md", sa.Text(), server_default="", nullable=False),
        sa.Column("expected_md", sa.Text(), server_default="", nullable=False),
        sa.Column("last_result", sa.String(length=16), nullable=False),
        sa.Column("last_run_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'deprecated')",
            name="ck_test_cases_status",
        ),
        sa.CheckConstraint(
            "last_result IN ('untested', 'passed', 'failed', 'blocked')",
            name="ck_test_cases_last_result",
        ),
        sa.CheckConstraint(
            "last_result <> 'passed' OR last_run_id IS NOT NULL",
            name="ck_test_cases_passed_requires_run",
        ),
        sa.CheckConstraint("version >= 1", name="ck_test_cases_version"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_test_cases_project_code"),
    )
    op.create_index("ix_test_cases_project_id", "test_cases", ["project_id"])
    op.create_index("ix_test_cases_code", "test_cases", ["code"])

    op.create_table(
        "builds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("build_ref", sa.String(length=200), nullable=False),
        sa.Column("env_url", sa.String(length=500), nullable=True),
        sa.Column("is_baseline", sa.Boolean(), nullable=False),
        sa.Column("notes_md", sa.Text(), server_default="", nullable=False),
        sa.Column("registered_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["registered_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "build_ref", name="uq_builds_project_build_ref"),
    )
    op.create_index("ix_builds_project_id", "builds", ["project_id"])
    op.create_index(
        "uq_builds_one_baseline_per_project",
        "builds",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("is_baseline IS TRUE"),
    )

    op.create_table(
        "revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("body_md", sa.Text(), server_default="", nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("change_note", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1", name="ck_revisions_version"),
        sa.CheckConstraint(_KIND_CHECK, name="ck_revisions_entity_kind"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "entity_kind",
            "entity_id",
            "version",
            name="uq_revisions_entity_version",
        ),
    )
    op.create_index("ix_revisions_entity_kind", "revisions", ["entity_kind"])
    op.create_index("ix_revisions_entity_id", "revisions", ["entity_id"])

    op.create_table(
        "trace_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("from_kind", sa.String(length=32), nullable=False),
        sa.Column("from_id", sa.Uuid(), nullable=False),
        sa.Column("to_kind", sa.String(length=32), nullable=False),
        sa.Column("to_id", sa.Uuid(), nullable=False),
        sa.Column("rel", sa.String(length=32), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "rel IN ("
            "'derives', 'specifies', 'constrains', 'designs', "
            "'implements', 'verifies', 'reports', 'addresses')",
            name="ck_trace_links_rel",
        ),
        sa.CheckConstraint(_FROM_KIND_CHECK, name="ck_trace_links_from_kind"),
        sa.CheckConstraint(_TO_KIND_CHECK, name="ck_trace_links_to_kind"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "from_kind",
            "from_id",
            "to_kind",
            "to_id",
            "rel",
            name="uq_trace_links_edge",
        ),
    )
    op.create_index("ix_trace_links_project_id", "trace_links", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_trace_links_project_id", table_name="trace_links")
    op.drop_table("trace_links")
    op.drop_index("ix_revisions_entity_id", table_name="revisions")
    op.drop_index("ix_revisions_entity_kind", table_name="revisions")
    op.drop_table("revisions")
    op.drop_index("uq_builds_one_baseline_per_project", table_name="builds")
    op.drop_index("ix_builds_project_id", table_name="builds")
    op.drop_table("builds")
    op.drop_index("ix_test_cases_code", table_name="test_cases")
    op.drop_index("ix_test_cases_project_id", table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_index("ix_dev_tasks_code", table_name="dev_tasks")
    op.drop_index("ix_dev_tasks_assignee_id", table_name="dev_tasks")
    op.drop_index("ix_dev_tasks_project_id", table_name="dev_tasks")
    op.drop_table("dev_tasks")
    op.drop_index("ix_system_designs_code", table_name="system_designs")
    op.drop_index("ix_system_designs_project_id", table_name="system_designs")
    op.drop_table("system_designs")
    op.drop_index("ix_ui_spec_images_ui_spec_id", table_name="ui_spec_images")
    op.drop_table("ui_spec_images")
    op.drop_index("ix_ui_specs_code", table_name="ui_specs")
    op.drop_index("ix_ui_specs_prd_item_id", table_name="ui_specs")
    op.drop_index("ix_ui_specs_project_id", table_name="ui_specs")
    op.drop_table("ui_specs")
    op.drop_index("ix_prd_items_code", table_name="prd_items")
    op.drop_index("ix_prd_items_project_id", table_name="prd_items")
    op.drop_table("prd_items")
    op.drop_index("ix_raw_requirements_code", table_name="raw_requirements")
    op.drop_index("ix_raw_requirements_project_id", table_name="raw_requirements")
    op.drop_table("raw_requirements")
    op.drop_table("code_counters")
