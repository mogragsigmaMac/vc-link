"""Append-only audit writes."""

from uuid import UUID

from sqlmodel import Session

from vcl.db.models import AuditEvent
from vcl.domain.enums import Channel


def record_audit(
    session: Session,
    *,
    channel: Channel,
    action: str,
    summary: str,
    actor_user_id: UUID | None = None,
    api_key_id: UUID | None = None,
    project_id: UUID | None = None,
    target_kind: str | None = None,
    target_id: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        project_id=project_id,
        actor_user_id=actor_user_id,
        api_key_id=api_key_id,
        channel=channel.value,
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        summary=summary,
    )
    session.add(event)
    session.flush()
    return event
