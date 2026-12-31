"""MCP tools mounted at /mcp. Auth uses the same Principal service as the API."""

from __future__ import annotations

import base64
from collections.abc import Callable
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from sqlmodel import Session

from vcl.db.session import get_engine
from vcl.domain.enums import KeyChannel, RefIntent
from vcl.domain.errors import DomainError
from vcl.domain.principal import Principal
from vcl.services import artifacts as artifact_service
from vcl.services import builds as build_service
from vcl.services import images as image_service
from vcl.services import inbox as inbox_service
from vcl.services import projects as project_service
from vcl.services import refs as ref_service
from vcl.services import revisions as revision_service
from vcl.services import trace as trace_service
from vcl.services.auth import authenticate_api_key

mcp = FastMCP(
    name="vc-link",
    instructions="VC Link MCP server. Authenticate with Authorization: Bearer vcl_...",
)


def _authorization_header() -> str | None:
    headers = get_http_headers(include={"authorization"})
    return headers.get("authorization")


def _run(
    handler: Callable[[Session, Principal], dict[str, Any]],
    *,
    audit_whoami: bool = False,
) -> dict[str, Any]:
    session = Session(get_engine())
    try:
        principal = authenticate_api_key(
            session,
            None,
            channel=KeyChannel.MCP,
            authorization=_authorization_header(),
            audit_action="auth.whoami" if audit_whoami else None,
        )
        payload = handler(session, principal)
        session.commit()
        return payload
    except DomainError as exc:
        session.rollback()
        raise ValueError(f"{exc.code.value}: {exc.message}") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@mcp.tool
def whoami() -> dict[str, Any]:
    """Return the current Key's user, role, accessible projects, key id, and channel."""
    return _run(lambda _session, principal: principal.to_dict(), audit_whoami=True)


@mcp.tool
def list_projects() -> dict[str, Any]:
    """List projects the current caller can access."""
    return _run(
        lambda session, principal: {"projects": project_service.list_projects(session, principal)}
    )


@mcp.tool
def my_inbox() -> dict[str, Any]:
    """Return assigned unfinished DevTasks grouped by project."""
    return _run(lambda session, principal: inbox_service.my_inbox(session, principal))


@mcp.tool
def resolve_ref(
    project: str,
    ref: str,
    kind: str | None = None,
    intent: str = "read",
) -> dict[str, Any]:
    """Resolve a code or title inside one project. Writes reject substring-only matches."""
    parsed = RefIntent.WRITE if intent == "write" else RefIntent.READ

    def handler(session: Session, principal: Principal) -> dict[str, Any]:
        resolved = ref_service.resolve_ref(
            session, principal, project_key=project, ref=ref, kind=kind, intent=parsed
        )
        return {"resolved": resolved.metadata(), "item": resolved.candidate.as_public()}

    return _run(handler)


