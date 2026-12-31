"""Create and revise traceability artifacts with optimistic locking."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import (
    DevTask,
    PrdItem,
    RawRequirement,
    SystemDesign,
    TestCase,
    TestRun,
    UiSpec,
    User,
)
from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.clock import utcnow
from vcl.domain.enums import (
    Channel,
    DevTaskOrigin,
    EntityKind,
    ImpactSource,
    RefIntent,
    SystemDesignKind,
    TestCaseResult,
    TraceRel,
    UserStatus,
)
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, can_write_kind, require_operation, require_write_kind
from vcl.services.access import require_project
from vcl.services.audit import record_audit
from vcl.services.codes import next_code
from vcl.services.impact import raise_flags
from vcl.services.links import ensure_link
from vcl.services.locking import lock_row
from vcl.services.refs import load_entity, resolve_ref
from vcl.services.revisions import append_revision, current_body

_MODELS: dict[EntityKind, type[Any]] = {
    EntityKind.RAW_REQUIREMENT: RawRequirement,
    EntityKind.PRD_ITEM: PrdItem,
    EntityKind.UI_SPEC: UiSpec,
    EntityKind.SYSTEM_DESIGN: SystemDesign,
    EntityKind.DEV_TASK: DevTask,
    EntityKind.TEST_CASE: TestCase,
}


def get_artifact(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=ref,
        kind=kind,
        intent=RefIntent.READ,
        allowed=ARTIFACTS,
    )
    entity = load_entity(session, resolved.candidate.kind, UUID(resolved.candidate.entity_id))
    payload = serialize_artifact(session, resolved.candidate.kind, entity)
    payload["resolved"] = resolved.metadata()
    return payload


def upsert_raw_requirement(
    session: Session,
    principal: Principal,
    **fields: Any,
) -> dict[str, Any]:
    return _upsert(session, principal, EntityKind.RAW_REQUIREMENT, fields)


def upsert_prd_item(session: Session, principal: Principal, **fields: Any) -> dict[str, Any]:
    return _upsert(session, principal, EntityKind.PRD_ITEM, fields)


def upsert_ui_spec(session: Session, principal: Principal, **fields: Any) -> dict[str, Any]:
    return _upsert(session, principal, EntityKind.UI_SPEC, fields)


def upsert_system_design(session: Session, principal: Principal, **fields: Any) -> dict[str, Any]:
    return _upsert(session, principal, EntityKind.SYSTEM_DESIGN, fields)


def upsert_dev_task(session: Session, principal: Principal, **fields: Any) -> dict[str, Any]:
    return _upsert(session, principal, EntityKind.DEV_TASK, fields)


def upsert_test_case(session: Session, principal: Principal, **fields: Any) -> dict[str, Any]:
    last_result = fields.get("last_result")
    if last_result == TestCaseResult.PASSED.value:
        raise DomainError(
            ErrorCode.INVALID_STATE,
            "cannot set last_result to passed without a TestRun",
            hint="Run the case, then use vcl test-run submit with passed and evidence.",
        )
    return _upsert(session, principal, EntityKind.TEST_CASE, fields)


def serialize_artifact(session: Session, kind: EntityKind, entity: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": str(entity.id),
        "kind": kind.value,
        "project_id": str(entity.project_id),
        "code": entity.code,
        "title": entity.title,
        "status": entity.status,
        "version": entity.version,
        "body_md": current_body(session, kind, entity.id, entity.version),
        "created_by": str(entity.created_by),
        "updated_at": entity.updated_at.isoformat(),
    }
    if kind == EntityKind.RAW_REQUIREMENT:
        payload["source"] = entity.source
    elif kind == EntityKind.PRD_ITEM:
        payload["acceptance_md"] = entity.acceptance_md
    elif kind == EntityKind.UI_SPEC:
        payload["prd_item_id"] = str(entity.prd_item_id)
    elif kind == EntityKind.SYSTEM_DESIGN:
        payload["design_kind"] = entity.kind
    elif kind == EntityKind.DEV_TASK:
        payload["assignee_id"] = str(entity.assignee_id) if entity.assignee_id else None
        payload["origin"] = entity.origin
        payload["source_feedback_id"] = (
            str(entity.source_feedback_id) if entity.source_feedback_id else None
        )
    elif kind == EntityKind.TEST_CASE:
        payload["steps_md"] = entity.steps_md
        payload["expected_md"] = entity.expected_md
        payload["last_result"] = entity.last_result
        payload["last_run_id"] = str(entity.last_run_id) if entity.last_run_id else None
        run = session.get(TestRun, entity.last_run_id) if entity.last_run_id else None
        payload["last_run"] = run.code if run is not None else None
    return payload


def _upsert(
    session: Session,
    principal: Principal,
    kind: EntityKind,
    fields: dict[str, Any],
) -> dict[str, Any]:
    require_write_kind(principal, kind)
    project_key = str(fields.get("project") or "")
    ref = fields.get("ref")
    if ref:
        project = require_project(session, principal, project_key, write=True)
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=str(ref),
            kind=kind.value,
            intent=RefIntent.WRITE,
        )
        # Held until commit, so two edits based on the same version cannot both succeed.
        entity = lock_row(session, _MODELS[kind], UUID(resolved.candidate.entity_id))
        expected = fields.get("expected_version")
        if expected is None:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "expected_version is required when updating",
                hint="Pass the current version from the last read.",
            )
        if int(expected) != entity.version:
            raise DomainError(
                ErrorCode.VERSION_CONFLICT,
                f"expected version {expected} but current version is {entity.version}",
                hint="Reload the item and retry with the current version.",
                details={"current_version": entity.version, "artifact_code": entity.code},
            )
        _apply_fields(session, principal, kind, entity, fields, creating=False)
        entity.version += 1
        entity.updated_at = utcnow()
        session.add(entity)
        body = str(
            fields.get("body_md")
            if fields.get("body_md") is not None
            else current_body(session, kind, entity.id, entity.version - 1)
        )
        title = str(fields.get("title") or entity.title)
        append_revision(
            session,
            kind=kind,
            entity_id=entity.id,
            version=entity.version,
            title=title,
            body_md=body,
            author_id=principal.user.id,
            change_note=str(fields.get("change_note") or ""),
        )
        _audit(session, principal, project.id, kind, entity, "update")
        if kind in {EntityKind.PRD_ITEM, EntityKind.UI_SPEC}:
            raise_flags(
                session,
                principal,
                project.id,
                source=ImpactSource.REVISION,
                source_id=entity.id,
                source_version=entity.version,
                roots=[(kind, entity.id)],
                reason=f"{entity.code} {entity.title} changed to version {entity.version}",
            )
        _link_addressed(session, principal, project.key, project.id, kind, entity, fields)
        payload = serialize_artifact(session, kind, entity)
        payload["resolved"] = resolved.metadata()
        return payload

    project = require_project(session, principal, project_key, write=True)
    title = str(fields.get("title") or "").strip()
    if not title:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "title is required when creating")
    entity = _create_entity(session, principal, kind, project.id, title, fields)
    session.add(entity)
    session.flush()
    append_revision(
        session,
        kind=kind,
        entity_id=entity.id,
        version=1,
        title=entity.title,
        body_md=str(fields.get("body_md") or ""),
        author_id=principal.user.id,
        change_note=str(fields.get("change_note") or "created"),
    )
    _audit(session, principal, project.id, kind, entity, "create")
    _link_addressed(session, principal, project.key, project.id, kind, entity, fields)
    payload = serialize_artifact(session, kind, entity)
    payload["resolved"] = {
        "ref": entity.code,
        "code": entity.code,
        "title": entity.title,
        "match": "code",
        "kind": kind.value,
    }
    return payload


def _link_addressed(
    session: Session,
    principal: Principal,
    project_key: str,
    project_id: UUID,
    kind: EntityKind,
    entity: Any,
    fields: dict[str, Any],
) -> None:
    """Link a task to the feedback it fixes, when the caller names one."""
    ref = fields.get("addresses")
    if kind != EntityKind.DEV_TASK or not ref:
        return
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=str(ref),
        kind=EntityKind.TEST_FEEDBACK.value,
        intent=RefIntent.WRITE,
    )
    feedback_id = UUID(resolved.candidate.entity_id)
    link, created = ensure_link(
        session,
        principal,
        project_id,
        (kind, entity.id),
        (EntityKind.TEST_FEEDBACK, feedback_id),
        TraceRel.ADDRESSES,
    )
    if created:
        record_audit(
            session,
            channel=Channel(principal.channel.value),
            action="trace.link",
            summary=f"linked {entity.code} -addresses-> {resolved.candidate.code}",
            actor_user_id=principal.user.id,
            api_key_id=principal.key_id,
            project_id=project_id,
            target_kind="trace_link",
            target_id=str(link.id),
        )


def _create_entity(
    session: Session,
    principal: Principal,
    kind: EntityKind,
    project_id: UUID,
    title: str,
    fields: dict[str, Any],
) -> Any:
    code = next_code(session, project_id, kind)
    status = _status_or_default(kind, fields.get("status"))
    created_by = principal.user.id
    if kind == EntityKind.RAW_REQUIREMENT:
        return RawRequirement(
            project_id=project_id,
            code=code,
            title=title,
            status=status,
            version=1,
            created_by=created_by,
            source=str(fields.get("source") or ""),
        )
    if kind == EntityKind.PRD_ITEM:
        return PrdItem(
            project_id=project_id,
            code=code,
            title=title,
            status=status,
            version=1,
            created_by=created_by,
            acceptance_md=str(fields.get("acceptance_md") or ""),
        )
    if kind == EntityKind.UI_SPEC:
        prd_ref = fields.get("prd") or fields.get("prd_item")
        if not prd_ref:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "prd is required when creating a UI spec",
                hint="Pass the parent PRD code or title.",
            )
        project = require_project(session, principal, str(fields.get("project")))
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=str(prd_ref),
            kind=EntityKind.PRD_ITEM.value,
            intent=RefIntent.WRITE,
        )
        return UiSpec(
            project_id=project_id,
            code=code,
            title=title,
            status=status,
            version=1,
            created_by=created_by,
            prd_item_id=UUID(resolved.candidate.entity_id),
        )
    if kind == EntityKind.SYSTEM_DESIGN:
        design_kind = str(fields.get("design_kind") or fields.get("kind") or "module")
        try:
            SystemDesignKind(design_kind)
        except ValueError as exc:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                f'invalid design kind "{design_kind}"',
            ) from exc
        return SystemDesign(
            project_id=project_id,
            code=code,
            title=title,
            status=status,
            version=1,
            created_by=created_by,
            kind=design_kind,
        )
    if kind == EntityKind.DEV_TASK:
        assignee_id = _assignee_id(session, fields.get("assignee"))
        origin = str(fields.get("origin") or DevTaskOrigin.PLANNED.value)
        source_feedback_id = fields.get("source_feedback_id")
        if origin == DevTaskOrigin.PLANNED.value and source_feedback_id:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "planned tasks cannot set source_feedback_id",
            )
        if origin == DevTaskOrigin.FEEDBACK.value:
            raise DomainError(
                ErrorCode.INVALID_STATE,
                "feedback-origin tasks are created when feedback is routed as code_impl",
            )
        return DevTask(
            project_id=project_id,
            code=code,
            title=title,
            status=status,
            version=1,
            created_by=created_by,
            assignee_id=assignee_id,
            origin=DevTaskOrigin.PLANNED.value,
            source_feedback_id=None,
        )
    last_result = str(fields.get("last_result") or TestCaseResult.UNTESTED.value)
    if last_result == TestCaseResult.PASSED.value:
        raise DomainError(
            ErrorCode.INVALID_STATE,
            "cannot set last_result to passed without a TestRun",
        )
    return TestCase(
        project_id=project_id,
        code=code,
        title=title,
        status=status,
        version=1,
        created_by=created_by,
        steps_md=str(fields.get("steps_md") or ""),
        expected_md=str(fields.get("expected_md") or ""),
        last_result=last_result
        if last_result in {item.value for item in TestCaseResult}
        else TestCaseResult.UNTESTED.value,
        last_run_id=None,
    )


def _apply_fields(
    session: Session,
    principal: Principal,
    kind: EntityKind,
    entity: Any,
    fields: dict[str, Any],
    *,
    creating: bool,
) -> None:
    del creating
    if fields.get("title"):
        entity.title = str(fields["title"]).strip()
    if fields.get("status"):
        entity.status = _status_or_default(kind, fields.get("status"))
    if kind == EntityKind.RAW_REQUIREMENT and fields.get("source") is not None:
        entity.source = str(fields["source"])
    if kind == EntityKind.PRD_ITEM and fields.get("acceptance_md") is not None:
        entity.acceptance_md = str(fields["acceptance_md"])
    if kind == EntityKind.SYSTEM_DESIGN and (fields.get("design_kind") or fields.get("kind")):
        design_kind = str(fields.get("design_kind") or fields.get("kind"))
        try:
            SystemDesignKind(design_kind)
        except ValueError as exc:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                f'invalid design kind "{design_kind}"',
            ) from exc
        entity.kind = design_kind
    if kind == EntityKind.DEV_TASK and fields.get("assignee") is not None:
        entity.assignee_id = _assignee_id(session, fields.get("assignee"))
    if kind == EntityKind.TEST_CASE:
        if fields.get("steps_md") is not None:
            entity.steps_md = str(fields["steps_md"])
        if fields.get("expected_md") is not None:
            entity.expected_md = str(fields["expected_md"])
        if fields.get("last_result") is not None:
            result = str(fields["last_result"])
            if result == TestCaseResult.PASSED.value:
                raise DomainError(
                    ErrorCode.INVALID_STATE,
                    "cannot set last_result to passed without a TestRun",
                )
            if result not in {item.value for item in TestCaseResult}:
                raise DomainError(ErrorCode.VALIDATION_ERROR, f'invalid last_result "{result}"')
            entity.last_result = result
    if kind == EntityKind.UI_SPEC and (fields.get("prd") or fields.get("prd_item")):
        project = require_project(session, principal, str(fields.get("project")))
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=str(fields.get("prd") or fields.get("prd_item")),
            kind=EntityKind.PRD_ITEM.value,
            intent=RefIntent.WRITE,
        )
        entity.prd_item_id = UUID(resolved.candidate.entity_id)


def _status_or_default(kind: EntityKind, status: Any) -> str:
    spec = ARTIFACTS[kind]
    if status is None or str(status).strip() == "":
        return spec.default_status
    value = str(status).strip()
    if value not in spec.statuses:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'invalid status "{value}" for {kind.value}',
        )
    return value


def _assignee_id(session: Session, assignee: Any) -> UUID | None:
    if assignee is None or str(assignee).strip() == "":
        return None
    user = session.exec(select(User).where(User.name == str(assignee).strip())).first()
    if user is None:
        raise DomainError(ErrorCode.NOT_FOUND, f'user "{assignee}" was not found')
    if user.status != UserStatus.ACTIVE.value:
        raise DomainError(ErrorCode.USER_DISABLED, f'user "{user.name}" is disabled')
    return user.id


def _audit(
    session: Session,
    principal: Principal,
    project_id: UUID,
    kind: EntityKind,
    entity: Any,
    verb: str,
) -> None:
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action=f"{kind.value}.{verb}",
        summary=f"{verb} {entity.code} {entity.title}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project_id,
        target_kind=kind.value,
        target_id=str(entity.id),
    )
    session.flush()


def list_kind(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    kind: EntityKind,
) -> list[dict[str, Any]]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    model = _MODELS[kind]
    rows = session.exec(
        select(model).where(model.project_id == project.id).order_by(col(model.code))
    ).all()
    return [serialize_artifact(session, kind, row) for row in rows]


# Imported by adapters that need a write check without mutating.
def assert_can_write(principal: Principal, kind: EntityKind) -> None:
    if not can_write_kind(principal, kind):
        require_write_kind(principal, kind)
