"""Row locks that serialize state changes on one record or one submission key."""

from typing import Any
from uuid import UUID

from sqlmodel import Session, select

from vcl.db.models import Project
from vcl.domain.errors import DomainError, ErrorCode


def lock_row[M](session: Session, model: type[M], row_id: UUID) -> M:
    """Reload a row FOR UPDATE, discarding any copy read before the lock was held."""
    row = session.get(model, row_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"{model.__name__} {row_id} was not found")
    return row


def find_by_idempotency_key[M](
    session: Session, model: type[M], project_id: UUID, key: str | None
) -> M | None:
    """Return the record already created with this key.

    Holding the project lock until commit makes a concurrent retry wait and then find the
    first record instead of failing on the unique constraint.
    """
    if key is None:
        return None
    session.exec(
        select(Project.id).where(Project.id == project_id).with_for_update(key_share=True)
    ).one()
    table: Any = model
    found: M | None = session.exec(
        select(table).where(table.project_id == project_id, table.idempotency_key == key)
    ).first()
    return found
