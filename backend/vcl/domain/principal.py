"""Authenticated caller identity shared by API, MCP, and CLI."""

from dataclasses import dataclass
from uuid import UUID

from vcl.domain.enums import KeyChannel, UserRole, UserStatus
from vcl.domain.ids import ApiKeyId, ProjectId, UserId


@dataclass(frozen=True, slots=True)
class UserIdentity:
    id: UserId
    name: str
    role: UserRole
    status: UserStatus


@dataclass(frozen=True, slots=True)
class ProjectAccess:
    id: ProjectId
    key: str
    name: str
    status: str = "active"


@dataclass(frozen=True, slots=True)
class Principal:
    user: UserIdentity
    role: UserRole
    projects: tuple[ProjectAccess, ...]
    key_id: ApiKeyId
    channel: KeyChannel
    session_id_hash: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "user": {
                "id": str(self.user.id),
                "name": self.user.name,
                "role": self.user.role.value,
                "status": self.user.status.value,
            },
            "role": self.role.value,
            "projects": [
                {
                    "id": str(project.id),
                    "key": project.key,
                    "name": project.name,
                    "status": project.status,
                }
                for project in self.projects
            ],
            "key_id": str(self.key_id),
            "channel": self.channel.value,
        }

    def project_by_key(self, key: str) -> ProjectAccess | None:
        needle = key.strip()
        for project in self.projects:
            if project.key == needle:
                return project
        return None


def as_uuid(value: UUID | str) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))
