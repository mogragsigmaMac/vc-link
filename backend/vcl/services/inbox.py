"""Phase 1 inbox: assigned unfinished DevTasks, with empty Phase 2 placeholders."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from vcl.db.models import DevTask, Project
from vcl.domain.enums import DevTaskStatus, EntityKind
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.artifacts import serialize_artifact

_OPEN = {
    DevTaskStatus.TODO.value,
    DevTaskStatus.IN_PROGRESS.value,
    DevTaskStatus.BLOCKED.value,
    DevTaskStatus.IN_REVIEW.value,
}


def my_inbox(session: Session, principal: Principal) -> dict[str, Any]:
    require_operation(principal, Operation.VIEW_INBOX)
    project_ids = [project.id for project in principal.projects]
    grouped: list[dict[str, Any]] = []
    if project_ids:
        tasks = session.exec(
            select(DevTask).where(
                col(DevTask.project_id).in_(project_ids),
                DevTask.assignee_id == principal.user.id,
                col(DevTask.status).in_(list(_OPEN)),
            )
        ).all()
        by_project: dict[str, list[dict[str, Any]]] = {}
        projects = {
            row.id: row
            for row in session.exec(select(Project).where(col(Project.id).in_(project_ids))).all()
        }
        for task in tasks:
            project = projects.get(task.project_id)
            if project is None:
                continue
            by_project.setdefault(project.key, []).append(
                serialize_artifact(session, EntityKind.DEV_TASK, task)
            )
        for key in sorted(by_project):
            grouped.append(
                {
                    "project": key,
                    "dev_tasks": by_project[key],
                    "feedback": [],
                    "impact_flags": [],
                }
            )
    return {
        "user": principal.user.name,
        "role": principal.role.value,
        "projects": grouped,
        "feedback": [],
        "impact_flags": [],
    }
