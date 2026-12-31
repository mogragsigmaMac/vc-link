"""TraceLink storage helpers shared by linking, impact, and feedback services."""

from uuid import UUID

from sqlmodel import Session, col, select

from vcl.db.models import TraceLink
from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.enums import EntityKind, TraceRel
from vcl.domain.principal import Principal
from vcl.domain.trace_rules import IMPACTED_KINDS, points_downstream

Node = tuple[EntityKind, UUID]


def ensure_link(
    session: Session,
    principal: Principal,
    project_id: UUID,
    source: Node,
    target: Node,
    rel: TraceRel,
) -> tuple[TraceLink, bool]:
    """Return the link and whether this call created it."""
    existing = session.exec(
        select(TraceLink).where(
            TraceLink.from_kind == source[0].value,
            TraceLink.from_id == source[1],
            TraceLink.to_kind == target[0].value,
            TraceLink.to_id == target[1],
            TraceLink.rel == rel.value,
        )
    ).first()
    if existing is not None:
        return existing, False
    link = TraceLink(
        project_id=project_id,
        from_kind=source[0].value,
        from_id=source[1],
        to_kind=target[0].value,
        to_id=target[1],
        rel=rel.value,
        created_by=principal.user.id,
    )
    session.add(link)
    session.flush()
    return link, True


def linked_from(session: Session, target: Node, rel: TraceRel, from_kind: EntityKind) -> list[UUID]:
    return list(
        session.exec(
            select(TraceLink.from_id).where(
                TraceLink.to_kind == target[0].value,
                TraceLink.to_id == target[1],
                TraceLink.rel == rel.value,
                TraceLink.from_kind == from_kind.value,
            )
        ).all()
    )


def linked_to(session: Session, source: Node, rel: TraceRel, to_kind: EntityKind) -> list[UUID]:
    return list(
        session.exec(
            select(TraceLink.to_id).where(
                TraceLink.from_kind == source[0].value,
                TraceLink.from_id == source[1],
                TraceLink.rel == rel.value,
                TraceLink.to_kind == to_kind.value,
            )
        ).all()
    )


def downstream_edges(session: Session, project_id: UUID) -> list[tuple[Node, Node]]:
    """Every artifact link in the project as (upstream, downstream), oldest first."""
    kinds = [kind.value for kind in ARTIFACTS]
    links = session.exec(
        select(TraceLink)
        .where(
            TraceLink.project_id == project_id,
            col(TraceLink.from_kind).in_(kinds),
            col(TraceLink.to_kind).in_(kinds),
        )
        .order_by(col(TraceLink.created_at), col(TraceLink.id))
    ).all()
    edges: list[tuple[Node, Node]] = []
    for link in links:
        source: Node = (EntityKind(link.from_kind), link.from_id)
        target: Node = (EntityKind(link.to_kind), link.to_id)
        if not points_downstream(source[0], target[0]):
            source, target = target, source
        edges.append((source, target))
    return edges


def adjacency(edges: list[tuple[Node, Node]]) -> dict[Node, list[Node]]:
    neighbours: dict[Node, list[Node]] = {}
    for source, target in edges:
        neighbours.setdefault(source, []).append(target)
    return neighbours


def reachable(neighbours: dict[Node, list[Node]], roots: list[Node]) -> list[Node]:
    """Nodes reachable from the roots, nearest first, without the roots themselves."""
    seen = set(roots)
    queue = list(roots)
    found: list[Node] = []
    while queue:
        for child in neighbours.get(queue.pop(0), []):
            if child not in seen:
                seen.add(child)
                queue.append(child)
                found.append(child)
    return found


def impacted_downstream(session: Session, project_id: UUID, roots: list[Node]) -> list[Node]:
    """Designs, tasks, and test cases reachable downstream of the roots, nearest first."""
    children = adjacency(downstream_edges(session, project_id))
    return [node for node in reachable(children, roots) if node[0] in IMPACTED_KINDS]
