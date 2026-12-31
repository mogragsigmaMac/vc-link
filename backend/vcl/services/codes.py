"""Allocate project-scoped codes such as PRD-007."""

from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col

from vcl.db.models import CodeCounter
from vcl.domain.artifacts import format_code
from vcl.domain.enums import EntityKind


def next_code(session: Session, project_id: UUID, kind: EntityKind) -> str:
    """Reserve the next number in one statement, so concurrent creates cannot share it."""
    statement = (
        insert(CodeCounter)
        .values(project_id=project_id, entity_kind=kind.value, next_value=2)
        .on_conflict_do_update(
            index_elements=["project_id", "entity_kind"],
            set_={"next_value": col(CodeCounter.next_value) + 1},
        )
        .returning(col(CodeCounter.next_value))
    )
    return format_code(kind, int(session.execute(statement).scalar_one()) - 1)
