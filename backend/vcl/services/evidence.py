"""Evidence files on the local data directory, each owned by at most one record."""

from __future__ import annotations

import hashlib
import mimetypes
import re
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID, uuid4

from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from vcl.db.models import Evidence, Project, TestFeedback, TestRun, TestRunResult
from vcl.db.settings import get_settings
from vcl.domain.enums import EntityKind, EvidenceKind, RefIntent
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal
from vcl.domain.rbac import Operation, require_operation
from vcl.services.access import require_project, user_name
from vcl.services.audit import audit_as
from vcl.services.codes import next_code
from vcl.services.refs import resolve_ref

MCP_EVIDENCE_LIMIT = 2 * 1024 * 1024
_CHUNK = 1024 * 1024
_IMAGE_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"GIF87a": "image/gif",
    b"GIF89a": "image/gif",
}


@dataclass(frozen=True, slots=True)
class EvidenceFile:
    path: Path
    filename: str
    media_type: str
    size: int


def upload_evidence(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    filename: str,
    source: BinaryIO,
    kind: str | None = None,
) -> dict[str, Any]:
    require_operation(principal, Operation.UPLOAD_EVIDENCE)
    project = require_project(session, principal, project_key, write=True)
    parsed_kind = _evidence_kind(kind, filename)
    evidence_id = uuid4()
    relative = Path("evidence") / str(project.id) / f"{evidence_id}_{_safe_name(filename)}"
    destination = get_settings().data_dir / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        digest, size = _store(source, destination)
        if size == 0:
            raise DomainError(ErrorCode.VALIDATION_ERROR, "evidence file is empty")
        row = Evidence(
            id=evidence_id,
            project_id=project.id,
            code=next_code(session, project.id, EntityKind.EVIDENCE),
            kind=parsed_kind.value,
            path=str(relative),
            sha256=digest,
            size=size,
            uploaded_by=principal.user.id,
        )
        session.add(row)
        session.flush()
        audit_as(
            session,
            principal,
            project_id=project.id,
            action="evidence.upload",
            summary=f"uploaded {row.code} ({row.kind}, {size} bytes)",
            target_kind=EntityKind.EVIDENCE,
            target_id=row.id,
        )
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return serialize_evidence(session, row) | {"evidence_id": row.code}


def upload_evidence_inline(
    session: Session,
    principal: Principal,
    *,
    project_key: str,
    filename: str,
    content: bytes,
    kind: str | None = None,
) -> dict[str, Any]:
    """MCP path: text or a small image only, so agents do not carry large payloads."""
    if len(content) > MCP_EVIDENCE_LIMIT:
        raise DomainError(
            ErrorCode.PAYLOAD_TOO_LARGE,
            f"MCP evidence is limited to 2 MB; this file is {len(content)} bytes",
            hint=(
                "Upload it with the CLI: "
                f"vcl evidence upload --project {project_key} --file {_safe_name(filename)}"
            ),
        )
    if _image_type(content) is None and _as_text(content) is None:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "MCP evidence must be UTF-8 text or a PNG, JPEG, GIF, or WebP image",
            hint=(
                "Upload other files with the CLI: "
                f"vcl evidence upload --project {project_key} --file {_safe_name(filename)}"
            ),
        )
    return upload_evidence(
        session,
        principal,
        project_key=project_key,
        filename=filename,
        source=BytesIO(content),
        kind=kind,
    )


def get_evidence(
    session: Session, principal: Principal, *, project_key: str, ref: str
) -> dict[str, Any]:
    row, resolved = _find(session, principal, project_key, ref)
    return serialize_evidence(session, row) | {"resolved": resolved}


