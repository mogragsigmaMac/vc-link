"""Project, member, and user administration."""

from __future__ import annotations

from sqlmodel import Session, col, select

from vcl.db.models import Project, ProjectMember, User
from vcl.domain.clock import utcnow
from vcl.domain.enums import Channel, ProjectStatus, UserRole, UserStatus
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.audit import record_audit


def list_projects(session: Session, principal: Principal) -> list[dict[str, str]]:
    require_operation(principal, Operation.READ_PROJECT)
    if principal.role == UserRole.ADMIN:
        rows = session.exec(select(Project).order_by(col(Project.key))).all()
    else:
        keys = [project.key for project in principal.projects]
        if not keys:
            return []
        rows = session.exec(
            select(Project).where(col(Project.key).in_(keys)).order_by(col(Project.key))
        ).all()
    return [
        {
            "id": str(row.id),
            "key": row.key,
            "name": row.name,
            "status": row.status,
        }
        for row in rows
    ]


def create_project(
    session: Session,
    principal: Principal,
    *,
    key: str,
    name: str,
) -> dict[str, str]:
    require_operation(principal, Operation.MANAGE_PROJECTS)
    cleaned_key = key.strip()
    cleaned_name = name.strip()
    if not cleaned_key or not cleaned_name:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "project key and name are required",
            hint='Example: vcl admin project create --key VCL --name "VC Link"',
        )
    existing = session.exec(select(Project).where(Project.key == cleaned_key)).first()
    if existing is not None:
        raise DomainError(
            ErrorCode.CONFLICT,
            f'project key "{cleaned_key}" already exists',
        )
    project = Project(key=cleaned_key, name=cleaned_name, status=ProjectStatus.ACTIVE.value)
    session.add(project)
    session.flush()
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="admin.project.create",
        summary=f"created project {cleaned_key}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="project",
        target_id=str(project.id),
    )
    return {
        "id": str(project.id),
        "key": project.key,
        "name": project.name,
        "status": project.status,
    }


def archive_project(
    session: Session,
    principal: Principal,
    *,
    key: str,
    dry_run: bool = False,
) -> dict[str, object]:
    require_operation(principal, Operation.MANAGE_PROJECTS)
    project = session.exec(select(Project).where(Project.key == key.strip())).first()
    if project is None:
        raise DomainError(ErrorCode.NOT_FOUND, f'project "{key.strip()}" was not found')
    already = project.status == ProjectStatus.ARCHIVED.value
    payload: dict[str, object] = {
        "id": str(project.id),
        "key": project.key,
        "name": project.name,
        "status": ProjectStatus.ARCHIVED.value,
        "dry_run": dry_run,
        "changed": not already,
    }
    if dry_run or already:
        return payload
    project.status = ProjectStatus.ARCHIVED.value
    session.add(project)
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="admin.project.archive",
        summary=f"archived project {project.key}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="project",
        target_id=str(project.id),
    )
    session.flush()
    return payload


def add_member(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    user_name: str,
    role: str,
) -> dict[str, str]:
    require_operation(principal, Operation.MANAGE_PROJECTS)
    project = session.exec(select(Project).where(Project.key == project_key.strip())).first()
    if project is None:
        raise DomainError(ErrorCode.NOT_FOUND, f'project "{project_key.strip()}" was not found')
    try:
        parsed_role = UserRole(role.strip())
    except ValueError as exc:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'invalid role "{role}"',
            hint="Use admin, pm, dev, or qa.",
        ) from exc
    cleaned_name = user_name.strip()
    if not cleaned_name:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "user name is required")

    user = session.exec(select(User).where(User.name == cleaned_name)).first()
    created = False
    if user is None:
        user = User(name=cleaned_name, role=parsed_role.value, status=UserStatus.ACTIVE.value)
        session.add(user)
        session.flush()
        created = True
    elif user.role != parsed_role.value:
        raise DomainError(
            ErrorCode.CONFLICT,
            f'user "{cleaned_name}" already has role {user.role}',
            hint="A person has one global role. Reuse the existing role.",
        )

    membership = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == user.id,
        )
    ).first()
    added = False
    if membership is None:
        session.add(ProjectMember(project_id=project.id, user_id=user.id))
        added = True
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="admin.member.add",
        summary=f"added {user.name} to {project.key} as {user.role}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="user",
        target_id=str(user.id),
    )
    session.flush()
    return {
        "project": project.key,
        "user": user.name,
        "user_id": str(user.id),
        "role": user.role,
        "created_user": str(created).lower(),
        "added_membership": str(added).lower(),
    }


def list_members(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
) -> list[dict[str, str]]:
    require_operation(principal, Operation.MANAGE_PROJECTS)
    project = session.exec(select(Project).where(Project.key == project_key.strip())).first()
    if project is None:
        raise DomainError(ErrorCode.NOT_FOUND, f'project "{project_key.strip()}" was not found')
    rows = session.exec(
        select(User, ProjectMember)
        .join(ProjectMember, col(ProjectMember.user_id) == col(User.id))
        .where(ProjectMember.project_id == project.id)
        .order_by(col(User.name))
    ).all()
    return [
        {
            "user_id": str(user.id),
            "name": user.name,
            "role": user.role,
            "status": user.status,
            "project": project.key,
        }
        for user, _member in rows
    ]


def disable_user(
    session: Session,
    principal: Principal,
    *,
    user_name: str,
) -> dict[str, str]:
    require_operation(principal, Operation.MANAGE_PROJECTS)
    user = session.exec(select(User).where(User.name == user_name.strip())).first()
    if user is None:
        raise DomainError(ErrorCode.NOT_FOUND, f'user "{user_name.strip()}" was not found')
    if user.status == UserStatus.DISABLED.value:
        return {"user": user.name, "status": user.status, "changed": "false"}
    if user.role == UserRole.ADMIN.value and _active_admin_count(session) <= 1:
        raise DomainError(
            ErrorCode.LAST_ADMIN,
            "cannot disable the last active admin",
            hint="Create another active admin before disabling this user.",
        )
    user.status = UserStatus.DISABLED.value
    session.add(user)
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="admin.user.disable",
        summary=f"disabled user {user.name}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        target_kind="user",
        target_id=str(user.id),
    )
    session.flush()
    return {"user": user.name, "status": user.status, "changed": "true"}


def _active_admin_count(session: Session) -> int:
    rows = session.exec(
        select(User).where(
            User.role == UserRole.ADMIN.value,
            User.status == UserStatus.ACTIVE.value,
        )
    ).all()
    return len(rows)


def touch_updated(entity: object) -> None:
    if hasattr(entity, "updated_at"):
        entity.updated_at = utcnow()
