"""Phase 2 evidence, test runs, feedback state machine, and impact flags.

Revision ID: 0003_phase2_qa_loop
Revises: 0002_phase1_traceability
Create Date: 2026-12-31 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0003_phase2_qa_loop"
down_revision: str | None = "0002_phase1_traceability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ARTIFACT_KINDS = (
    "'raw_requirement', 'prd_item', 'ui_spec', 'system_design', 'dev_task', 'test_case'"
)
_REL_ENDS_CHECK = (
    "CASE rel "
    "WHEN 'reports' THEN from_kind IN ('test_run', 'test_case') "
    "AND to_kind = 'test_feedback' "
    "WHEN 'addresses' THEN from_kind = 'dev_task' AND to_kind = 'test_feedback' "
    "ELSE from_kind <> 'test_run' AND to_kind <> 'test_feedback' END"
)


def upgrade() -> None:
    op.create_table(
        "test_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("build_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_build_id", sa.Uuid(), nullable=True),
        sa.Column("summary_md", sa.Text(), server_default="", nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["baseline_build_id"], ["builds.id"]),
        sa.ForeignKeyConstraint(["build_id"], ["builds.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_test_runs_project_code"),
        sa.UniqueConstraint("project_id", "idempotency_key", name="uq_test_runs_idempotency"),
    )
    op.create_index("ix_test_runs_project_id", "test_runs", ["project_id"])

    op.create_table(
        "test_run_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("test_run_id", sa.Uuid(), nullable=False),
        sa.Column("test_case_id", sa.Uuid(), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("note_md", sa.Text(), server_default="", nullable=False),
        sa.CheckConstraint(
            "result IN ('passed', 'failed', 'blocked')", name="ck_test_run_results_result"
        ),
        sa.ForeignKeyConstraint(["test_case_id"], ["test_cases.id"]),
        sa.ForeignKeyConstraint(["test_run_id"], ["test_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("test_run_id", "test_case_id", name="uq_test_run_results_case"),
    )
    op.create_index("ix_test_run_results_test_case_id", "test_run_results", ["test_case_id"])

    op.create_table(
        "test_feedbacks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("baseline", sa.String(length=16), nullable=False),
        sa.Column("build_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_build_id", sa.Uuid(), nullable=True),
        sa.Column("verify_build_id", sa.Uuid(), nullable=True),
        sa.Column("repro_steps", JSONB(), nullable=False),
        sa.Column("expected", sa.Text(), nullable=False),
        sa.Column("actual", sa.Text(), nullable=False),
        sa.Column("duplicate_of_id", sa.Uuid(), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("test_case_id", sa.Uuid(), nullable=True),
        sa.Column("test_run_id", sa.Uuid(), nullable=True),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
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
        sa.CheckConstraint(
            "(status = 'duplicate') = (duplicate_of_id IS NOT NULL)",
            name="ck_test_feedbacks_duplicate",
        ),
        sa.CheckConstraint(
            "(status = 'rejected') = (reject_reason IS NOT NULL) AND btrim(reject_reason) <> ''",
            name="ck_test_feedbacks_rejected",
        ),
        sa.CheckConstraint(
            "CASE status "
            "WHEN 'submitted' THEN category = 'unclassified' "
            "WHEN 'routed_pm' THEN category = 'prd_design' "
            "WHEN 'routed_dev' THEN category = 'code_impl' "
            "WHEN 'fixed' THEN category <> 'unclassified' "
            "WHEN 'verified' THEN category <> 'unclassified' "
            "WHEN 'reopened' THEN category <> 'unclassified' "
            "WHEN 'duplicate' THEN true "
            "WHEN 'rejected' THEN true "
            "ELSE false END",
            name="ck_test_feedbacks_status",
        ),
        sa.CheckConstraint(
            "baseline IN ('new', 'pre_existing')", name="ck_test_feedbacks_baseline"
        ),
        sa.CheckConstraint(
            "category IN ('unclassified', 'prd_design', 'code_impl')",
            name="ck_test_feedbacks_category",
        ),
        sa.CheckConstraint(
            "jsonb_array_length(repro_steps) > 0 AND btrim(expected) <> '' AND btrim(actual) <> ''",
            name="ck_test_feedbacks_description",
        ),
        sa.CheckConstraint(
            "severity IN ('high', 'medium', 'low')", name="ck_test_feedbacks_severity"
        ),
        sa.CheckConstraint(
            "status NOT IN ('verified', 'reopened') OR verify_build_id IS NOT NULL",
            name="ck_test_feedbacks_verify_build",
        ),
        sa.CheckConstraint("duplicate_of_id <> id", name="ck_test_feedbacks_not_own_duplicate"),
        sa.CheckConstraint("version >= 1", name="ck_test_feedbacks_version"),
        sa.ForeignKeyConstraint(["baseline_build_id"], ["builds.id"]),
        sa.ForeignKeyConstraint(["build_id"], ["builds.id"]),
        sa.ForeignKeyConstraint(["duplicate_of_id"], ["test_feedbacks.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["test_case_id"], ["test_cases.id"]),
        sa.ForeignKeyConstraint(["test_run_id"], ["test_runs.id"]),
        sa.ForeignKeyConstraint(["verify_build_id"], ["builds.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "category", name="uq_test_feedbacks_id_category"),
        sa.UniqueConstraint("project_id", "code", name="uq_test_feedbacks_project_code"),
        sa.UniqueConstraint("project_id", "idempotency_key", name="uq_test_feedbacks_idempotency"),
    )
    op.create_index("ix_test_feedbacks_project_id", "test_feedbacks", ["project_id"])
    op.create_index("ix_test_feedbacks_test_run_id", "test_feedbacks", ["test_run_id"])

    op.create_table(
        "test_feedback_targets",
        sa.Column("feedback_id", sa.Uuid(), nullable=False),
        sa.Column("target_kind", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("routed_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(category = 'prd_design' AND target_kind IN ('prd_item', 'ui_spec')) "
            "OR (category = 'code_impl' AND target_kind IN ('system_design', 'dev_task'))",
            name="ck_test_feedback_targets_kind",
        ),
        sa.CheckConstraint("routed_version >= 1", name="ck_test_feedback_targets_version"),
        sa.ForeignKeyConstraint(
            ["feedback_id", "category"],
            ["test_feedbacks.id", "test_feedbacks.category"],
            name="fk_test_feedback_targets_feedback_category",
        ),
        sa.PrimaryKeyConstraint("feedback_id", "target_kind", "target_id"),
    )

    op.create_table(
        "evidences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("test_run_id", sa.Uuid(), nullable=True),
        sa.Column("test_run_result_id", sa.Uuid(), nullable=True),
        sa.Column("feedback_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('screenshot', 'log', 'recording', 'output')", name="ck_evidences_kind"
        ),
        sa.CheckConstraint(
            "num_nonnulls(test_run_id, test_run_result_id, feedback_id) <= 1",
            name="ck_evidences_single_owner",
        ),
        sa.CheckConstraint("size > 0", name="ck_evidences_size"),
        sa.ForeignKeyConstraint(["feedback_id"], ["test_feedbacks.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["test_run_id"], ["test_runs.id"]),
        sa.ForeignKeyConstraint(["test_run_result_id"], ["test_run_results.id"]),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_evidences_project_code"),
    )
    op.create_index("ix_evidences_feedback_id", "evidences", ["feedback_id"])
    op.create_index("ix_evidences_project_id", "evidences", ["project_id"])
    op.create_index("ix_evidences_test_run_id", "evidences", ["test_run_id"])
    op.create_index("ix_evidences_test_run_result_id", "evidences", ["test_run_result_id"])

    op.create_table(
        "impact_flags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("source_kind", sa.String(length=16), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("resolution", sa.String(length=16), nullable=True),
        sa.Column("resolution_reason", sa.Text(), nullable=True),
        sa.Column("acked_by", sa.Uuid(), nullable=True),
        sa.Column("acked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "entity_kind IN ('prd_item', 'ui_spec', 'system_design', 'dev_task', 'test_case')",
            name="ck_impact_flags_entity_kind",
        ),
        sa.CheckConstraint(
            "resolution IN ('no_code_change', 'linked_tasks')", name="ck_impact_flags_resolution"
        ),
        sa.CheckConstraint(
            "resolution IS DISTINCT FROM 'no_code_change' "
            "OR (resolution_reason IS NOT NULL AND btrim(resolution_reason) <> '')",
            name="ck_impact_flags_reason",
        ),
        sa.CheckConstraint(
            "source_kind IN ('feedback', 'revision')", name="ck_impact_flags_source"
        ),
        sa.CheckConstraint(
            "(acked_at IS NULL) = (resolution IS NULL)", name="ck_impact_flags_acked_resolution"
        ),
        sa.ForeignKeyConstraint(["acked_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "code", name="uq_impact_flags_project_code"),
        sa.UniqueConstraint(
            "source_kind",
            "source_id",
            "source_version",
            "entity_kind",
            "entity_id",
            name="uq_impact_flags_source_entity",
        ),
    )
    op.create_index("ix_impact_flags_entity", "impact_flags", ["entity_kind", "entity_id"])
    op.create_index("ix_impact_flags_project_id", "impact_flags", ["project_id"])

    op.create_table(
        "impact_flag_tasks",
        sa.Column("impact_flag_id", sa.Uuid(), nullable=False),
        sa.Column("dev_task_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["dev_task_id"], ["dev_tasks.id"]),
        sa.ForeignKeyConstraint(["impact_flag_id"], ["impact_flags.id"]),
        sa.PrimaryKeyConstraint("impact_flag_id", "dev_task_id"),
    )

    op.create_index(
        "uq_dev_tasks_source_feedback", "dev_tasks", ["source_feedback_id"], unique=True
    )
    op.create_foreign_key(
        "fk_dev_tasks_source_feedback",
        "dev_tasks",
        "test_feedbacks",
        ["source_feedback_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_test_cases_last_run", "test_cases", "test_runs", ["last_run_id"], ["id"]
    )

    _replace_kind_check("from_kind", f"{_ARTIFACT_KINDS}, 'test_run'")
    _replace_kind_check("to_kind", f"{_ARTIFACT_KINDS}, 'test_feedback'")
    # Phase 1 accepted reports and addresses between any two artifacts. NOT VALID keeps those
    # rows and still checks every new one.
    op.create_check_constraint(
        "ck_trace_links_rel_ends", "trace_links", _REL_ENDS_CHECK, postgresql_not_valid=True
    )


def downgrade() -> None:
    op.drop_constraint("ck_trace_links_rel_ends", "trace_links", type_="check")
    op.execute("DELETE FROM trace_links WHERE from_kind = 'test_run' OR to_kind = 'test_feedback'")
    _replace_kind_check("from_kind", _ARTIFACT_KINDS)
    _replace_kind_check("to_kind", _ARTIFACT_KINDS)

    op.drop_constraint("fk_test_cases_last_run", "test_cases", type_="foreignkey")
    op.execute(
        "UPDATE test_cases SET last_result = 'untested', last_run_id = NULL "
        "WHERE last_run_id IS NOT NULL"
    )
    op.drop_constraint("fk_dev_tasks_source_feedback", "dev_tasks", type_="foreignkey")
    op.drop_index("uq_dev_tasks_source_feedback", table_name="dev_tasks")
    op.execute(
        "UPDATE dev_tasks SET origin = 'planned', source_feedback_id = NULL "
        "WHERE origin = 'feedback'"
    )
    op.execute(
        "DELETE FROM code_counters WHERE entity_kind IN "
        "('test_run', 'test_feedback', 'evidence', 'impact_flag')"
    )
    for table in (
        "impact_flag_tasks",
        "impact_flags",
        "evidences",
        "test_feedback_targets",
        "test_feedbacks",
        "test_run_results",
        "test_runs",
    ):
        op.drop_table(table)


def _replace_kind_check(column: str, kinds: str) -> None:
    name = f"ck_trace_links_{column}"
    op.drop_constraint(name, "trace_links", type_="check")
    op.create_check_constraint(name, "trace_links", f"{column} IN ({kinds})")
