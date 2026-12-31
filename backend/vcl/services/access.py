"""Project lookup and membership checks shared by services."""

from uuid import UUID

from sqlmodel import Session, select

from vcl.db.models import Project, User
from vcl.domain.enums import ProjectStatus, UserRole
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import can_access_project


def require_project(
    session: Session,
    principal: Principal,
    project_key: str,
    *,
    write: bool = False,
) -> Project:
    cleaned = project_key.strip()
    if not cleaned:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "project is required",
            hint="Pass --project VCL or the project key.",
        )
    project = session.exec(select(Project).where(Project.key == cleaned)).first()
    if project is None:
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f'project "{cleaned}" was not found',
            hint="Check the project key with vcl project list.",
        )
    if principal.role != UserRole.ADMIN and not can_access_project(principal, project.key):
        raise DomainError(
            ErrorCode.FORBIDDEN,
            f'no access to project "{cleaned}"',
            hint="Ask an admin to add you as a project member.",
        )
    if write and project.status == ProjectStatus.ARCHIVED.value:
        raise DomainError(
            ErrorCode.PROJECT_ARCHIVED,
            f'project "{cleaned}" is archived',
            hint="Archived projects are read-only.",
        )
    return project


def user_name(session: Session, user_id: UUID | None) -> str | None:
    user = session.get(User, user_id) if user_id is not None else None
    return user.name if user is not None else None


def project_ids_for(principal: Principal) -> list[UUID]:
    return [project.id for project in principal.projects]