def list_unattached_evidence(
    session: Session, principal: Principal, *, project_key: str
) -> dict[str, Any]:
    """Uploads no run or feedback has claimed yet, newest first."""
    require_operation(principal, Operation.READ_REPORTS)
    project = require_project(session, principal, project_key)
    rows = session.exec(
        select(Evidence)
        .where(
            Evidence.project_id == project.id,
            col(Evidence.test_run_id).is_(None),
            col(Evidence.test_run_result_id).is_(None),
            col(Evidence.feedback_id).is_(None),
        )
        .order_by(col(Evidence.created_at).desc())
    ).all()
    return {"project": project.key, "evidence": [serialize_evidence(session, row) for row in rows]}


def open_evidence(
    session: Session, principal: Principal, *, project_key: str, ref: str
) -> EvidenceFile:
    row, _ = _find(session, principal, project_key, ref)
    path = get_settings().data_dir / row.path
    if not path.is_file():
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f"the file for {row.code} is missing on the server",
            hint="Check VCL_DATA_DIR and restore the evidence directory from backup.",
        )
    name = _filename(row)
    return EvidenceFile(
        path=path,
        filename=name,
        media_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
        size=row.size,
    )


def read_inline(file: EvidenceFile) -> tuple[str | None, tuple[bytes, str] | None]:
    """Text or (bytes, media type) of an image, when small enough to return over MCP."""
    if file.size > MCP_EVIDENCE_LIMIT:
        return None, None
    content = file.path.read_bytes()
    image_type = _image_type(content)
    if image_type is not None:
        return None, (content, image_type)
    return _as_text(content), None


def lock_evidence(session: Session, project_id: UUID, refs: Iterable[str]) -> dict[str, Evidence]:
    """Lock the referenced rows and index them by the ref given. Unknown refs are absent."""
    wanted = {ref.strip() for ref in refs}
    ids = {parsed for ref in wanted if (parsed := _as_uuid(ref)) is not None}
    rows = session.exec(
        select(Evidence)
        .where(
            Evidence.project_id == project_id,
            or_(
                func.upper(Evidence.code).in_([ref.upper() for ref in wanted]),
                col(Evidence.id).in_(ids),
            ),
        )
        .order_by(col(Evidence.id))
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    by_key = {row.code: row for row in rows} | {str(row.id): row for row in rows}
    found: dict[str, Evidence] = {}
    for ref in wanted:
        row = by_key.get(ref.upper()) or by_key.get(str(_as_uuid(ref)))
        if row is not None:
            found[ref] = row
    return found


def claim_evidence(
    session: Session,
    locked: dict[str, Evidence],
    refs: list[str],
    *,
    owner: str,
    required: bool,
    claimed: dict[UUID, str],
) -> list[Evidence]:
    """Pick the rows one owner may take, recording them in `claimed` for the whole request."""
    unique = list(dict.fromkeys(ref.strip() for ref in refs))
    unknown = [ref for ref in unique if ref not in locked]
    if required and len(unknown) == len(unique):
        raise DomainError(
            ErrorCode.EVIDENCE_REQUIRED,
            f"{owner} needs at least one evidence file from this project",
            hint=(
                "Upload one with vcl evidence upload --project VCL --file run.log, "
                "then pass its code."
            ),
            details={"owner": owner, "unknown": unknown},
        )
    if unknown:
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f"evidence not found in this project: {', '.join(unknown)}",
            hint="Use the EV code returned by vcl evidence upload.",
            details={"ref": unknown[0]},
        )
    rows: list[Evidence] = []
    for ref in unique:
        row = locked[ref]
        holder = claimed.get(row.id)
        if holder == owner:
            continue
        if holder is None and (attached := _owner(session, row)) is not None:
            holder = attached["code"]
        if holder is not None:
            raise DomainError(
                ErrorCode.CONFLICT,
                f"{row.code} is already attached to {holder}",
                hint="Evidence has one owner. Upload the file again to use it here too.",
                details={"evidence": row.code},
            )
        claimed[row.id] = owner
        rows.append(row)
    return rows


