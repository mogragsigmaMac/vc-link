"""TestFeedback state machine: submit, route, triage, resolve behind the gate, and verify."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import case, tuple_
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, delete, select

from vcl.db.models import (
    DevTask,
    ImpactFlag,
    ImpactFlagTask,
    Project,
    TestCase,
    TestFeedback,
    TestFeedbackTarget,
    TestRun,
    User,
)
from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.clock import utcnow
from vcl.domain.enums import (
    DevTaskOrigin,
    DevTaskStatus,
    EntityKind,
    FeedbackBaseline,
    FeedbackCategory,
    FeedbackStatus,
    ImpactSource,
    PrdItemStatus,
    RefIntent,
    Severity,
    TraceRel,
    UserRole,
    UserStatus,
    VerifyResult,
)
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.feedback import (
    IN_FIX,
    OPEN,
    ROUTED_STATUS,
    TARGET_KINDS,
    TRIAGEABLE,
    FeedbackDraft,
    MarkDuplicate,
    Reject,
    Routing,
    Triage,
    Unclassified,
    handler_role,
    next_action,
    require_status,
)
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.domain.refs import ResolvedRef
from vcl.services.access import require_project, user_name
from vcl.services.audit import audit_as
from vcl.services.builds import baseline_for, build_ref_of, require_build
from vcl.services.codes import next_code
from vcl.services.evidence import claim_evidence, evidence_of, lock_evidence
from vcl.services.impact import close_feedback_flags, from_feedback, raise_flags, serialize_flag
from vcl.services.links import Node, ensure_link, linked_from
from vcl.services.locking import find_by_idempotency_key, lock_row
from vcl.services.refs import load_entity, resolve_ref
from vcl.services.revisions import append_revision, current_body

_RESOLVE_OPERATION = {
    FeedbackCategory.PRD_DESIGN: Operation.RESOLVE_PM_FEEDBACK,
    FeedbackCategory.CODE_IMPL: Operation.RESOLVE_DEV_FEEDBACK,
}
_FINISHED = {DevTaskStatus.DONE.value, DevTaskStatus.CANCELLED.value}


def submit_test_feedback(
    session: Session, principal: Principal, *, project_key: str, draft: FeedbackDraft
) -> dict[str, Any]:
    require_operation(principal, Operation.SUBMIT_FEEDBACK)
    project = require_project(session, principal, project_key, write=True)
    earlier = find_by_idempotency_key(session, TestFeedback, project.id, draft.idempotency_key)
    if earlier is not None:
        return _response(session, earlier) | {"created": False}

    classification = draft.classification()
    build = require_build(session, project.id, draft.build_ref)
    baseline = baseline_for(session, project.id, draft.baseline_ref)
    evidence = claim_evidence(
        session,
        lock_evidence(session, project.id, draft.evidence_ids),
        draft.evidence_ids,
        owner="the feedback",
        required=True,
        claimed={},
    )
    targets: list[Node] = []
    status = FeedbackStatus.SUBMITTED
    if not isinstance(classification, Unclassified):
        targets = _resolve_targets(session, principal, project, classification)
        status = ROUTED_STATUS[classification.category]
    run_id = _optional_ref(session, principal, project, draft.test_run, EntityKind.TEST_RUN)
    case_id = _optional_ref(session, principal, project, draft.test_case, EntityKind.TEST_CASE)

    feedback = TestFeedback(
        project_id=project.id,
        code=next_code(session, project.id, EntityKind.TEST_FEEDBACK),
        title=draft.title,
        category=classification.category.value,
        status=status.value,
        severity=draft.severity.value,
        baseline=draft.baseline.value,
        build_id=build.id,
        baseline_build_id=baseline.id if baseline is not None else None,
        repro_steps=draft.repro_steps,
        expected=draft.expected,
        actual=draft.actual,
        test_case_id=case_id,
        test_run_id=run_id,
        submitted_by=principal.user.id,
        idempotency_key=draft.idempotency_key,
    )
    session.add(feedback)
    session.flush()
    for row in evidence:
        row.feedback_id = feedback.id
        session.add(row)
    for kind, source_id in ((EntityKind.TEST_RUN, run_id), (EntityKind.TEST_CASE, case_id)):
        if source_id is not None:
            ensure_link(
                session,
                principal,
                project.id,
                (kind, source_id),
                (EntityKind.TEST_FEEDBACK, feedback.id),
                TraceRel.REPORTS,
            )
    _audit(session, principal, feedback, "submit", f"submitted {feedback.code} {feedback.title}")
    if targets:
        _apply_routing(session, principal, feedback, targets)
    session.flush()
    return _response(session, feedback) | {"created": True}


def route_test_feedback(
    session: Session, principal: Principal, *, project_key: str, ref: str, routing: Routing
) -> dict[str, Any]:
    require_operation(principal, Operation.SUBMIT_FEEDBACK)
    project, feedback, resolved = _open_for_write(session, principal, project_key, ref)
    targets = _resolve_targets(session, principal, project, routing)
    changed = True
    if feedback.status == FeedbackStatus.SUBMITTED.value:
        _reclassify(session, principal, feedback, routing.category, targets)
    else:
        require_status(
            FeedbackStatus(feedback.status),
            IN_FIX | {FeedbackStatus.SUBMITTED},
            code=feedback.code,
            action="route",
        )
        if not _is_routed_to(session, feedback, routing.category, targets):
            raise DomainError(
                ErrorCode.INVALID_STATE,
                f"{feedback.code} is already routed as {feedback.category}",
                hint=(
                    f"The {_handler(feedback)} member handling it can change the category or "
                    "targets with vcl feedback triage."
                ),
                details={"status": feedback.status},
            )
        changed = False
        if routing.category == FeedbackCategory.CODE_IMPL:
            changed = _ensure_fix_task(session, principal, feedback, targets)
    return _response(session, feedback, resolved) | {"changed": changed}


def triage_test_feedback(
    session: Session, principal: Principal, *, project_key: str, ref: str, decision: Triage
) -> dict[str, Any]:
    require_operation(principal, Operation.TRIAGE_FEEDBACK)
    project, feedback, resolved = _open_for_write(session, principal, project_key, ref)
    require_status(FeedbackStatus(feedback.status), TRIAGEABLE, code=feedback.code, action="triage")
    handler = _handler(feedback)
    if principal.role not in {handler, UserRole.ADMIN}:
        raise DomainError(
            ErrorCode.FORBIDDEN,
            f"{feedback.code} is {feedback.status}, so role {handler} triages it; "
            f"you are {principal.role.value}",
            hint=f"Ask a {handler} member of the project.",
        )

    if isinstance(decision, MarkDuplicate):
        original = _duplicate_target(session, principal, project, feedback, decision)
        feedback.duplicate_of_id = original.id
        _close(session, principal, feedback, FeedbackStatus.DUPLICATE, f"of {original.code}")
    elif isinstance(decision, Reject):
        feedback.reject_reason = decision.reason
        _close(session, principal, feedback, FeedbackStatus.REJECTED, decision.reason)
    else:
        targets = _resolve_targets(session, principal, project, decision)
        if _is_routed_to(session, feedback, decision.category, targets):
            return _response(session, feedback, resolved) | {"changed": False}
        _undo_routing(session, principal, feedback, f"{feedback.code} was re-categorized")
        _reclassify(session, principal, feedback, decision.category, targets)
    return _response(session, feedback, resolved) | {"changed": True}


def resolve_test_feedback(
    session: Session, principal: Principal, *, project_key: str, ref: str
) -> dict[str, Any]:
    _, feedback, resolved = _open_for_write(session, principal, project_key, ref)
    category = FeedbackCategory(feedback.category)
    operation = _RESOLVE_OPERATION.get(category)
    if operation is not None:
        require_operation(principal, operation)
    require_status(FeedbackStatus(feedback.status), IN_FIX, code=feedback.code, action="resolve")
    unmet = (
        _prd_design_gate(session, feedback)
        if category == FeedbackCategory.PRD_DESIGN
        else _code_impl_gate(session, feedback)
    )
    if unmet:
        raise DomainError(
            ErrorCode.GATE_NOT_SATISFIED,
            f"{feedback.code} cannot be marked fixed: {len(unmet)} item(s) are not finished",
            hint="Finish every item under unmet, then resolve again.",
            details={"unmet": unmet},
        )
    _set_status(session, feedback, FeedbackStatus.FIXED)
    _audit(session, principal, feedback, "resolve", f"marked {feedback.code} fixed")
    return _response(session, feedback, resolved) | {"changed": True}


def verify_test_feedback(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    build_ref: str,
    evidence_ids: list[str],
    result: VerifyResult,
) -> dict[str, Any]:
    require_operation(principal, Operation.VERIFY_FEEDBACK)
    project, feedback, resolved = _open_for_write(session, principal, project_key, ref)
    require_status(
        FeedbackStatus(feedback.status),
        frozenset({FeedbackStatus.FIXED}),
        code=feedback.code,
        action="verify",
    )
    build = require_build(session, project.id, build_ref)
    evidence = claim_evidence(
        session,
        lock_evidence(session, project.id, evidence_ids),
        evidence_ids,
        owner="the verification",
        required=True,
        claimed={},
    )
    for row in evidence:
        row.feedback_id = feedback.id
        session.add(row)
    feedback.verify_build_id = build.id
    if result == VerifyResult.PASS:
        _set_status(session, feedback, FeedbackStatus.VERIFIED)
        close_feedback_flags(session, principal, feedback, f"{feedback.code} was verified")
    else:
        _set_status(session, feedback, FeedbackStatus.REOPENED)
    _audit(
        session,
        principal,
        feedback,
        "verify",
        f"verified {feedback.code} on {build.build_ref}: {result.value}, now {feedback.status}",
    )
    if result == VerifyResult.FAIL:
        _apply_routing(session, principal, feedback, _target_nodes(session, feedback))
    session.flush()
    return _response(session, feedback, resolved) | {"changed": True}


def get_test_feedback(
    session: Session, principal: Principal, *, project_key: str, ref: str
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_REPORTS)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=ref,
        kind=EntityKind.TEST_FEEDBACK.value,
        intent=RefIntent.READ,
    )
    feedback = load_entity(session, EntityKind.TEST_FEEDBACK, UUID(resolved.candidate.entity_id))
    return _response(session, feedback, resolved)


def list_test_feedback(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    status: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_REPORTS)
    project = require_project(session, principal, project_key)
    conditions: list[ColumnElement[bool]] = []
    if status is not None:
        conditions.append(col(TestFeedback.status) == _choice(FeedbackStatus, status, "status"))
    if category is not None:
        conditions.append(
            col(TestFeedback.category) == _choice(FeedbackCategory, category, "category")
        )
    return {
        "project": project.key,
        "feedback": feedback_summaries(session, project.id, *conditions),
    }


def feedback_summaries(
    session: Session, project_id: UUID, *conditions: ColumnElement[bool]
) -> list[dict[str, Any]]:
    """New problems before pre-existing ones, then by severity, then newest first."""
    rows = session.exec(
        select(TestFeedback)
        .where(TestFeedback.project_id == project_id, *conditions)
        .order_by(
            case((col(TestFeedback.baseline) == FeedbackBaseline.NEW.value, 0), else_=1),
            case(
                {item.value: rank for rank, item in enumerate(Severity)},
                value=col(TestFeedback.severity),
            ),
            col(TestFeedback.created_at).desc(),
            col(TestFeedback.code).desc(),
        )
    ).all()
    return [summarize_feedback(session, row) for row in rows]


def summarize_feedback(session: Session, feedback: TestFeedback) -> dict[str, Any]:
    project = session.get(Project, feedback.project_id)
    status = FeedbackStatus(feedback.status)
    handler = handler_role(status, FeedbackCategory(feedback.category))
    return {
        "id": str(feedback.id),
        "kind": EntityKind.TEST_FEEDBACK.value,
        "project": project.key if project is not None else None,
        "code": feedback.code,
        "title": feedback.title,
        "category": feedback.category,
        "status": feedback.status,
        "severity": feedback.severity,
        "baseline": feedback.baseline,
        "handler_role": handler.value if handler is not None else None,
        "next_action": next_action(status),
        "targets": _serialize_targets(session, feedback),
        "build_ref": build_ref_of(session, feedback.build_id),
        "version": feedback.version,
        "submitted_by": user_name(session, feedback.submitted_by),
        "created_at": feedback.created_at.isoformat(),
        "updated_at": feedback.updated_at.isoformat(),
    }


def is_open() -> ColumnElement[bool]:
    return col(TestFeedback.status).in_([item.value for item in OPEN])


def awaiting(role: UserRole) -> ColumnElement[bool]:
    """Open feedback whose next step belongs to this role."""
    return tuple_(col(TestFeedback.status), col(TestFeedback.category)).in_(
        [
            (status.value, category.value)
            for status in OPEN
            for category in FeedbackCategory
            if handler_role(status, category) == role
        ]
    )


def _response(
    session: Session, feedback: TestFeedback, resolved: ResolvedRef | None = None
) -> dict[str, Any]:
    session.flush()
    flags = session.exec(
        select(ImpactFlag).where(*from_feedback(feedback)).order_by(col(ImpactFlag.code))
    ).all()
    duplicate = (
        session.get(TestFeedback, feedback.duplicate_of_id) if feedback.duplicate_of_id else None
    )
    run = session.get(TestRun, feedback.test_run_id) if feedback.test_run_id else None
    test_case = session.get(TestCase, feedback.test_case_id) if feedback.test_case_id else None
    metadata = (
        resolved.metadata()
        if resolved is not None
        else {
            "ref": feedback.code,
            "code": feedback.code,
            "title": feedback.title,
            "match": "code",
            "kind": EntityKind.TEST_FEEDBACK.value,
        }
    )
    return summarize_feedback(session, feedback) | {
        "baseline_ref": build_ref_of(session, feedback.baseline_build_id),
        "verify_build_ref": build_ref_of(session, feedback.verify_build_id),
        "repro_steps": feedback.repro_steps,
        "expected": feedback.expected,
        "actual": feedback.actual,
        "duplicate_of": duplicate.code if duplicate is not None else None,
        "reject_reason": feedback.reject_reason,
        "test_run": run.code if run is not None else None,
        "test_case": test_case.code if test_case is not None else None,
        "evidence": evidence_of(session, feedback_id=feedback.id),
        "impact_flags": [serialize_flag(session, flag) for flag in flags],
        "tasks": [
            {
                "code": task.code,
                "title": task.title,
                "status": task.status,
                "origin": task.origin,
                "assignee": user_name(session, task.assignee_id),
                "version": task.version,
            }
            for task in _linked_tasks(session, feedback)
        ],
        "resolved": metadata,
    }


def _open_for_write(
    session: Session, principal: Principal, project_key: str, ref: str
) -> tuple[Project, TestFeedback, ResolvedRef]:
    """Resolve the feedback and hold its row, so transitions on it happen one at a time."""
    project = require_project(session, principal, project_key, write=True)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=EntityKind.TEST_FEEDBACK.value,
        intent=RefIntent.WRITE,
    )
    feedback = lock_row(session, TestFeedback, UUID(resolved.candidate.entity_id))
    return project, feedback, resolved


def _resolve_targets(
    session: Session, principal: Principal, project: Project, routing: Routing
) -> list[Node]:
    allowed = TARGET_KINDS[routing.category]
    nodes: dict[Node, None] = {}
    for ref in routing.targets:
        candidate = _resolve_target(session, principal, project, ref, routing.category).candidate
        if candidate.kind not in allowed:
            names = " or ".join(sorted(kind.value for kind in allowed))
            raise DomainError(
                ErrorCode.TARGET_KIND_MISMATCH,
                f"{candidate.code} is a {candidate.kind.value}; "
                f"{routing.category.value} targets must be {names}",
                hint=(
                    "prd_design targets PRD items or UI specs; "
                    "code_impl targets system designs or dev tasks."
                ),
                details={"target": candidate.code, "target_kind": candidate.kind.value},
            )
        nodes[(candidate.kind, UUID(candidate.entity_id))] = None
    return list(nodes)


def _resolve_target(
    session: Session, principal: Principal, project: Project, ref: str, category: FeedbackCategory
) -> ResolvedRef:
    """Prefer the kinds this category allows, so a shared title is not ambiguous.

    When only another kind matches exactly, return it so the caller can report the mismatch.
    """
    try:
        return resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=ref,
            intent=RefIntent.WRITE,
            allowed=TARGET_KINDS[category],
        )
    except DomainError as exc:
        if exc.code not in {ErrorCode.NOT_FOUND, ErrorCode.AMBIGUOUS_REF}:
            raise
        try:
            return resolve_ref(
                session, principal, project_key=project.key, ref=ref, intent=RefIntent.WRITE
            )
        except DomainError as wider:
            raise (wider if exc.code == ErrorCode.NOT_FOUND else exc) from None


def _optional_ref(
    session: Session, principal: Principal, project: Project, ref: str | None, kind: EntityKind
) -> UUID | None:
    if ref is None:
        return None
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=kind.value,
        intent=RefIntent.WRITE,
    )
    return UUID(resolved.candidate.entity_id)


def _duplicate_target(
    session: Session,
    principal: Principal,
    project: Project,
    feedback: TestFeedback,
    decision: MarkDuplicate,
) -> TestFeedback:
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=decision.duplicate_of,
        kind=EntityKind.TEST_FEEDBACK.value,
        intent=RefIntent.WRITE,
    )
    original_id = UUID(resolved.candidate.entity_id)
    if original_id == feedback.id:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR, f"{feedback.code} cannot be a duplicate of itself"
        )
    original = lock_row(session, TestFeedback, original_id)
    if original.duplicate_of_id is not None:
        root = load_entity(session, EntityKind.TEST_FEEDBACK, original.duplicate_of_id)
        raise DomainError(
            ErrorCode.INVALID_STATE,
            f"{original.code} is itself a duplicate of {root.code}",
            hint=f"Pass --duplicate-of {root.code}.",
        )
    return original


def _reclassify(
    session: Session,
    principal: Principal,
    feedback: TestFeedback,
    category: FeedbackCategory,
    targets: list[Node],
) -> None:
    # Targets carry the category in their foreign key, so they go before the category changes.
    session.exec(
        delete(TestFeedbackTarget).where(col(TestFeedbackTarget.feedback_id) == feedback.id)
    )
    feedback.category = category.value
    _set_status(session, feedback, ROUTED_STATUS[category])
    _apply_routing(session, principal, feedback, targets)


def _apply_routing(
    session: Session, principal: Principal, feedback: TestFeedback, targets: list[Node]
) -> None:
    """The side effects of routing. Reopening runs the same ones again."""
    codes = []
    for kind, entity_id in targets:
        entity = lock_row(session, type(load_entity(session, kind, entity_id)), entity_id)
        codes.append(entity.code)
        target = session.get(TestFeedbackTarget, (feedback.id, kind.value, entity_id))
        if target is None:
            target = TestFeedbackTarget(
                feedback_id=feedback.id,
                target_kind=kind.value,
                target_id=entity_id,
                category=feedback.category,
                routed_version=entity.version,
            )
        target.routed_version = entity.version
        session.add(target)
        if feedback.category == FeedbackCategory.PRD_DESIGN.value:
            entity.status = PrdItemStatus.NEEDS_REVISION.value
            entity.updated_at = utcnow()
            session.add(entity)
            audit_as(
                session,
                principal,
                project_id=feedback.project_id,
                action=f"{kind.value}.needs_revision",
                summary=f"{entity.code} needs revision because of {feedback.code}",
                target_kind=kind,
                target_id=entity_id,
            )
    session.flush()
    _audit(
        session,
        principal,
        feedback,
        "route",
        f"routed {feedback.code} as {feedback.category} to {', '.join(codes)}",
    )
    if feedback.category == FeedbackCategory.PRD_DESIGN.value:
        raise_flags(
            session,
            principal,
            feedback.project_id,
            source=ImpactSource.FEEDBACK,
            source_id=feedback.id,
            source_version=feedback.version,
            roots=targets,
            reason=f"{feedback.code} {feedback.title}: {', '.join(codes)} will be revised",
        )
    else:
        _ensure_fix_task(session, principal, feedback, targets)


def _undo_routing(
    session: Session, principal: Principal, feedback: TestFeedback, reason: str
) -> None:
    """Withdraw what nobody has acted on yet. Started work and past answers stay."""
    close_feedback_flags(session, principal, feedback, reason)
    task = _generated_task(session, feedback)
    if task is not None and task.status == DevTaskStatus.TODO.value:
        _set_task_status(session, principal, task, DevTaskStatus.CANCELLED, reason)


def _close(
    session: Session,
    principal: Principal,
    feedback: TestFeedback,
    status: FeedbackStatus,
    detail: str,
) -> None:
    _undo_routing(session, principal, feedback, f"{feedback.code} was marked {status.value}")
    _set_status(session, feedback, status)
    _audit(
        session, principal, feedback, "triage", f"marked {feedback.code} {status.value}: {detail}"
    )


def _set_status(session: Session, feedback: TestFeedback, status: FeedbackStatus) -> None:
    feedback.status = status.value
    feedback.version += 1
    feedback.updated_at = utcnow()
    session.add(feedback)
    session.flush()


def _generated_task(session: Session, feedback: TestFeedback) -> DevTask | None:
    task_id = session.exec(
        select(DevTask.id).where(DevTask.source_feedback_id == feedback.id)
    ).first()
    return lock_row(session, DevTask, task_id) if task_id is not None else None


def _ensure_fix_task(
    session: Session, principal: Principal, feedback: TestFeedback, targets: list[Node]
) -> bool:
    """Leave exactly one open fix task behind. Returns whether anything had to change."""
    generated = _generated_task(session, feedback)
    if generated is not None:
        if generated.status not in _FINISHED:
            return False
        reason = f"{feedback.code} is {feedback.status}"
        _set_task_status(session, principal, generated, DevTaskStatus.TODO, reason)
        return True
    if any(task.status not in _FINISHED for task in _addressing_tasks(session, feedback)):
        return False

    task = DevTask(
        project_id=feedback.project_id,
        code=next_code(session, feedback.project_id, EntityKind.DEV_TASK),
        title=f"Fix {feedback.code}: {feedback.title}"[:300],
        status=DevTaskStatus.TODO.value,
        version=1,
        created_by=principal.user.id,
        assignee_id=_inherited_assignee(session, targets),
        origin=DevTaskOrigin.FEEDBACK.value,
        source_feedback_id=feedback.id,
    )
    session.add(task)
    session.flush()
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(feedback.repro_steps, 1))
    append_revision(
        session,
        kind=EntityKind.DEV_TASK,
        entity_id=task.id,
        version=1,
        title=task.title,
        body_md=(
            f"## Steps to reproduce\n\n{steps}\n\n"
            f"## Expected\n\n{feedback.expected}\n\n## Actual\n\n{feedback.actual}\n"
        ),
        author_id=principal.user.id,
        change_note=f"created for {feedback.code}",
    )
    ensure_link(
        session,
        principal,
        feedback.project_id,
        (EntityKind.DEV_TASK, task.id),
        (EntityKind.TEST_FEEDBACK, feedback.id),
        TraceRel.ADDRESSES,
    )
    audit_as(
        session,
        principal,
        project_id=feedback.project_id,
        action="dev_task.create",
        summary=f"created {task.code} to fix {feedback.code}",
        target_kind=EntityKind.DEV_TASK,
        target_id=task.id,
    )
    return True


def _set_task_status(
    session: Session, principal: Principal, task: DevTask, status: DevTaskStatus, reason: str
) -> None:
    body = current_body(session, EntityKind.DEV_TASK, task.id, task.version)
    task.status = status.value
    task.version += 1
    task.updated_at = utcnow()
    session.add(task)
    append_revision(
        session,
        kind=EntityKind.DEV_TASK,
        entity_id=task.id,
        version=task.version,
        title=task.title,
        body_md=body,
        author_id=principal.user.id,
        change_note=f"{status.value}: {reason}",
    )
    audit_as(
        session,
        principal,
        project_id=task.project_id,
        action="dev_task.update",
        summary=f"set {task.code} to {status.value}: {reason}",
        target_kind=EntityKind.DEV_TASK,
        target_id=task.id,
    )


def _inherited_assignee(session: Session, targets: list[Node]) -> UUID | None:
    for kind, entity_id in targets:
        if kind != EntityKind.DEV_TASK:
            continue
        assignee_id = load_entity(session, kind, entity_id).assignee_id
        user = session.get(User, assignee_id) if assignee_id is not None else None
        if user is not None and user.status == UserStatus.ACTIVE.value:
            return user.id
    return None


def _addressing_tasks(session: Session, feedback: TestFeedback) -> list[DevTask]:
    """The generated fix task plus every task linked with rel=addresses."""
    linked = linked_from(
        session,
        (EntityKind.TEST_FEEDBACK, feedback.id),
        TraceRel.ADDRESSES,
        EntityKind.DEV_TASK,
    )
    return _load_tasks(
        session,
        col(DevTask.id).in_(linked) | (col(DevTask.source_feedback_id) == feedback.id),
    )


def _linked_tasks(session: Session, feedback: TestFeedback) -> list[DevTask]:
    """Fix tasks plus tasks named when acknowledging this feedback's flags."""
    acknowledged = (
        select(ImpactFlagTask.dev_task_id)
        .join(ImpactFlag, col(ImpactFlag.id) == col(ImpactFlagTask.impact_flag_id))
        .where(*from_feedback(feedback))
    )
    fixing = [task.id for task in _addressing_tasks(session, feedback)]
    return _load_tasks(session, col(DevTask.id).in_(fixing) | col(DevTask.id).in_(acknowledged))


