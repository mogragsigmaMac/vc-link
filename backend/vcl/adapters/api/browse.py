"""Read-only routes for browsing a project: lists, lineage, history, and spec images."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlmodel import Session

from vcl.adapters.api.deps import get_principal, get_session
from vcl.adapters.api.responses import (
    ArtifactListOut,
    LineageOut,
    PersonListOut,
    RevisionListOut,
    returns,
)
from vcl.services.images import open_ui_spec_image
from vcl.services.lineage import get_lineage, list_artifacts
from vcl.services.projects import list_project_people
from vcl.services.revisions import list_revisions

router = APIRouter(prefix="/api/v1")

SessionDep = Annotated[Session, Depends(get_session, scope="function")]


@router.get("/artifacts/list", tags=["artifacts"], **returns(ArtifactListOut))
def api_list_artifacts(
    request: Request, session: SessionDep, project: str, kind: str
) -> dict[str, Any]:
    return list_artifacts(session, get_principal(request, session), project_key=project, kind=kind)


@router.get("/trace/lineage", tags=["trace"], **returns(LineageOut))
def api_get_lineage(
    request: Request, session: SessionDep, project: str, ref: str, kind: str | None = None
) -> dict[str, Any]:
    return get_lineage(
        session, get_principal(request, session), project_key=project, ref=ref, kind=kind
    )


@router.get("/revisions", tags=["revisions"], **returns(RevisionListOut))
def api_list_revisions(
    request: Request, session: SessionDep, project: str, ref: str, kind: str | None = None
) -> dict[str, Any]:
    return list_revisions(
        session, get_principal(request, session), project_key=project, ref=ref, kind=kind
    )


@router.get("/projects/people", tags=["projects"], **returns(PersonListOut))
def api_list_people(request: Request, session: SessionDep, project: str) -> dict[str, Any]:
    principal = get_principal(request, session)
    return {"people": list_project_people(session, principal, project_key=project)}


@router.get(
    "/ui-specs/images/content",
    tags=["artifacts"],
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}, "description": "The image."}},
)
def api_ui_spec_image_content(
    request: Request, session: SessionDep, project: str, image_id: UUID
) -> FileResponse:
    file = open_ui_spec_image(
        session, get_principal(request, session), project_key=project, image_id=image_id
    )
    # An attachment still renders in <img>, but opening the URL never runs an uploaded SVG or HTML.
    return FileResponse(
        file.path,
        media_type=file.media_type,
        filename=file.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
