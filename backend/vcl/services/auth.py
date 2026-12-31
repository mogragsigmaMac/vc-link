"""API key and web session authentication shared by API, MCP, and CLI."""

from sqlmodel import Session, col, select

from vcl.db.models import ApiKey, Project, ProjectMember, User, WebSession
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
    audit_action: str | None = None,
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

    principal = _principal_for(session, user, api_key, channel)
    if audit_action is not None:
        record_audit(
            session,
            channel=_audit_channel(channel),
            action=audit_action,
            summary=f"{audit_action} for {user.name} via {channel.value}",
            actor_user_id=user.id,
            api_key_id=api_key.id,
            target_kind="user",
            target_id=str(user.id),
        )
    session.flush()
    return principal


def authenticate_web_session(session: Session, token: str | None) -> Principal:
    if token is None or not token.strip():
        raise DomainError(
            ErrorCode.UNAUTHENTICATED,
            "missing web session",
            hint="Log in with POST /api/v1/auth/login.",
        )
    token_hash = hash_secret(token.strip())
    row = session.get(WebSession, token_hash)
    now = utcnow()
    api_key = session.get(ApiKey, row.api_key_id) if row is not None else None
    # Revoking a key also revokes its sessions, so name the key first: it is the actual cause.
    if api_key is not None and api_key.revoked_at is not None:
        raise DomainError(ErrorCode.KEY_REVOKED, "API key has been revoked")
    if row is None or api_key is None or row.revoked_at is not None or row.expires_at <= now:
        raise DomainError(
            ErrorCode.UNAUTHENTICATED,
            "web session is invalid or expired",
            hint="Log in again with your API key.",
        )
    if api_key.expires_at is not None and api_key.expires_at <= now:
        raise DomainError(ErrorCode.KEY_EXPIRED, "API key has expired")
    user = session.get(User, row.user_id)
    if user is None:
        raise DomainError(ErrorCode.UNAUTHENTICATED, "session user no longer exists")
    if user.status != UserStatus.ACTIVE.value:
        raise DomainError(ErrorCode.USER_DISABLED, "user is disabled")

    api_key.last_used_at = now
    api_key.last_channel = KeyChannel.WEB.value
    session.add(api_key)
    principal = _principal_for(session, user, api_key, KeyChannel.WEB)
    return Principal(
        user=principal.user,
        role=principal.role,
        projects=principal.projects,
        key_id=principal.key_id,
        channel=principal.channel,
        session_id_hash=row.id_hash,
    )


def _principal_for(
    session: Session,
    user: User,
    api_key: ApiKey,
    channel: KeyChannel,
) -> Principal:
    return Principal(
        user=UserIdentity(
            id=UserId(user.id),
            name=user.name,
            role=UserRole(user.role),
            status=UserStatus(user.status),
        ),
        role=UserRole(user.role),
        projects=_projects_for_user(session, user),
        key_id=ApiKeyId(api_key.id),
        channel=channel,
    )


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
    return tuple(
        ProjectAccess(id=ProjectId(row.id), key=row.key, name=row.name, status=row.status)
        for row in rows
    )


def _audit_channel(channel: KeyChannel) -> Channel:
    return Channel(channel.value)