def evidence_of(
    session: Session,
    *,
    test_run_id: UUID | None = None,
    test_run_result_id: UUID | None = None,
    feedback_id: UUID | None = None,
) -> list[dict[str, Any]]:
    statement = select(Evidence).order_by(col(Evidence.created_at), col(Evidence.code))
    if test_run_id is not None:
        statement = statement.where(Evidence.test_run_id == test_run_id)
    elif test_run_result_id is not None:
        statement = statement.where(Evidence.test_run_result_id == test_run_result_id)
    else:
        statement = statement.where(Evidence.feedback_id == feedback_id)
    return [serialize_evidence(session, row) for row in session.exec(statement).all()]


def serialize_evidence(session: Session, row: Evidence) -> dict[str, Any]:
    project = session.get(Project, row.project_id)
    project_key = project.key if project is not None else ""
    return {
        "id": str(row.id),
        "project": project_key,
        "code": row.code,
        "kind": row.kind,
        "filename": _filename(row),
        "sha256": row.sha256,
        "size": row.size,
        "owner": _owner(session, row),
        "uploaded_by": user_name(session, row.uploaded_by),
        "created_at": row.created_at.isoformat(),
        "content_path": f"/api/v1/evidence/content?project={project_key}&ref={row.code}",
    }


def _find(
    session: Session, principal: Principal, project_key: str, ref: str
) -> tuple[Evidence, dict[str, str]]:
    require_operation(principal, Operation.READ_REPORTS)
    resolved = resolve_ref(
        session,
        principal,
        project_key=project_key,
        ref=ref,
        kind=EntityKind.EVIDENCE.value,
        intent=RefIntent.READ,
    )
    row = session.get(Evidence, UUID(resolved.candidate.entity_id))
    if row is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"evidence {ref} was not found")
    return row, resolved.metadata()


def _owner(session: Session, row: Evidence) -> dict[str, str] | None:
    if row.feedback_id is not None:
        feedback = session.get(TestFeedback, row.feedback_id)
        return {"kind": "test_feedback", "code": feedback.code} if feedback else None
    run_id = row.test_run_id
    kind = "test_run"
    if row.test_run_result_id is not None:
        result = session.get(TestRunResult, row.test_run_result_id)
        run_id = result.test_run_id if result is not None else None
        kind = "test_run_result"
    run = session.get(TestRun, run_id) if run_id is not None else None
    return {"kind": kind, "code": run.code} if run is not None else None


def _store(source: BinaryIO, destination: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with destination.open("wb") as target:
        while chunk := source.read(_CHUNK):
            digest.update(chunk)
            size += len(chunk)
            target.write(chunk)
    return digest.hexdigest(), size


def _safe_name(filename: str) -> str:
    name = re.sub(r"[^\w.-]+", "_", Path(filename).name)
    # Keep the end, where the extension is. 50 characters fit the 255-byte limit in any script.
    return name[-50:].lstrip("._") or "evidence.bin"


def _filename(row: Evidence) -> str:
    return Path(row.path).name.removeprefix(f"{row.id}_")


def _evidence_kind(raw: str | None, filename: str) -> EvidenceKind:
    if raw is not None:
        try:
            return EvidenceKind(raw.strip().lower())
        except ValueError as exc:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                f'invalid evidence kind "{raw}"',
                hint="Use screenshot, log, recording, or output.",
            ) from exc
    media = mimetypes.guess_type(filename)[0] or ""
    if media.startswith("image/"):
        return EvidenceKind.SCREENSHOT
    if media.startswith("video/"):
        return EvidenceKind.RECORDING
    if Path(filename).suffix.lower() == ".log":
        return EvidenceKind.LOG
    return EvidenceKind.OUTPUT


def _image_type(content: bytes) -> str | None:
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    for signature, media in _IMAGE_SIGNATURES.items():
        if content.startswith(signature):
            return media
    return None


def _as_text(content: bytes) -> str | None:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\x00" in text else text


def _as_uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None
