"""API key authentication shared by API, MCP, and CLI."""

from sqlmodel import Session, col, select

from vcl.db.models import ApiKey, Project, ProjectMember, User
from vcl.domain.clock import utcnow
from vcl.domain.enums import Channel, KeyChannel, UserRole, UserStatus
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.ids import ApiKeyId, ProjectId, UserId
from vcl.domain.keys import extract_bearer, hash_secret, hashes_match, parse_key
from vcl.domain.principal import Principal, ProjectAccess, UserIdentity
from vcl.services.audit import record_audit

_DUMMY_HASH = hash_secret("vcl_xxxxxxxx_dummy-secret-for-timing")


def authenticate_api_key(
    session: Session,
    raw_key: str | None,
    *,
    channel: KeyChannel,
    authorization: str | None = None,
) -> Principal:
    plaintext = raw_key
    if plaintext is None:
        plaintext = extract_bearer(authorization)
    if plaintext is None:
        raise DomainError(
            ErrorCode.UNAUTHENTICATED,
            "missing API key",
            hint="Send Authorization: Bearer vcl_<prefix>_<secret>.",
        )

    parsed = parse_key(plaintext)
    candidate_hash = hash_secret(plaintext)
    api_key: ApiKey | None = None
    if parsed is not None:
        api_key = session.exec(select(ApiKey).where(ApiKey.prefix == parsed.prefix)).first()

    stored_hash = api_key.secret_hash if api_key is not None else _DUMMY_HASH
    if api_key is None or parsed is None or not hashes_match(stored_hash, candidate_hash):
        raise DomainError(
            ErrorCode.UNAUTHENTICATED,
            "invalid API key",
            hint="Check VCL_API_KEY or ~/.config/vcl/credentials.",
        )

    now = utcnow()
    if api_key.revoked_at is not None:
        raise DomainError(ErrorCode.KEY_REVOKED, "API key has been revoked")
    if api_key.expires_at is not None and api_key.expires_at <= now:
        raise DomainError(ErrorCode.KEY_EXPIRED, "API key has expired")

    user = session.get(User, api_key.user_id)
    if user is None:
        raise DomainError(ErrorCode.UNAUTHENTICATED, "API key owner no longer exists")
    if user.status != UserStatus.ACTIVE.value:
        raise DomainError(ErrorCode.USER_DISABLED, "user is disabled")

    api_key.last_used_at = now
    api_key.last_channel = channel.value
    session.add(api_key)

    projects = _projects_for_user(session, user)
    principal = Principal(
        user=UserIdentity(
            id=UserId(user.id),
            name=user.name,
            role=UserRole(user.role),
            status=UserStatus(user.status),
        ),
        role=UserRole(user.role),
        projects=projects,
        key_id=ApiKeyId(api_key.id),
        channel=channel,
    )
    record_audit(
        session,
        channel=_audit_channel(channel),
        action="auth.whoami",
        summary=f"whoami for {user.name} via {channel.value}",
        actor_user_id=user.id,
        api_key_id=api_key.id,
        target_kind="user",
        target_id=str(user.id),
    )
    session.flush()
    return principal


def _projects_for_user(session: Session, user: User) -> tuple[ProjectAccess, ...]:
    if user.role == UserRole.ADMIN.value:
        rows = session.exec(select(Project).order_by(col(Project.key))).all()
    else:
        rows = session.exec(
            select(Project)
            .join(ProjectMember, col(ProjectMember.project_id) == col(Project.id))
            .where(ProjectMember.user_id == user.id)
            .order_by(col(Project.key))
        ).all()
    return tuple(ProjectAccess(id=ProjectId(row.id), key=row.key, name=row.name) for row in rows)


def _audit_channel(channel: KeyChannel) -> Channel:
    return Channel(channel.value)
