"""Illegal states the database itself must refuse, and code allocation under load."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session
from tests.qa_team import QaTeam

from vcl.adapters.api.app import app
from vcl.adapters.api.deps import get_session
from vcl.adapters.api.qa import router as qa_router
from vcl.domain.enums import EntityKind
from vcl.domain.trace_rules import points_downstream


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        ("UPDATE test_feedbacks SET status = 'duplicate'", "ck_test_feedbacks_duplicate"),
        ("UPDATE test_feedbacks SET status = 'rejected'", "ck_test_feedbacks_rejected"),
        (
            "UPDATE test_feedbacks SET status = 'rejected', reject_reason = ' '",
            "ck_test_feedbacks_rejected",
        ),
        ("UPDATE test_feedbacks SET status = 'submitted'", "ck_test_feedbacks_status"),
        ("UPDATE test_feedbacks SET status = 'routed_dev'", "ck_test_feedbacks_status"),
        ("UPDATE test_feedbacks SET status = 'verified'", "ck_test_feedbacks_verify_build"),
        ("UPDATE test_feedback_targets SET target_kind = 'dev_task'", "targets_kind"),
        ("UPDATE dev_tasks SET origin = 'feedback'", "dev_tasks"),
        (
            "UPDATE dev_tasks SET source_feedback_id = (SELECT id FROM test_feedbacks)",
            "dev_tasks",
        ),
        ("UPDATE impact_flags SET acked_at = now()", "ck_impact_flags_acked_resolution"),
        (
            "UPDATE impact_flags SET acked_at = now(), resolution = 'no_code_change'",
            "ck_impact_flags_reason",
        ),
        (
            "UPDATE trace_links SET rel = 'reports' WHERE to_kind <> 'test_feedback'",
            "ck_trace_links_rel_ends",
        ),
    ],
)
def test_illegal_states_are_refused(
    qa_team: QaTeam, session: Session, statement: str, constraint: str
) -> None:
    codes = qa_team.chain()
    qa_team.feedback(category="prd_design", targets=[codes["prd"]])
    with pytest.raises(IntegrityError, match=constraint):
        session.execute(text(statement))
    session.rollback()


def test_concurrent_creates_get_distinct_codes(qa_team: QaTeam) -> None:
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda number: qa_team.task(f"Task {number}"), range(24)))
    assert sorted(codes) == [f"TASK-{number:03d}" for number in range(1, 25)]


def test_every_route_commits_before_it_responds() -> None:
    """The default dependency scope commits after the response, so a write could fail unseen."""
    routes = [route for route in (*app.routes, *qa_router.routes) if isinstance(route, APIRoute)]
    sessions = [
        (route.path, dependency.scope)
        for route in routes
        for dependency in route.dependant.dependencies
        if dependency.call is get_session
    ]
    assert len(sessions) > 40
    assert [path for path, scope in sessions if scope != "function"] == []


def test_malformed_requests_use_the_standard_error_format(qa_team: QaTeam) -> None:
    error = qa_team.refuse(
        "qa", "/test-runs", "VALIDATION_ERROR", results=[{"test_case": "TC-1", "result": "ok"}]
    )
    assert "build_ref: Field required" in error["message"]
    assert "results.0.result: " in error["message"]
    assert error["hint"]


def test_chain_order_decides_which_end_is_downstream() -> None:
    assert points_downstream(EntityKind.PRD_ITEM, EntityKind.SYSTEM_DESIGN)
    assert not points_downstream(EntityKind.DEV_TASK, EntityKind.SYSTEM_DESIGN)
    assert not points_downstream(EntityKind.TEST_CASE, EntityKind.PRD_ITEM)
    assert points_downstream(EntityKind.PRD_ITEM, EntityKind.PRD_ITEM)
