"""TraceLink create, delete, and graph queries."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import TraceLink
from vcl.domain.enums import Channel, EntityKind, RefIntent, TraceRel
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, can_write_kind, require_operation
from vcl.services.access import require_project
from vcl.services.artifacts import serialize_artifact
from vcl.services.audit import record_audit
from vcl.services.refs import load_entity, resolve_ref
from vcl.services.revisions import list_recent_revisions


def link_trace(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    from_ref: str,
    to_ref: str,
    rel: str,
    from_kind: str | None = None,
    to_kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.LINK_TRACE)
    project = require_project(session, principal, project_key, write=True)
    parsed_rel = _parse_rel(rel)
    source = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=from_ref,
        kind=from_kind,
        intent=RefIntent.WRITE,
    )
    target = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=to_ref,
        kind=to_kind,
        intent=RefIntent.WRITE,
    )
    _require_one_end_write(principal, source.candidate.kind, target.candidate.kind)
    existing = session.exec(
        select(TraceLink).where(
            TraceLink.from_kind == source.candidate.kind.value,
            TraceLink.from_id == UUID(source.candidate.entity_id),
            TraceLink.to_kind == target.candidate.kind.value,
            TraceLink.to_id == UUID(target.candidate.entity_id),
            TraceLink.rel == parsed_rel.value,
        )
    ).first()
    created = False
    if existing is None:
        existing = TraceLink(
            project_id=project.id,
            from_kind=source.candidate.kind.value,
            from_id=UUID(source.candidate.entity_id),
            to_kind=target.candidate.kind.value,
            to_id=UUID(target.candidate.entity_id),
            rel=parsed_rel.value,
            created_by=principal.user.id,
        )
        session.add(existing)
        session.flush()
        created = True
        record_audit(
            session,
            channel=Channel(principal.channel.value),
            action="trace.link",
            summary=f"linked {source.candidate.code} -{parsed_rel.value}-> {target.candidate.code}",
            actor_user_id=principal.user.id,
            api_key_id=principal.key_id,
            project_id=project.id,
            target_kind="trace_link",
            target_id=str(existing.id),
        )
    return {
        "id": str(existing.id),
        "project": project.key,
        "from": source.metadata(),
        "to": target.metadata(),
        "rel": parsed_rel.value,
        "created": created,
    }


def unlink_trace(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    from_ref: str,
    to_ref: str,
    rel: str,
    dry_run: bool = False,
    from_kind: str | None = None,
    to_kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.LINK_TRACE)
    project = require_project(session, principal, project_key, write=True)
    parsed_rel = _parse_rel(rel)
    source = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=from_ref,
        kind=from_kind,
        intent=RefIntent.WRITE,
    )
    target = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=to_ref,
        kind=to_kind,
        intent=RefIntent.WRITE,
    )
    _require_one_end_write(principal, source.candidate.kind, target.candidate.kind)
    existing = session.exec(
        select(TraceLink).where(
            TraceLink.from_kind == source.candidate.kind.value,
            TraceLink.from_id == UUID(source.candidate.entity_id),
            TraceLink.to_kind == target.candidate.kind.value,
            TraceLink.to_id == UUID(target.candidate.entity_id),
            TraceLink.rel == parsed_rel.value,
        )
    ).first()
    payload = {
        "project": project.key,
        "from": source.metadata(),
        "to": target.metadata(),
        "rel": parsed_rel.value,
        "dry_run": dry_run,
        "changed": existing is not None,
    }
    if dry_run or existing is None:
        return payload
    session.delete(existing)
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="trace.unlink",
        summary=f"unlinked {source.candidate.code} -{parsed_rel.value}-> {target.candidate.code}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="trace_link",
        target_id=str(existing.id),
    )
    session.flush()
    return payload


def get_trace_chain(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=kind,
        intent=RefIntent.READ,
    )
    nodes, edges = _walk(
        session,
        project.id,
        resolved.candidate.kind,
        UUID(resolved.candidate.entity_id),
    )
    return {
        "resolved": resolved.metadata(),
        "nodes": nodes,
        "edges": edges,
    }


def get_task_context(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=EntityKind.DEV_TASK.value,
        intent=RefIntent.READ,
    )
    task = load_entity(session, EntityKind.DEV_TASK, UUID(resolved.candidate.entity_id))
    nodes, edges = _walk(session, project.id, EntityKind.DEV_TASK, task.id)
    grouped: dict[str, list[dict[str, Any]]] = {
        "raw_requirements": [],
        "prd_items": [],
        "ui_specs": [],
        "system_designs": [],
        "test_cases": [],
    }
    key_for = {
        EntityKind.RAW_REQUIREMENT.value: "raw_requirements",
        EntityKind.PRD_ITEM.value: "prd_items",
        EntityKind.UI_SPEC.value: "ui_specs",
        EntityKind.SYSTEM_DESIGN.value: "system_designs",
        EntityKind.TEST_CASE.value: "test_cases",
    }
    for node in nodes:
        bucket = key_for.get(str(node["kind"]))
        if bucket is not None:
            grouped[bucket].append(node)
    return {
        "resolved": resolved.metadata(),
        "task": serialize_artifact(session, EntityKind.DEV_TASK, task),
        **grouped,
        "open_feedback": [],
        "impact_flags": [],
        "recent_revisions": list_recent_revisions(session, EntityKind.DEV_TASK, task.id),
        "edges": edges,
    }


def get_ui_spec(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
) -> dict[str, Any]:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    try:
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=ref,
            kind=EntityKind.UI_SPEC.value,
            intent=RefIntent.READ,
        )
        spec = load_entity(session, EntityKind.UI_SPEC, UUID(resolved.candidate.entity_id))
    except DomainError as exc:
        if exc.code not in {ErrorCode.NOT_FOUND, ErrorCode.AMBIGUOUS_REF}:
            raise
        resolved = resolve_ref(
            session,
            principal,
            project_key=project.key,
            ref=ref,
            kind=EntityKind.PRD_ITEM.value,
            intent=RefIntent.READ,
        )
        from vcl.db.models import UiSpec

        spec = session.exec(
            select(UiSpec)
            .where(UiSpec.prd_item_id == UUID(resolved.candidate.entity_id))
            .order_by(col(UiSpec.updated_at).desc())
        ).first()
        if spec is None:
            raise DomainError(
                ErrorCode.NOT_FOUND,
                f"no UI spec attached to {resolved.candidate.code}",
            ) from exc
        resolved_meta = resolved.metadata()
        resolved_meta["ui_spec_code"] = spec.code
        payload = serialize_artifact(session, EntityKind.UI_SPEC, spec)
        payload["resolved"] = resolved_meta
        payload["images"] = _images(session, spec.id)
        return payload
    payload = serialize_artifact(session, EntityKind.UI_SPEC, spec)
    payload["resolved"] = resolved.metadata()
    payload["images"] = _images(session, spec.id)
    return payload


def _images(session: Session, ui_spec_id: UUID) -> list[dict[str, Any]]:
    from vcl.db.models import UiSpecImage

    rows = session.exec(
        select(UiSpecImage)
        .where(UiSpecImage.ui_spec_id == ui_spec_id)
        .order_by(col(UiSpecImage.sort_order), col(UiSpecImage.created_at))
    ).all()
    return [
        {
            "id": str(row.id),
            "path": row.path,
            "sha256": row.sha256,
            "caption": row.caption,
            "sort_order": row.sort_order,
        }
        for row in rows
    ]


def _walk(
    session: Session,
    project_id: UUID,
    start_kind: EntityKind,
    start_id: UUID,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    links = session.exec(select(TraceLink).where(TraceLink.project_id == project_id)).all()
    adjacency: dict[tuple[str, str], list[TraceLink]] = {}
    for link in links:
        adjacency.setdefault((link.from_kind, str(link.from_id)), []).append(link)
        adjacency.setdefault((link.to_kind, str(link.to_id)), []).append(link)

    seen: set[tuple[str, str]] = set()
    queue: list[tuple[EntityKind, UUID]] = [(start_kind, start_id)]
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    edge_ids: set[str] = set()
    while queue:
        kind, entity_id = queue.pop(0)
        key = (kind.value, str(entity_id))
        if key in seen:
            continue
        seen.add(key)
        entity = load_entity(session, kind, entity_id)
        nodes.append(serialize_artifact(session, kind, entity))
        for link in adjacency.get(key, []):
            if str(link.id) not in edge_ids:
                edge_ids.add(str(link.id))
                edges.append(
                    {
                        "from_kind": link.from_kind,
                        "from_id": str(link.from_id),
                        "to_kind": link.to_kind,
                        "to_id": str(link.to_id),
                        "rel": link.rel,
                    }
                )
            other_kind = link.to_kind if link.from_id == entity_id else link.from_kind
            other_id = link.to_id if link.from_id == entity_id else link.from_id
            queue.append((EntityKind(other_kind), other_id))
    return nodes, edges


def _require_one_end_write(principal: Principal, left: EntityKind, right: EntityKind) -> None:
    if can_write_kind(principal, left) or can_write_kind(principal, right):
        return
    raise DomainError(
        ErrorCode.FORBIDDEN,
        "linking requires write permission on at least one end",
        hint="QA can link a test case to a PRD item, but cannot link two PM/dev artifacts.",
    )


def _parse_rel(rel: str) -> TraceRel:
    try:
        return TraceRel(rel.strip())
    except ValueError as exc:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'invalid rel "{rel}"',
            hint=(
                "Use derives, specifies, constrains, designs, "
                "implements, verifies, reports, or addresses."
            ),
        ) from exc
