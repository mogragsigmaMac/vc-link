"""Resolve and search artifact refs inside the caller's accessible projects."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlmodel import Session, col, select

from vcl.db.models import DevTask, PrdItem, RawRequirement, SystemDesign, TestCase, UiSpec
from vcl.domain.artifacts import parse_entity_kind
from vcl.domain.enums import EntityKind, RefIntent
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.domain.refs import RefCandidate, ResolvedRef, decide_match, escape_like, normalize_query
from vcl.services.access import require_project

_MODELS: dict[EntityKind, type[Any]] = {
    EntityKind.RAW_REQUIREMENT: RawRequirement,
    EntityKind.PRD_ITEM: PrdItem,
    EntityKind.UI_SPEC: UiSpec,
    EntityKind.SYSTEM_DESIGN: SystemDesign,
    EntityKind.DEV_TASK: DevTask,
    EntityKind.TEST_CASE: TestCase,
}


def resolve_ref(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    kind: str | None = None,
    intent: RefIntent = RefIntent.READ,
) -> ResolvedRef:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    parsed_kind = _parse_kind(kind)
    query = normalize_query(ref)
    kinds = [parsed_kind] if parsed_kind is not None else list(_MODELS)
    code_hits = _collect(session, project.id, project.key, kinds, code=query)
    title_hits = [] if code_hits else _collect(session, project.id, project.key, kinds, title=query)
    substring_hits = (
        []
        if code_hits or title_hits
        else _collect(session, project.id, project.key, kinds, substring=query)
    )
    return decide_match(
        query,
        intent=intent,
        code_hits=code_hits,
        title_hits=title_hits,
        substring_hits=substring_hits,
    )


def search_items(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    query: str,
    kind: str | None = None,
    status: str | None = None,
) -> list[dict[str, str]]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    parsed_kind = _parse_kind(kind)
    kinds = [parsed_kind] if parsed_kind is not None else list(_MODELS)
    hits = _collect(
        session,
        project.id,
        project.key,
        kinds,
        substring=normalize_query(query) if query.strip() else None,
        status=status.strip() if status else None,
        require_query=False,
    )
    hits.sort(key=lambda item: item.updated_at, reverse=True)
    return [item.as_public() | {"project": project.key} for item in hits[:50]]


def load_entity(session: Session, kind: EntityKind, entity_id: UUID) -> Any:
    model = _MODELS[kind]
    row = session.get(model, entity_id)
    if row is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"{kind.value} {entity_id} was not found")
    return row


def _parse_kind(kind: str | None) -> EntityKind | None:
    try:
        return parse_entity_kind(kind)
    except ValueError as exc:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'unknown kind "{kind}"',
            hint="Use requirement, prd, ui_spec, design, task, or test_case.",
        ) from exc


def _collect(
    session: Session,
    project_id: UUID,
    project_key: str,
    kinds: list[EntityKind],
    *,
    code: str | None = None,
    title: str | None = None,
    substring: str | None = None,
    status: str | None = None,
    require_query: bool = True,
) -> list[RefCandidate]:
    hits: list[RefCandidate] = []
    for kind in kinds:
        model = _MODELS[kind]
        statement = select(model).where(model.project_id == project_id)
        if code is not None:
            statement = statement.where(func.lower(model.code) == code.lower())
        elif title is not None:
            statement = statement.where(func.lower(model.title) == title.lower())
        elif substring is not None:
            pattern = f"%{escape_like(substring)}%"
            statement = statement.where(col(model.title).ilike(pattern, escape="\\"))
        elif require_query:
            continue
        if status is not None:
            statement = statement.where(model.status == status)
        for row in session.exec(statement).all():
            hits.append(
                RefCandidate(
                    kind=kind,
                    entity_id=str(row.id),
                    code=row.code,
                    title=row.title,
                    status=row.status,
                    updated_at=row.updated_at,
                    project_id=str(project_id),
                    project_key=project_key,
                )
            )
    return hits
