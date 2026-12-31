"""What the caller has to act on next, grouped by project and role."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from vcl.db.models import DevTask, Project
from vcl.domain.enums import DevTaskStatus, EntityKind, ProjectStatus, UserRole
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.access import user_name
from vcl.services.artifacts import serialize_artifact
from vcl.services.feedback import awaiting, feedback_summaries
from vcl.services.impact import inbox_condition, open_flags

_UNFINISHED = [
    DevTaskStatus.TODO.value,
    DevTaskStatus.IN_PROGRESS.value,
    DevTaskStatus.BLOCKED.value,
    DevTaskStatus.IN_REVIEW.value,
]
_WORKING_ROLES = (UserRole.PM, UserRole.DEV, UserRole.QA)


def my_inbox(session: Session, principal: Principal) -> dict[str, Any]:
    """Only projects with something to do are listed."""
    require_operation(principal, Operation.VIEW_INBOX)
    statement = select(Project).where(Project.status == ProjectStatus.ACTIVE.value)
    if principal.role != UserRole.ADMIN:
        member_of = [project.id for project in principal.projects]
        statement = statement.where(col(Project.id).in_(member_of))
    groups: list[dict[str, Any]] = []
    for project in session.exec(statement.order_by(col(Project.key))).all():
        if principal.role != UserRole.ADMIN:
            items = _items_for(session, principal, project.id, principal.role)
            if any(items.values()):
                groups.append({"project": project.key, **items})
            continue
        by_role = {
            role.value: _items_for(session, principal, project.id, role) for role in _WORKING_ROLES
        }
        if any(any(items.values()) for items in by_role.values()):
            groups.append({"project": project.key, "by_role": by_role})
    return {"user": principal.user.name, "role": principal.role.value, "projects": groups}


def _items_for(
    session: Session, principal: Principal, project_id: UUID, role: UserRole
) -> dict[str, Any]:
    return {
        "feedback": feedback_summaries(session, project_id, awaiting(role)),
        "impact_flags": open_flags(session, project_id, inbox_condition(principal, role)),
        "dev_tasks": _unfinished_tasks(session, principal, project_id)
        if role == UserRole.DEV
        else [],
    }


def _unfinished_tasks(
    session: Session, principal: Principal, project_id: UUID
) -> list[dict[str, Any]]:
    """A dev sees their own tasks. An admin sees everyone's."""
    conditions: list[ColumnElement[bool]] = [
        col(DevTask.project_id) == project_id,
        col(DevTask.status).in_(_UNFINISHED),
    ]
    if principal.role != UserRole.ADMIN:
        conditions.append(col(DevTask.assignee_id) == principal.user.id)
    rows = session.exec(select(DevTask).where(*conditions).order_by(col(DevTask.code))).all()
    return [
        serialize_artifact(session, EntityKind.DEV_TASK, row)
        | {"assignee": user_name(session, row.assignee_id)}
        for row in rows
    ]