def _load_tasks(session: Session, condition: ColumnElement[bool]) -> list[DevTask]:
    return list(session.exec(select(DevTask).where(condition).order_by(col(DevTask.code))).all())


def _prd_design_gate(session: Session, feedback: TestFeedback) -> list[dict[str, str]]:
    unmet: list[dict[str, str]] = []
    for target, entity in _targets(session, feedback):
        if entity.version <= target.routed_version:
            unmet.append(
                _unmet(
                    "target_revised",
                    entity.code,
                    f"still version {entity.version}; needs a version newer than "
                    f"{target.routed_version}",
                )
            )
        if entity.status != PrdItemStatus.READY.value:
            unmet.append(
                _unmet("target_ready", entity.code, f"status is {entity.status}; needs ready")
            )
    flags = session.exec(
        select(ImpactFlag)
        .where(*from_feedback(feedback), col(ImpactFlag.acked_at).is_(None))
        .order_by(col(ImpactFlag.code))
    ).all()
    for flag in flags:
        entity = load_entity(session, EntityKind(flag.entity_kind), flag.entity_id)
        owner = ARTIFACTS[EntityKind(flag.entity_kind)].owner.value
        unmet.append(
            _unmet(
                "impact_acknowledged",
                flag.code,
                f"impact on {entity.code} is not acknowledged by {owner}",
            )
        )
    for task in _linked_tasks(session, feedback):
        if task.status not in _FINISHED:
            unmet.append(
                _unmet(
                    "task_finished", task.code, f"status is {task.status}; needs done or cancelled"
                )
            )
    return unmet


