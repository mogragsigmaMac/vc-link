"""Routes for the QA loop: evidence, test runs, feedback, and impact flags."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session

from vcl.adapters.api.deps import get_principal, get_session
from vcl.adapters.api.responses import (
    EvidenceDetailOut,
    EvidenceListOut,
    EvidenceUploadOut,
    FeedbackListOut,
    FeedbackOut,
    ImpactAckOut,
    ImpactListOut,
    TestRunListOut,
    TestRunOut,
    returns,
)
from vcl.adapters.api.schemas import (
    FeedbackRef,
    FeedbackRouteRequest,
    FeedbackSubmitRequest,
    FeedbackTriageRequest,
    FeedbackVerifyRequest,
    ImpactAckRequest,
    TestRunSubmitRequest,
)
from vcl.domain.feedback import parse_routing, parse_triage
from vcl.domain.impact import parse_acknowledgement
from vcl.services import evidence as evidence_service
from vcl.services import feedback as feedback_service
from vcl.services import impact as impact_service
from vcl.services import runs as run_service

router = APIRouter(prefix="/api/v1")

SessionDep = Annotated[Session, Depends(get_session, scope="function")]


@router.post("/evidence", tags=["evidence"], **returns(EvidenceUploadOut))
def api_upload_evidence(
    request: Request,
    session: SessionDep,
    project: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    kind: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    return evidence_service.upload_evidence(
        session,
        get_principal(request, session),
        project_key=project,
        filename=file.filename or "evidence.bin",
        source=file.file,
        kind=kind,
    )


@router.get("/evidence", tags=["evidence"], **returns(EvidenceDetailOut))
def api_get_evidence(
    request: Request, session: SessionDep, project: str, ref: str
) -> dict[str, Any]:
    return evidence_service.get_evidence(
        session, get_principal(request, session), project_key=project, ref=ref
    )


@router.get("/evidence/unattached", tags=["evidence"], **returns(EvidenceListOut))
def api_list_unattached_evidence(
    request: Request, session: SessionDep, project: str
) -> dict[str, Any]:
    return evidence_service.list_unattached_evidence(
        session, get_principal(request, session), project_key=project
    )


@router.get(
    "/evidence/content",
    tags=["evidence"],
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}, "description": "The file."}},
)
def api_download_evidence(
    request: Request, session: SessionDep, project: str, ref: str
) -> FileResponse:
    file = evidence_service.open_evidence(
        session, get_principal(request, session), project_key=project, ref=ref
    )
    # Uploads are untrusted: never let a browser render one on this origin.
    return FileResponse(
        file.path,
        media_type=file.media_type,
        filename=file.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/test-runs", tags=["test-runs"], **returns(TestRunOut))
def api_submit_test_run(
    body: TestRunSubmitRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    return run_service.submit_test_run(
        session, get_principal(request, session), project_key=body.project, draft=body
    )


@router.get("/test-runs", tags=["test-runs"], **returns(TestRunListOut))
def api_list_test_runs(request: Request, session: SessionDep, project: str) -> dict[str, Any]:
    return run_service.list_test_runs(session, get_principal(request, session), project_key=project)


@router.get("/test-runs/detail", tags=["test-runs"], **returns(TestRunOut))
def api_get_test_run(
    request: Request, session: SessionDep, project: str, ref: str
) -> dict[str, Any]:
    return run_service.get_test_run(
        session, get_principal(request, session), project_key=project, ref=ref
    )


@router.post("/feedback", tags=["feedback"], **returns(FeedbackOut))
def api_submit_feedback(
    body: FeedbackSubmitRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    return feedback_service.submit_test_feedback(
        session, get_principal(request, session), project_key=body.project, draft=body
    )


@router.get("/feedback", tags=["feedback"], **returns(FeedbackListOut))
def api_list_feedback(
    request: Request,
    session: SessionDep,
    project: str,
    status: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    return feedback_service.list_test_feedback(
        session,
        get_principal(request, session),
        project_key=project,
        status=status,
        category=category,
    )


@router.get("/feedback/detail", tags=["feedback"], **returns(FeedbackOut))
def api_get_feedback(
    request: Request, session: SessionDep, project: str, ref: str
) -> dict[str, Any]:
    return feedback_service.get_test_feedback(
        session, get_principal(request, session), project_key=project, ref=ref
    )


@router.post("/feedback/route", tags=["feedback"], **returns(FeedbackOut))
def api_route_feedback(
    body: FeedbackRouteRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    return feedback_service.route_test_feedback(
        session,
        get_principal(request, session),
        project_key=body.project,
        ref=body.ref,
        routing=parse_routing(body.category, body.targets),
    )


@router.post("/feedback/triage", tags=["feedback"], **returns(FeedbackOut))
def api_triage_feedback(
    body: FeedbackTriageRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    return feedback_service.triage_test_feedback(
        session,
        get_principal(request, session),
        project_key=body.project,
        ref=body.ref,
        decision=parse_triage(
            duplicate_of=body.duplicate_of,
            reason=body.reason,
            category=body.category,
            targets=body.targets,
        ),
    )


@router.post("/feedback/resolve", tags=["feedback"], **returns(FeedbackOut))
def api_resolve_feedback(
    body: FeedbackRef, request: Request, session: SessionDep
) -> dict[str, Any]:
    return feedback_service.resolve_test_feedback(
        session, get_principal(request, session), project_key=body.project, ref=body.ref
    )


@router.post("/feedback/verify", tags=["feedback"], **returns(FeedbackOut))
def api_verify_feedback(
    body: FeedbackVerifyRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    return feedback_service.verify_test_feedback(
        session,
        get_principal(request, session),
        project_key=body.project,
        ref=body.ref,
        build_ref=body.build_ref,
        evidence_ids=body.evidence_ids,
        result=body.result,
    )


@router.get("/impact-flags", tags=["impact"], **returns(ImpactListOut))
def api_list_impact(
    request: Request,
    session: SessionDep,
    project: str,
    role: str | None = None,
    mine: bool = False,
    include_acknowledged: bool = False,
) -> dict[str, Any]:
    return impact_service.list_impacted_items(
        session,
        get_principal(request, session),
        project_key=project,
        role=role,
        mine=mine,
        include_acknowledged=include_acknowledged,
    )


@router.post("/impact-flags/ack", tags=["impact"], **returns(ImpactAckOut))
def api_ack_impact(body: ImpactAckRequest, request: Request, session: SessionDep) -> dict[str, Any]:
    return impact_service.ack_impact(
        session,
        get_principal(request, session),
        project_key=body.project,
        ref=body.ref,
        ack=parse_acknowledgement(body.resolution, reason=body.reason, task_refs=body.task_refs),
    )
