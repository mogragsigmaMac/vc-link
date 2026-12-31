"""Build registration with idempotent build_ref and a single baseline per project."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import Build
from vcl.domain.enums import Channel
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.access import require_project, user_name
from vcl.services.audit import record_audit


def register_build(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    build_ref: str,
    env_url: str | None = None,
    notes_md: str = "",
    baseline: bool = False,
) -> dict[str, Any]:
    require_operation(principal, Operation.REGISTER_BUILD)
    project = require_project(session, principal, project_key, write=True)
    cleaned = build_ref.strip()
    if not cleaned:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "build_ref is required")
    existing = session.exec(
        select(Build).where(Build.project_id == project.id, Build.build_ref == cleaned)
    ).first()
    if existing is not None:
        if baseline and not existing.is_baseline:
            _clear_baseline(session, project.id)
            existing.is_baseline = True
            session.add(existing)
            session.flush()
            record_audit(
                session,
                channel=Channel(principal.channel.value),
                action="build.set_baseline",
                summary=f"set baseline to build {cleaned}",
                actor_user_id=principal.user.id,
                api_key_id=principal.key_id,
                project_id=project.id,
                target_kind="build",
                target_id=str(existing.id),
            )
        payload = _serialize(session, existing, project.key)
        payload["created"] = False
        payload["resolved"] = {"ref": cleaned, "build_ref": existing.build_ref, "match": "code"}
        return payload

    if baseline:
        _clear_baseline(session, project.id)
    row = Build(
        project_id=project.id,
        build_ref=cleaned,
        env_url=env_url,
        is_baseline=baseline,
        notes_md=notes_md,
        registered_by=principal.user.id,
    )
    session.add(row)
    session.flush()
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="build.register",
        summary=f"registered build {cleaned}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="build",
        target_id=str(row.id),
    )
    payload = _serialize(session, row, project.key)
    payload["created"] = True
    payload["resolved"] = {"ref": cleaned, "build_ref": row.build_ref, "match": "code"}
    return payload


def list_builds(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    rows = session.exec(
        select(Build).where(Build.project_id == project.id).order_by(col(Build.created_at))
    ).all()
    items = [_serialize(session, row, project.key) for row in rows]
    baseline = next((item for item in items if item["is_baseline"]), None)
    return {"project": project.key, "builds": items, "baseline": baseline}


def require_build(session: Session, project_id: UUID, build_ref: str) -> Build:
    row = session.exec(
        select(Build).where(Build.project_id == project_id, Build.build_ref == build_ref.strip())
    ).first()
    if row is None:
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f'build "{build_ref.strip()}" is not registered in this project',
            hint="A dev registers it with vcl build register --project VCL --build-ref <ref>.",
            details={"ref": build_ref.strip()},
        )
    return row


def baseline_for(session: Session, project_id: UUID, baseline_ref: str | None) -> Build | None:
    """The named baseline, else the project's current one, else None before any exists."""
    if baseline_ref is not None:
        return require_build(session, project_id, baseline_ref)
    return session.exec(
        select(Build).where(Build.project_id == project_id, col(Build.is_baseline).is_(True))
    ).first()


def build_ref_of(session: Session, build_id: UUID | None) -> str | None:
    row = session.get(Build, build_id) if build_id is not None else None
    return row.build_ref if row is not None else None


def _clear_baseline(session: Session, project_id: object) -> None:
    rows = session.exec(
        select(Build).where(Build.project_id == project_id, Build.is_baseline.is_(True))  # type: ignore[attr-defined]
    ).all()
    for row in rows:
        row.is_baseline = False
        session.add(row)
    session.flush()


def _serialize(session: Session, row: Build, project_key: str) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "project": project_key,
        "build_ref": row.build_ref,
        "env_url": row.env_url,
        "is_baseline": row.is_baseline,
        "notes_md": row.notes_md,
        "registered_by": str(row.registered_by),
        "registered_by_name": user_name(session, row.registered_by),
        "created_at": row.created_at.isoformat(),
    }
