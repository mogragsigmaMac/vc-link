"""ImpactFlags: raised downstream of a change, acknowledged by the owning role."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import and_, false, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from vcl.db.models import (
    DevTask,
    ImpactFlag,
    ImpactFlagTask,
    Project,
    Revision,
    TestFeedback,
)
from vcl.domain.artifacts import ARTIFACTS, owner_role
from vcl.domain.clock import utcnow
from vcl.domain.enums import (
    EntityKind,
    ImpactResolution,
    ImpactSource,
    RefIntent,
    TraceRel,
    UserRole,
)
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.impact import Acknowledgement, LinkedTasks
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.access import require_project, user_name
from vcl.services.audit import audit_as
from vcl.services.codes import next_code
from vcl.services.links import Node, ensure_link, impacted_downstream
from vcl.services.locking import lock_row
from vcl.services.refs import load_entity, resolve_ref


def raise_flags(
    session: Session,
    principal: Principal,
    project_id: UUID,
    *,
    source: ImpactSource,
    source_id: UUID,
    source_version: int,
    roots: list[Node],
    reason: str,
) -> list[str]:
    """Flag every design, task, and test case downstream of the roots."""
    codes: list[str] = []
    for kind, entity_id in impacted_downstream(session, project_id, roots):
        flag = ImpactFlag(
            project_id=project_id,
            code=next_code(session, project_id, EntityKind.IMPACT_FLAG),
            source_kind=source.value,
            source_id=source_id,
            source_version=source_version,
            entity_kind=kind.value,
            entity_id=entity_id,
            reason=reason,
        )
        session.add(flag)
        session.flush()
        codes.append(flag.code)
        audit_as(
            session,
            principal,
            project_id=project_id,
            action="impact_flag.raise",
            summary=f"raised {flag.code} on {load_entity(session, kind, entity_id).code}: {reason}",
            target_kind=EntityKind.IMPACT_FLAG,
            target_id=flag.id,
        )
    return codes


def close_feedback_flags(
    session: Session, principal: Principal, feedback: TestFeedback, reason: str
) -> list[str]:
    """Close what nobody acknowledged yet, once the feedback no longer needs it."""
    rows = session.exec(
        select(ImpactFlag)
        .where(*from_feedback(feedback), col(ImpactFlag.acked_at).is_(None))
        .order_by(col(ImpactFlag.id))
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for flag in rows:
        flag.acked_at = utcnow()
        flag.resolution = ImpactResolution.NO_CODE_CHANGE.value
        flag.resolution_reason = f"closed automatically: {reason}"
        session.add(flag)
        audit_as(
            session,
            principal,
            project_id=flag.project_id,
            action="impact_flag.close",
            summary=f"closed {flag.code}: {reason}",
            target_kind=EntityKind.IMPACT_FLAG,
            target_id=flag.id,
        )
    session.flush()
    return [flag.code for flag in rows]


def ack_impact(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    ack: Acknowledgement,
) -> dict[str, Any]:
    require_operation(principal, Operation.ACK_IMPACT)
    project = require_project(session, principal, project_key, write=True)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=EntityKind.IMPACT_FLAG.value,
        intent=RefIntent.WRITE,
    )
    flag = lock_row(session, ImpactFlag, UUID(resolved.candidate.entity_id))
    owner = owner_role(EntityKind(flag.entity_kind))
    if principal.role not in {owner, UserRole.ADMIN}:
        raise DomainError(
            ErrorCode.FORBIDDEN,
            f"{flag.code} is for role {owner.value}; you are {principal.role.value}",
            hint=f"Ask a {owner.value} member of the project to acknowledge it.",
        )
    tasks = _resolve_tasks(session, principal, project, ack)
    if flag.acked_at is not None:
        if _same_ack(session, flag, ack, tasks):
            return serialize_flag(session, flag) | {
                "changed": False,
                "resolved": resolved.metadata(),
            }
        raise DomainError(
            ErrorCode.INVALID_STATE,
            f"{flag.code} is already resolved as {flag.resolution}",
            hint="An acknowledged flag cannot be changed.",
        )

    flag.acked_at = utcnow()
    flag.acked_by = principal.user.id
    flag.resolution = ack.resolution.value
    flag.resolution_reason = ack.reason
    session.add(flag)
    session.flush()
    for task in tasks:
        session.add(ImpactFlagTask(impact_flag_id=flag.id, dev_task_id=task.id))
        if flag.source_kind == ImpactSource.FEEDBACK.value:
            ensure_link(
                session,
                principal,
                project.id,
                (EntityKind.DEV_TASK, task.id),
                (EntityKind.TEST_FEEDBACK, flag.source_id),
                TraceRel.ADDRESSES,
            )
    session.flush()
    detail = ", ".join(task.code for task in tasks) or str(flag.resolution_reason)
    audit_as(
        session,
        principal,
        project_id=project.id,
        action="impact_flag.ack",
        summary=f"acknowledged {flag.code} as {flag.resolution}: {detail}",
        target_kind=EntityKind.IMPACT_FLAG,
        target_id=flag.id,
    )
    return serialize_flag(session, flag) | {"changed": True, "resolved": resolved.metadata()}


def list_impacted_items(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    role: str | None = None,
    mine: bool = False,
    include_acknowledged: bool = False,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    conditions: list[ColumnElement[bool]] = []
    if role is not None:
        conditions.append(_owned_by(_parse_role(role)))
    if mine:
        conditions.append(inbox_condition(principal))
    find = _flags if include_acknowledged else open_flags
    return {"project": project.key, "impact_flags": find(session, project.id, *conditions)}


def open_flags(
    session: Session, project_id: UUID, *conditions: ColumnElement[bool]
) -> list[dict[str, Any]]:
    return _flags(session, project_id, col(ImpactFlag.acked_at).is_(None), *conditions)


def _flags(
    session: Session, project_id: UUID, *conditions: ColumnElement[bool]
) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ImpactFlag)
        .where(ImpactFlag.project_id == project_id, *conditions)
        .order_by(
            col(ImpactFlag.acked_at).is_not(None), col(ImpactFlag.created_at), col(ImpactFlag.code)
        )
    ).all()
    return [serialize_flag(session, row) for row in rows]


def inbox_condition(principal: Principal, role: UserRole | None = None) -> ColumnElement[bool]:
    """Flags this caller should act on, or with `role`, every flag that role owns."""
    wanted = role or principal.role
    if wanted == UserRole.ADMIN:
        return true()
    if wanted != UserRole.DEV or principal.role == UserRole.ADMIN:
        return _owned_by(wanted)
    # An unassigned task has no single owner, so its flags go to every dev in the project.
    my_tasks = select(DevTask.id).where(
        or_(col(DevTask.assignee_id).is_(None), col(DevTask.assignee_id) == principal.user.id)
    )
    return or_(
        col(ImpactFlag.entity_kind) == EntityKind.SYSTEM_DESIGN.value,
        and_(
            col(ImpactFlag.entity_kind) == EntityKind.DEV_TASK.value,
            col(ImpactFlag.entity_id).in_(my_tasks),
        ),
    )


def on_entities(nodes: list[Node]) -> ColumnElement[bool]:
    return or_(
        false(),
        *(
            and_(col(ImpactFlag.entity_kind) == kind.value, col(ImpactFlag.entity_id) == entity_id)
            for kind, entity_id in nodes
        ),
    )


def from_feedback(feedback: TestFeedback) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return (
        col(ImpactFlag.source_kind) == ImpactSource.FEEDBACK.value,
        col(ImpactFlag.source_id) == feedback.id,
    )


def serialize_flag(session: Session, flag: ImpactFlag) -> dict[str, Any]:
    kind = EntityKind(flag.entity_kind)
    entity = load_entity(session, kind, flag.entity_id)
    project = session.get(Project, flag.project_id)
    task_codes = session.exec(
        select(DevTask.code)
        .join(ImpactFlagTask, col(ImpactFlagTask.dev_task_id) == col(DevTask.id))
        .where(ImpactFlagTask.impact_flag_id == flag.id)
        .order_by(col(DevTask.code))
    ).all()
    return {
        "id": str(flag.id),
        "project": project.key if project is not None else None,
        "code": flag.code,
        "source": _source(session, flag),
        "entity": {
            "kind": kind.value,
            "code": entity.code,
            "title": entity.title,
            "status": entity.status,
        },
        "owner_role": owner_role(kind).value,
        "assignee": user_name(session, entity.assignee_id) if kind == EntityKind.DEV_TASK else None,
        "reason": flag.reason,
        "acknowledged": flag.acked_at is not None,
        "resolution": flag.resolution,
        "resolution_reason": flag.resolution_reason,
        "tasks": list(task_codes),
        "acked_by": user_name(session, flag.acked_by),
        "acked_at": flag.acked_at.isoformat() if flag.acked_at is not None else None,
        "closed_automatically": flag.acked_at is not None and flag.acked_by is None,
        "created_at": flag.created_at.isoformat(),
    }


def _source(session: Session, flag: ImpactFlag) -> dict[str, Any]:
    if flag.source_kind == ImpactSource.FEEDBACK.value:
        feedback = load_entity(session, EntityKind.TEST_FEEDBACK, flag.source_id)
        return {"kind": flag.source_kind, "code": feedback.code, "title": feedback.title}
    revision = session.exec(
        select(Revision).where(
            Revision.entity_id == flag.source_id, Revision.version == flag.source_version
        )
    ).one()
    revised = load_entity(session, EntityKind(revision.entity_kind), flag.source_id)
    return {
        "kind": flag.source_kind,
        "code": revised.code,
        "title": revision.title,
        # Pass these to get_revision_diff to see what changed.
        "from_version": flag.source_version - 1,
        "to_version": flag.source_version,
    }


def _owned_by(role: UserRole) -> ColumnElement[bool]:
    kinds = [kind.value for kind, spec in ARTIFACTS.items() if spec.owner == role]
    return col(ImpactFlag.entity_kind).in_(kinds)


def _parse_role(role: str) -> UserRole:
    try:
        parsed = UserRole(role.strip().lower())
    except ValueError:
        parsed = UserRole.ADMIN
    if parsed == UserRole.ADMIN:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR, f'invalid role "{role}"', hint="Use pm, dev, or qa."
        )
    return parsed


def _resolve_tasks(
    session: Session, principal: Principal, project: Project, ack: Acknowledgement
) -> list[DevTask]:
    if not isinstance(ack, LinkedTasks):
        return []
    tasks: dict[UUID, DevTask] = {}
    for ref in ack.task_refs:
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=ref,
            kind=EntityKind.DEV_TASK.value,
            intent=RefIntent.WRITE,
        )
        task_id = UUID(resolved.candidate.entity_id)
        tasks[task_id] = load_entity(session, EntityKind.DEV_TASK, task_id)
    return list(tasks.values())


def _same_ack(
    session: Session, flag: ImpactFlag, ack: Acknowledgement, tasks: list[DevTask]
) -> bool:
    linked = session.exec(
        select(ImpactFlagTask.dev_task_id).where(ImpactFlagTask.impact_flag_id == flag.id)
    ).all()
    return (
        flag.acked_by is not None
        and flag.resolution == ack.resolution.value
        and flag.resolution_reason == ack.reason
        and set(linked) == {task.id for task in tasks}
    )
