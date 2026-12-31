"""UI spec image storage on the local server directory."""

from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlmodel import Session, col, select

from vcl.db.models import UiSpec, UiSpecImage
from vcl.db.settings import get_settings
from vcl.domain.enums import Channel, EntityKind, RefIntent
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation, require_write_kind
from vcl.services.access import require_project
from vcl.services.audit import record_audit
from vcl.services.refs import resolve_ref

MCP_IMAGE_LIMIT = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ImageFile:
    path: Path
    filename: str
    media_type: str


def open_ui_spec_image(
    session: Session, principal: Principal, *, project_key: str, image_id: UUID
) -> ImageFile:
    require_operation(principal, Operation.READ_PROJECT)
    project = require_project(session, principal, project_key)
    row = session.exec(
        select(UiSpecImage)
        .join(UiSpec, col(UiSpec.id) == col(UiSpecImage.ui_spec_id))
        .where(UiSpecImage.id == image_id, UiSpec.project_id == project.id)
    ).first()
    if row is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"UI spec image {image_id} was not found")
    path = get_settings().data_dir / row.path
    if not path.is_file():
        raise DomainError(
            ErrorCode.NOT_FOUND,
            "the image file is missing on the server",
            hint="Check VCL_DATA_DIR and restore the image directory from backup.",
        )
    name = path.name.removeprefix(f"{row.id}_")
    return ImageFile(
        path=path,
        filename=name,
        media_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
    )


def upload_ui_spec_image(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    ref: str,
    filename: str,
    content: bytes,
    caption: str = "",
    mcp_limit: bool = False,
) -> dict[str, Any]:
    require_write_kind(principal, EntityKind.UI_SPEC)
    if mcp_limit and len(content) > MCP_IMAGE_LIMIT:
        raise DomainError(
            ErrorCode.PAYLOAD_TOO_LARGE,
            "MCP image uploads are limited to 2 MB",
            hint=(
                "Use the CLI for files over 2 MB: "
                "vcl ui-spec image upload UIS-002 --file mockup.png"
            ),
        )
    if not content:
        raise DomainError(ErrorCode.VALIDATION_ERROR, "image file is empty")
    project = require_project(session, principal, project_key, write=True)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project.key,
        ref=ref,
        kind=EntityKind.UI_SPEC.value,
        intent=RefIntent.WRITE,
    )
    spec = session.get(UiSpec, UUID(resolved.candidate.entity_id))
    if spec is None:
        raise DomainError(ErrorCode.NOT_FOUND, "UI spec was not found")

    digest = hashlib.sha256(content).hexdigest()
    image_id = uuid4()
    safe_name = Path(filename).name or "image.bin"
    relative = Path("ui-spec-images") / str(project.id) / str(spec.id) / f"{image_id}_{safe_name}"
    destination = get_settings().data_dir / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)

    current_max = session.exec(
        select(UiSpecImage.sort_order)
        .where(UiSpecImage.ui_spec_id == spec.id)
        .order_by(col(UiSpecImage.sort_order).desc())
    ).first()
    sort_order = 0 if current_max is None else int(current_max) + 1
    row = UiSpecImage(
        id=image_id,
        ui_spec_id=spec.id,
        path=str(relative),
        sha256=digest,
        caption=caption,
        sort_order=sort_order,
    )
    session.add(row)
    record_audit(
        session,
        channel=Channel(principal.channel.value),
        action="ui_spec.image.upload",
        summary=f"uploaded image for {spec.code}",
        actor_user_id=principal.user.id,
        api_key_id=principal.key_id,
        project_id=project.id,
        target_kind="ui_spec_image",
        target_id=str(row.id),
    )
    session.flush()
    return {
        "id": str(row.id),
        "ui_spec": spec.code,
        "path": row.path,
        "sha256": row.sha256,
        "caption": row.caption,
        "sort_order": row.sort_order,
        "resolved": resolved.metadata(),
    }
