"""Typed identifiers so a user id cannot be passed where a key id is required."""

from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
ProjectId = NewType("ProjectId", UUID)
ApiKeyId = NewType("ApiKeyId", UUID)
AuditEventId = NewType("AuditEventId", UUID)