@mcp.tool
def search_items(
    project: str,
    query: str = "",
    kind: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    """Search items by title substring, optional kind, and optional status."""
    return _run(
        lambda session, principal: {
            "items": ref_service.search_items(
                session, principal, project_key=project, query=query, kind=kind, status=status
            )
        }
    )


@mcp.tool
def get_task_context(project: str, ref: str) -> dict[str, Any]:
    """Return a task plus upstream requirements, PRD, UI spec, design, and downstream cases."""
    return _run(
        lambda session, principal: trace_service.get_task_context(
            session, principal, project_key=project, ref=ref
        )
    )


@mcp.tool
def get_trace_chain(project: str, ref: str, kind: str | None = None) -> dict[str, Any]:
    """Return the upstream and downstream trace graph for any artifact ref."""
    return _run(
        lambda session, principal: trace_service.get_trace_chain(
            session, principal, project_key=project, ref=ref, kind=kind
        )
    )


@mcp.tool
def get_ui_spec(project: str, ref: str) -> dict[str, Any]:
    """Return a UI spec by its ref or by the parent PRD item ref."""
    return _run(
        lambda session, principal: trace_service.get_ui_spec(
            session, principal, project_key=project, ref=ref
        )
    )


@mcp.tool
def get_revision_diff(
    project: str,
    ref: str,
    from_version: int,
    to_version: int,
    kind: str | None = None,
) -> dict[str, Any]:
    """Return a unified Markdown diff and change note between two versions."""
    return _run(
        lambda session, principal: revision_service.get_revision_diff(
            session,
            principal,
            project_key=project,
            ref=ref,
            from_version=from_version,
            to_version=to_version,
            kind=kind,
        )
    )


@mcp.tool
def upsert_raw_requirement(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    source: str | None = None,
    status: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create or revise a raw requirement."""
    return _run(
        lambda session, principal: artifact_service.upsert_raw_requirement(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            source=source,
            status=status,
            change_note=change_note,
        )
    )


@mcp.tool
def upsert_prd_item(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    acceptance_md: str | None = None,
    status: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create or revise a PRD item."""
    return _run(
        lambda session, principal: artifact_service.upsert_prd_item(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            acceptance_md=acceptance_md,
            status=status,
            change_note=change_note,
        )
    )


@mcp.tool
def upsert_ui_spec(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    prd: str | None = None,
    status: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create or revise a UI spec attached to a PRD item."""
    return _run(
        lambda session, principal: artifact_service.upsert_ui_spec(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            prd=prd,
            status=status,
            change_note=change_note,
        )
    )


@mcp.tool
def upload_ui_spec_image(
    project: str,
    ref: str,
    content_base64: str,
    filename: str = "image.bin",
    caption: str = "",
) -> dict[str, Any]:
    """Upload a UI spec image. Payloads over 2 MB are rejected; use the CLI instead."""
    content = base64.b64decode(content_base64)
    return _run(
        lambda session, principal: image_service.upload_ui_spec_image(
            session,
            principal,
            project_key=project,
            ref=ref,
            filename=filename,
            content=content,
            caption=caption,
            mcp_limit=True,
        )
    )


@mcp.tool
def upsert_system_design(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    design_kind: str | None = None,
    status: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create or revise a system design."""
    return _run(
        lambda session, principal: artifact_service.upsert_system_design(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            design_kind=design_kind,
            status=status,
            change_note=change_note,
        )
    )


@mcp.tool
def upsert_dev_task(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    assignee: str | None = None,
    status: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create a development task or update its progress."""
    return _run(
        lambda session, principal: artifact_service.upsert_dev_task(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            assignee=assignee,
            status=status,
            change_note=change_note,
        )
    )


@mcp.tool
def link_trace(project: str, from_ref: str, to_ref: str, rel: str) -> dict[str, Any]:
    """Create a trace link. Existing links are returned unchanged."""
    return _run(
        lambda session, principal: trace_service.link_trace(
            session, principal, project_key=project, from_ref=from_ref, to_ref=to_ref, rel=rel
        )
    )


@mcp.tool
def unlink_trace(project: str, from_ref: str, to_ref: str, rel: str) -> dict[str, Any]:
    """Delete a trace link. Missing links succeed with changed=false."""
    return _run(
        lambda session, principal: trace_service.unlink_trace(
            session, principal, project_key=project, from_ref=from_ref, to_ref=to_ref, rel=rel
        )
    )


@mcp.tool
def register_build(
    project: str,
    build_ref: str,
    env_url: str | None = None,
    notes_md: str = "",
    baseline: bool = False,
) -> dict[str, Any]:
    """Register a testable build. Duplicate build_ref returns the existing record."""
    return _run(
        lambda session, principal: build_service.register_build(
            session,
            principal,
            project_key=project,
            build_ref=build_ref,
            env_url=env_url,
            notes_md=notes_md,
            baseline=baseline,
        )
    )


@mcp.tool
def list_builds(project: str) -> dict[str, Any]:
    """List registered builds and the current baseline."""
    return _run(
        lambda session, principal: build_service.list_builds(
            session, principal, project_key=project
        )
    )


@mcp.tool
def upsert_test_case(
    project: str,
    title: str | None = None,
    body_md: str | None = None,
    ref: str | None = None,
    expected_version: int | None = None,
    steps_md: str | None = None,
    expected_md: str | None = None,
    status: str | None = None,
    last_result: str | None = None,
    change_note: str | None = None,
) -> dict[str, Any]:
    """Create or revise a test case. Direct last_result=passed is rejected."""
    return _run(
        lambda session, principal: artifact_service.upsert_test_case(
            session,
            principal,
            project=project,
            title=title,
            body_md=body_md,
            ref=ref,
            expected_version=expected_version,
            steps_md=steps_md,
            expected_md=expected_md,
            status=status,
            last_result=last_result,
            change_note=change_note,
        )
    )
