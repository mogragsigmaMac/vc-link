"""TestRun submission and reports. The only path that can mark a TestCase passed."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import Project, TestCase, TestFeedback, TestRun, TestRunResult
from vcl.domain.clock import utcnow
from vcl.domain.enums import EntityKind, RefIntent, RunResult, TraceRel
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.domain.test_runs import CaseResultDraft, RunDraft
from vcl.services.access import require_project, user_name
from vcl.services.audit import audit_as
from vcl.services.builds import baseline_for, build_ref_of, require_build
from vcl.services.codes import next_code
from vcl.services.evidence import claim_evidence, evidence_of, lock_evidence
from vcl.services.links import linked_to
from vcl.services.locking import find_by_idempotency_key, lock_row
from vcl.services.refs import resolve_ref


def submit_test_run(
    session: Session, principal: Principal, *, project_key: str, draft: RunDraft
) -> dict[str, Any]:
    require_operation(principal, Operation.SUBMIT_TEST_RUN)
    project = require_project(session, principal, project_key, write=True)
    earlier = find_by_idempotency_key(session, TestRun, project.id, draft.idempotency_key)
    if earlier is not None:
        return _with_resolved(session, earlier) | {"created": False}

    build = require_build(session, project.id, draft.build_ref)
    baseline = baseline_for(session, project.id, draft.baseline_ref)
    locked = lock_evidence(
        session,
        project.id,
        [*draft.evidence_ids, *(ref for item in draft.results for ref in item.evidence_ids)],
    )
    claimed: dict[UUID, str] = {}
    run_evidence = claim_evidence(
        session, locked, draft.evidence_ids, owner="the test run", required=True, claimed=claimed
    )
    if not draft.results:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "results: a test run needs at least one case result",
            hint='Example: "results": [{"test_case": "TC-014", "result": "passed"}]',
        )
    cases = _resolve_cases(session, principal, project, draft.results)

    run = TestRun(
        project_id=project.id,
        code=next_code(session, project.id, EntityKind.TEST_RUN),
        build_id=build.id,
        baseline_build_id=baseline.id if baseline is not None else None,
        summary_md=draft.summary_md,
        submitted_by=principal.user.id,
        idempotency_key=draft.idempotency_key,
    )
    session.add(run)
    session.flush()
    for evidence in run_evidence:
        evidence.test_run_id = run.id
        session.add(evidence)

    # Lock cases in id order so two overlapping runs cannot deadlock.
    for case_id in sorted(case.id for case, _ in cases):
        lock_row(session, TestCase, case_id)
    for case, item in cases:
        case_evidence = claim_evidence(
            session,
            locked,
            item.evidence_ids,
            owner=f"the {item.result.value} result of {case.code}",
            required=item.result != RunResult.PASSED,
            claimed=claimed,
        )
        result = TestRunResult(
            test_run_id=run.id,
            test_case_id=case.id,
            result=item.result.value,
            note_md=item.note_md,
        )
        session.add(result)
        session.flush()
        for evidence in case_evidence:
            evidence.test_run_result_id = result.id
            session.add(evidence)
        case.last_result = item.result.value
        case.last_run_id = run.id
        case.updated_at = utcnow()
        session.add(case)
    session.flush()
    outcome = ", ".join(f"{case.code}={item.result.value}" for case, item in cases)
    audit_as(
        session,
        principal,
        project_id=project.id,
        action="test_run.submit",
        summary=f"submitted {run.code} on {build.build_ref}: {outcome}",
        target_kind=EntityKind.TEST_RUN,
        target_id=run.id,
    )
    return _with_resolved(session, run) | {"created": True}


def list_test_runs(session: Session, principal: Principal, *, project_key: str) -> dict[str, Any]:
    require_operation(principal, Operation.READ_REPORTS)
    project = require_project(session, principal, project_key)
    rows = session.exec(
        select(TestRun)
        .where(TestRun.project_id == project.id)
        .order_by(col(TestRun.created_at).desc(), col(TestRun.code).desc())
    ).all()
    return {"project": project.key, "test_runs": [summarize_run(session, row) for row in rows]}


def get_test_run(
    session: Session, principal: Principal, *, project_key: str, ref: str
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_REPORTS)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=ref,
        kind=EntityKind.TEST_RUN.value,
        intent=RefIntent.READ,
    )
    run = session.get(TestRun, UUID(resolved.candidate.entity_id))
    if run is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"test run {ref} was not found")
    return _report(session, run) | {"resolved": resolved.metadata()}


def summarize_run(session: Session, run: TestRun) -> dict[str, Any]:
    results = session.exec(
        select(TestRunResult.result).where(TestRunResult.test_run_id == run.id)
    ).all()
    project = session.get(Project, run.project_id)
    return {
        "id": str(run.id),
        "kind": EntityKind.TEST_RUN.value,
        "project": project.key if project is not None else None,
        "code": run.code,
        "build_ref": build_ref_of(session, run.build_id),
        "baseline_ref": build_ref_of(session, run.baseline_build_id),
        "summary_md": run.summary_md,
        "counts": {item.value: list(results).count(item.value) for item in RunResult},
        "submitted_by": user_name(session, run.submitted_by),
        "created_at": run.created_at.isoformat(),
    }


def latest_result(session: Session, case: TestCase) -> dict[str, Any] | None:
    """What the most recent run containing this case reported for it."""
    if case.last_run_id is None:
        return None
    run = session.get(TestRun, case.last_run_id)
    result = session.exec(
        select(TestRunResult).where(
            TestRunResult.test_run_id == case.last_run_id, TestRunResult.test_case_id == case.id
        )
    ).first()
    if run is None or result is None:
        return None
    return {
        "test_case": case.code,
        "test_run": run.code,
        "build_ref": build_ref_of(session, run.build_id),
        "result": result.result,
        "note_md": result.note_md,
        "evidence": [item["code"] for item in evidence_of(session, test_run_result_id=result.id)],
        "created_at": run.created_at.isoformat(),
    }


def _resolve_cases(
    session: Session, principal: Principal, project: Project, results: list[CaseResultDraft]
) -> list[tuple[TestCase, CaseResultDraft]]:
    cases: list[tuple[TestCase, CaseResultDraft]] = []
    seen: set[UUID] = set()
    for item in results:
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=item.test_case,
            kind=EntityKind.TEST_CASE.value,
            intent=RefIntent.WRITE,
        )
        case = session.get(TestCase, UUID(resolved.candidate.entity_id))
        if case is None:
            raise DomainError(ErrorCode.NOT_FOUND, f"test case {item.test_case} was not found")
        if case.id in seen:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                f"results: {case.code} is listed more than once",
                hint="Report each test case once per run.",
            )
        seen.add(case.id)
        cases.append((case, item))
    return cases


def _with_resolved(session: Session, run: TestRun) -> dict[str, Any]:
    return _report(session, run) | {
        "resolved": {
            "ref": run.code,
            "code": run.code,
            "title": run.code,
            "match": "code",
            "kind": EntityKind.TEST_RUN.value,
        }
    }


def _report(session: Session, run: TestRun) -> dict[str, Any]:
    rows = session.exec(
        select(TestRunResult, TestCase)
        .join(TestCase, col(TestCase.id) == col(TestRunResult.test_case_id))
        .where(TestRunResult.test_run_id == run.id)
        .order_by(col(TestCase.code))
    ).all()
    results = [
        {
            "test_case": case.code,
            "title": case.title,
            "result": result.result,
            "note_md": result.note_md,
            "evidence": evidence_of(session, test_run_result_id=result.id),
        }
        for result, case in rows
    ]
    feedback_ids = linked_to(
        session, (EntityKind.TEST_RUN, run.id), TraceRel.REPORTS, EntityKind.TEST_FEEDBACK
    )
    feedback = session.exec(
        select(TestFeedback)
        .where(col(TestFeedback.id).in_(feedback_ids))
        .order_by(col(TestFeedback.code))
    ).all()
    return summarize_run(session, run) | {
        "results": results,
        "evidence": evidence_of(session, test_run_id=run.id),
        "feedback": [
            {
                "code": row.code,
                "title": row.title,
                "status": row.status,
                "category": row.category,
                "severity": row.severity,
            }
            for row in feedback
        ],
    }