def _code_impl_gate(session: Session, feedback: TestFeedback) -> list[dict[str, str]]:
    tasks = _addressing_tasks(session, feedback)
    if not tasks:
        return [_unmet("task_finished", feedback.code, "no fix task is linked")]
    return [
        _unmet("task_finished", task.code, f"status is {task.status}; needs done")
        for task in tasks
        if task.status != DevTaskStatus.DONE.value
    ]


def _unmet(condition: str, code: str, reason: str) -> dict[str, str]:
    return {"condition": condition, "code": code, "reason": reason}


def _targets(session: Session, feedback: TestFeedback) -> list[tuple[TestFeedbackTarget, Any]]:
    rows = session.exec(
        select(TestFeedbackTarget).where(TestFeedbackTarget.feedback_id == feedback.id)
    ).all()
    pairs = [
        (row, load_entity(session, EntityKind(row.target_kind), row.target_id)) for row in rows
    ]
    return sorted(pairs, key=lambda pair: str(pair[1].code))


def _target_nodes(session: Session, feedback: TestFeedback) -> list[Node]:
    return [(EntityKind(row.target_kind), row.target_id) for row, _ in _targets(session, feedback)]


def _serialize_targets(session: Session, feedback: TestFeedback) -> list[dict[str, Any]]:
    return [
        {
            "kind": row.target_kind,
            "code": entity.code,
            "title": entity.title,
            "status": entity.status,
            "version": entity.version,
            "routed_version": row.routed_version,
        }
        for row, entity in _targets(session, feedback)
    ]


def _is_routed_to(
    session: Session, feedback: TestFeedback, category: FeedbackCategory, targets: list[Node]
) -> bool:
    return feedback.category == category.value and set(_target_nodes(session, feedback)) == set(
        targets
    )


def _handler(feedback: TestFeedback) -> str:
    role = handler_role(FeedbackStatus(feedback.status), FeedbackCategory(feedback.category))
    return role.value if role is not None else UserRole.ADMIN.value


def _choice(options: type[FeedbackStatus] | type[FeedbackCategory], value: str, field: str) -> str:
    cleaned = value.strip().lower()
    names = [item.value for item in options]
    if cleaned not in names:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'invalid {field} "{value}"',
            hint=f"Use one of: {', '.join(names)}.",
        )
    return cleaned


def _audit(
    session: Session, principal: Principal, feedback: TestFeedback, verb: str, summary: str
) -> None:
    audit_as(
        session,
        principal,
        project_id=feedback.project_id,
        action=f"test_feedback.{verb}",
        summary=summary,
        target_kind=EntityKind.TEST_FEEDBACK,
        target_id=feedback.id,
    )
