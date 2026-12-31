"""Revision snapshots and unified Markdown diffs."""

from __future__ import annotations

import difflib
from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import Revision, User
from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.enums import EntityKind, RefIntent
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.refs import load_entity, resolve_ref


def append_revision(
    session: Session,
    *,
    kind: EntityKind,
    entity_id: UUID,
    version: int,
    title: str,
    body_md: str,
    author_id: UUID,
    change_note: str,
) -> Revision:
    row = Revision(
        entity_kind=kind.value,
        entity_id=entity_id,
        version=version,
        title=title,
        body_md=body_md,
        author_id=author_id,
        change_note=change_note,
    )
    session.add(row)
    session.flush()
    return row


def current_body(session: Session, kind: EntityKind, entity_id: UUID, version: int) -> str:
    row = session.exec(
        select(Revision).where(
            Revision.entity_kind == kind.value,
            Revision.entity_id == entity_id,
            Revision.version == version,
        )
    ).first()
    return row.body_md if row is not None else ""


def list_recent_revisions(
    session: Session,
    kind: EntityKind,
    entity_id: UUID,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    rows = session.exec(
        select(Revision)
        .where(Revision.entity_kind == kind.value, Revision.entity_id == entity_id)
        .order_by(col(Revision.version).desc())
    ).all()
    return [
        {
            "version": row.version,
            "title": row.title,
            "change_note": row.change_note,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows[:limit]
    ]


def list_revisions(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    kind: str | None = None,
) -> dict[str, Any]:
    """Every version of one artifact, newest first, so a caller can choose two to compare."""
    require_operation(principal, Operation.READ_REPORTS)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=ref,
        kind=kind,
        intent=RefIntent.READ,
        allowed=ARTIFACTS,
    )
    rows = session.exec(
        select(Revision, User)
        .join(User, col(User.id) == col(Revision.author_id))
        .where(
            Revision.entity_kind == resolved.candidate.kind.value,
            Revision.entity_id == UUID(resolved.candidate.entity_id),
        )
        .order_by(col(Revision.version).desc())
    ).all()
    return {
        "resolved": resolved.metadata(),
        "revisions": [
            {
                "version": revision.version,
                "title": revision.title,
                "change_note": revision.change_note,
                "author": author.name,
                "created_at": revision.created_at.isoformat(),
            }
            for revision, author in rows
        ],
    }


def get_revision_diff(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    from_version: int,
    to_version: int,
    kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_REPORTS)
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
    left = _revision(session, resolved.candidate.kind, entity.id, from_version)
    right = _revision(session, resolved.candidate.kind, entity.id, to_version)
    diff = "\n".join(
        difflib.unified_diff(
            left.body_md.splitlines(),
            right.body_md.splitlines(),
            fromfile=f"{resolved.candidate.code}@v{from_version}",
            tofile=f"{resolved.candidate.code}@v{to_version}",
            lineterm="",
        )
    )
    return {
        "resolved": resolved.metadata(),
        "code": resolved.candidate.code,
        "from_version": from_version,
        "to_version": to_version,
        "from_title": left.title,
        "to_title": right.title,
        "change_note": right.change_note,
        "diff": diff,
    }


def _revision(session: Session, kind: EntityKind, entity_id: UUID, version: int) -> Revision:
    row = session.exec(
        select(Revision).where(
            Revision.entity_kind == kind.value,
            Revision.entity_id == entity_id,
            Revision.version == version,
        )
    ).first()
    if row is None:
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f"revision {version} was not found",
            hint="Check the entity version with a get or context command.",
        )
    return row
