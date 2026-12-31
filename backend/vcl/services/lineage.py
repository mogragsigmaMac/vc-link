"""Where artifacts sit on the traceability chain: list rows and the bar on each detail view."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import ImpactFlag, PrdItem, TestRun, TraceLink, User
from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.enums import EntityKind, RefIntent
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.domain.trace_rules import chain_position
from vcl.services.access import require_project
from vcl.services.artifacts import ARTIFACT_MODELS
from vcl.services.links import Node, adjacency, downstream_edges, reachable
from vcl.services.refs import load_entity, resolve_ref


def list_artifacts(
    session: Session, principal: Principal, *, project_key: str, kind: str
) -> dict[str, Any]:
    """All artifacts of one kind without their Markdown, newest change first."""
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    parsed = _artifact_kind(kind)
    model = ARTIFACT_MODELS[parsed]
    rows = session.exec(
        select(model)
        .where(model.project_id == project.id)
        .order_by(col(model.updated_at).desc(), col(model.code).desc())
    ).all()
    chain = _Chain(session, project.id)
    describe = _describer(session, project.id, parsed)
    return {
        "project": project.key,
        "kind": parsed.value,
        "items": [
            {
                "id": str(row.id),
                "kind": parsed.value,
                "code": row.code,
                "title": row.title,
                "status": row.status,
                "version": row.version,
                "updated_at": row.updated_at.isoformat(),
                "upstream": chain.upstream((parsed, row.id)),
                "downstream": chain.downstream((parsed, row.id)),
                "open_impact_flags": chain.flags.get((parsed, row.id), []),
                **describe(row),
            }
            for row in rows
        ],
    }


def get_lineage(
    session: Session, principal: Principal, *, project_key: str, ref: str, kind: str | None = None
) -> dict[str, Any]:
    """What one artifact comes from, what depends on it, and its own links by relation."""
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=kind,
        intent=RefIntent.READ,
        allowed=ARTIFACTS,
    )
    node: Node = (resolved.candidate.kind, UUID(resolved.candidate.entity_id))
    chain = _Chain(session, project.id)
    links = session.exec(
        select(TraceLink)
        .where(
            TraceLink.project_id == project.id,
            (col(TraceLink.from_id) == node[1]) | (col(TraceLink.to_id) == node[1]),
        )
        .order_by(col(TraceLink.created_at), col(TraceLink.id))
    ).all()
    return {
        "resolved": resolved.metadata(),
        "current": chain.describe(node),
        "upstream": chain.upstream(node),
        "downstream": chain.downstream(node),
        "links": [
            {
                "id": str(link.id),
                "rel": link.rel,
                "from": chain.describe((EntityKind(link.from_kind), link.from_id)),
                "to": chain.describe((EntityKind(link.to_kind), link.to_id)),
            }
            for link in links
        ],
    }


class _Chain:
    """One project's links and open flags, loaded once and read for many items."""

    def __init__(self, session: Session, project_id: UUID) -> None:
        self._session = session
        edges = downstream_edges(session, project_id)
        self._children = adjacency(edges)
        self._parents = adjacency([(child, parent) for parent, child in edges])
        self._known: dict[Node, dict[str, Any]] = {}
        self.flags: dict[Node, list[str]] = {}
        for flag in session.exec(
            select(ImpactFlag)
            .where(ImpactFlag.project_id == project_id, col(ImpactFlag.acked_at).is_(None))
            .order_by(col(ImpactFlag.code))
        ).all():
            node = (EntityKind(flag.entity_kind), flag.entity_id)
            self.flags.setdefault(node, []).append(flag.code)

    def upstream(self, node: Node) -> list[dict[str, Any]]:
        return self._ordered(reachable(self._parents, [node]))

    def downstream(self, node: Node) -> list[dict[str, Any]]:
        return self._ordered(reachable(self._children, [node]))

    def describe(self, node: Node) -> dict[str, Any]:
        if node not in self._known:
            entity = load_entity(self._session, *node)
            self._known[node] = {
                "kind": node[0].value,
                "code": entity.code,
                # Test runs have neither a title nor a status.
                "title": getattr(entity, "title", entity.code),
                "status": getattr(entity, "status", None),
                "open_impact_flags": self.flags.get(node, []),
            }
        return self._known[node]

    def _ordered(self, nodes: list[Node]) -> list[dict[str, Any]]:
        described = [(chain_position(node[0]), self.describe(node)) for node in nodes]
        described.sort(key=lambda pair: (pair[0], pair[1]["code"]))
        return [item for _, item in described]


def _describer(
    session: Session, project_id: UUID, kind: EntityKind
) -> Callable[[Any], dict[str, Any]]:
    """The extra columns of one kind, with referenced names loaded in one query."""
    if kind == EntityKind.RAW_REQUIREMENT:
        return lambda row: {"source": row.source}
    if kind == EntityKind.UI_SPEC:
        prds = {
            row.id: row
            for row in session.exec(select(PrdItem).where(PrdItem.project_id == project_id)).all()
        }
        return lambda row: {
            "prd": prds[row.prd_item_id].code,
            "prd_title": prds[row.prd_item_id].title,
        }
    if kind == EntityKind.SYSTEM_DESIGN:
        return lambda row: {"design_kind": row.kind}
    if kind == EntityKind.DEV_TASK:
        names = {user.id: user.name for user in session.exec(select(User)).all()}
        return lambda row: {"assignee": names.get(row.assignee_id), "origin": row.origin}
    if kind == EntityKind.TEST_CASE:
        runs = {
            run.id: run.code
            for run in session.exec(select(TestRun).where(TestRun.project_id == project_id)).all()
        }
        return lambda row: {
            "last_result": row.last_result,
            "last_run": runs.get(row.last_run_id),
        }
    return lambda row: {}


def _artifact_kind(raw: str) -> EntityKind:
    try:
        kind = EntityKind(raw.strip())
    except ValueError:
        kind = EntityKind.EVIDENCE
    if kind not in ARTIFACTS:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f'kind "{raw}" cannot be listed here',
            hint=f"Use one of: {', '.join(item.value for item in ARTIFACTS)}.",
        )
    return kind
