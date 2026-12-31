"""MCP tools for the QA loop: evidence, test runs, feedback, and impact flags."""

from __future__ import annotations

import base64
import binascii
from typing import Any

from fastmcp.tools import ToolResult
from fastmcp.utilities.types import Image
from pydantic import TypeAdapter
from sqlmodel import Session

from vcl.adapters.mcp.runtime import mcp, run
from vcl.domain.enums import FeedbackBaseline, FeedbackCategory, Severity, VerifyResult
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.feedback import FeedbackDraft, parse_routing, parse_triage
from vcl.domain.impact import parse_acknowledgement
from vcl.domain.parsing import parse_input
from vcl.domain.principal import Principal
from vcl.domain.test_runs import CaseResultDraft, RunDraft
from vcl.services import evidence as evidence_service
from vcl.services import feedback as feedback_service
from vcl.services import impact as impact_service
from vcl.services import runs as run_service

_TEXT_PAGE = 20_000
_RUN_DRAFT: TypeAdapter[RunDraft] = TypeAdapter(RunDraft)
_FEEDBACK_DRAFT: TypeAdapter[FeedbackDraft] = TypeAdapter(FeedbackDraft)


@mcp.tool
def upload_evidence(
    project: str,
    filename: str,
    text: str | None = None,
    content_base64: str | None = None,
    kind: str | None = None,
) -> dict[str, Any]:
    """Upload a text log, command output, or small image, and get its evidence code back.

    Pass text for logs and output, or content_base64 for an image. The limit is 2 MB: send
    larger files and recordings with `vcl evidence upload --file`. kind is screenshot, log,
    recording, or output, and is guessed from the filename when omitted.
    """
    return run(
        lambda session, principal: evidence_service.upload_evidence_inline(
            session,
            principal,
            project_key=project,
            filename=filename,
            content=_inline_content(text, content_base64),
            kind=kind,
        )
    )


@mcp.tool(output_schema=None)
def get_evidence(project: str, ref: str, offset: int = 0) -> ToolResult:
    """Read evidence by its EV code: details plus its text or image.

    Long text comes in pages: pass next_offset back as offset to read on. Files over 2 MB and
    binary files return details only; download those with `vcl evidence download`.
    """

    def handler(session: Session, principal: Principal) -> ToolResult:
        details = evidence_service.get_evidence(session, principal, project_key=project, ref=ref)
        file = evidence_service.open_evidence(session, principal, project_key=project, ref=ref)
        text, image = evidence_service.read_inline(file)
        if image is not None:
            content, media_type = image
            picture = Image(data=content, format=media_type.removeprefix("image/"))
            return ToolResult(content=[details, picture], structured_content=details)
        if text is not None:
            end = max(offset, 0) + _TEXT_PAGE
            details["text"] = text[max(offset, 0) : end]
            details["next_offset"] = end if end < len(text) else None
        return ToolResult(structured_content=details)

    return run(handler)


@mcp.tool
def submit_test_run(
    project: str,
    build_ref: str,
    evidence_ids: list[str],
    results: list[CaseResultDraft],
    baseline_ref: str | None = None,
    summary_md: str = "",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Submit one round of real testing on a registered build.

    evidence_ids needs at least one file covering the whole run. Each failed or blocked result
    needs its own evidence_ids too. Repeating an idempotency_key returns the first run.
    """
    return run(
        lambda session, principal: run_service.submit_test_run(
            session,
            principal,
            project_key=project,
            draft=parse_input(
                _RUN_DRAFT,
                {
                    "build_ref": build_ref,
                    "evidence_ids": evidence_ids,
                    "results": [item.model_dump() for item in results],
                    "baseline_ref": baseline_ref,
                    "summary_md": summary_md,
                    "idempotency_key": idempotency_key,
                },
                hint="Every ref must be non-empty.",
            ),
        )
    )


@mcp.tool
def list_test_runs(project: str) -> dict[str, Any]:
    """List test runs with pass, fail, and blocked counts, newest first."""
    return run(
        lambda session, principal: run_service.list_test_runs(
            session, principal, project_key=project
        )
    )


@mcp.tool
def get_test_run(project: str, ref: str) -> dict[str, Any]:
    """Return one test run: every case result, its evidence, and the feedback it led to."""
    return run(
        lambda session, principal: run_service.get_test_run(
            session, principal, project_key=project, ref=ref
        )
    )


@mcp.tool
def submit_test_feedback(
    project: str,
    title: str,
    build_ref: str,
    severity: Severity,
    repro_steps: list[str],
    expected: str,
    actual: str,
    evidence_ids: list[str],
    category: FeedbackCategory = FeedbackCategory.UNCLASSIFIED,
    targets: list[str] | None = None,
    baseline: FeedbackBaseline = FeedbackBaseline.NEW,
    baseline_ref: str | None = None,
    test_case: str | None = None,
    test_run: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Report a problem found in real testing, with at least one piece of evidence.

    With category prd_design (targets: PRD items or UI specs) or code_impl (targets: designs or
    dev tasks) it is routed at once. Unclassified feedback waits for route_test_feedback.
    """
    return run(
        lambda session, principal: feedback_service.submit_test_feedback(
            session,
            principal,
            project_key=project,
            draft=parse_input(
                _FEEDBACK_DRAFT,
                {
                    "title": title,
                    "build_ref": build_ref,
                    "severity": severity,
                    "repro_steps": repro_steps,
                    "expected": expected,
                    "actual": actual,
                    "evidence_ids": evidence_ids,
                    "category": category,
                    "targets": targets or [],
                    "baseline": baseline,
                    "baseline_ref": baseline_ref,
                    "test_case": test_case,
                    "test_run": test_run,
                    "idempotency_key": idempotency_key,
                },
                hint="title, repro_steps, expected, and actual cannot be empty.",
            ),
        )
    )


@mcp.tool
def list_test_feedback(
    project: str, status: str | None = None, category: str | None = None
) -> dict[str, Any]:
    """List feedback: new before pre-existing, then by severity, then newest first."""
    return run(
        lambda session, principal: feedback_service.list_test_feedback(
            session, principal, project_key=project, status=status, category=category
        )
    )


@mcp.tool
def get_test_feedback(project: str, ref: str) -> dict[str, Any]:
    """Return one feedback item with its evidence, targets, impact flags, and linked tasks."""
    return run(
        lambda session, principal: feedback_service.get_test_feedback(
            session, principal, project_key=project, ref=ref
        )
    )


@mcp.tool
def route_test_feedback(
    project: str, ref: str, category: str, targets: list[str]
) -> dict[str, Any]:
    """Send submitted feedback to the role that fixes it (QA).

    prd_design marks its PRD items or UI specs needs_revision and flags everything downstream.
    code_impl creates one fix task. Repeating the same call changes nothing.
    """
    return run(
        lambda session, principal: feedback_service.route_test_feedback(
            session,
            principal,
            project_key=project,
            ref=ref,
            routing=parse_routing(category, targets),
        )
    )


@mcp.tool
def triage_test_feedback(
    project: str,
    ref: str,
    duplicate_of: str | None = None,
    reason: str | None = None,
    category: str | None = None,
    targets: list[str] | None = None,
) -> dict[str, Any]:
    """Close or redirect feedback your role is handling. Pass exactly one decision.

    duplicate_of closes it as a duplicate, reason rejects it, and category with targets sends
    it down the other path. Unfinished side effects of the old routing are withdrawn.
    """
    return run(
        lambda session, principal: feedback_service.triage_test_feedback(
            session,
            principal,
            project_key=project,
            ref=ref,
            decision=parse_triage(
                duplicate_of=duplicate_of, reason=reason, category=category, targets=targets
            ),
        )
    )


@mcp.tool
def resolve_test_feedback(project: str, ref: str) -> dict[str, Any]:
    """Mark feedback fixed once its downstream work has landed (PM or dev).

    If anything is unfinished this fails with GATE_NOT_SATISFIED and lists every unmet item.
    """
    return run(
        lambda session, principal: feedback_service.resolve_test_feedback(
            session, principal, project_key=project, ref=ref
        )
    )


@mcp.tool
def verify_test_feedback(
    project: str, ref: str, result: VerifyResult, build_ref: str, evidence_ids: list[str]
) -> dict[str, Any]:
    """Record a real re-test of fixed feedback (QA).

    pass closes it as verified. fail reopens it and repeats the routing side effects.
    """
    return run(
        lambda session, principal: feedback_service.verify_test_feedback(
            session,
            principal,
            project_key=project,
            ref=ref,
            build_ref=build_ref,
            evidence_ids=evidence_ids,
            result=result,
        )
    )


@mcp.tool
def list_impacted_items(
    project: str, role: str | None = None, mine: bool = False
) -> dict[str, Any]:
    """List unacknowledged impact flags. role is pm, dev, or qa; mine limits it to yours.

    For a flag raised by a revision, pass source.code and its versions to get_revision_diff.
    """
    return run(
        lambda session, principal: impact_service.list_impacted_items(
            session, principal, project_key=project, role=role, mine=mine
        )
    )


@mcp.tool
def ack_impact(
    project: str,
    ref: str,
    resolution: str,
    reason: str | None = None,
    task_refs: list[str] | None = None,
) -> dict[str, Any]:
    """Acknowledge an impact flag your role owns.

    resolution is no_code_change with a reason, or linked_tasks with the task_refs that carry
    the change. Those tasks must finish before the feedback can be marked fixed.
    """
    return run(
        lambda session, principal: impact_service.ack_impact(
            session,
            principal,
            project_key=project,
            ref=ref,
            ack=parse_acknowledgement(resolution, reason=reason, task_refs=task_refs),
        )
    )


def _inline_content(text: str | None, content_base64: str | None) -> bytes:
    if text is not None and content_base64 is None:
        return text.encode()
    if content_base64 is not None and text is None:
        try:
            return base64.b64decode("".join(content_base64.split()), validate=True)
        except binascii.Error as exc:
            raise DomainError(
                ErrorCode.VALIDATION_ERROR,
                "content_base64 is not valid base64",
                hint="Pass text for logs and command output.",
            ) from exc
    raise DomainError(
        ErrorCode.VALIDATION_ERROR,
        "pass exactly one of text or content_base64",
        hint="Use text for logs and command output, content_base64 for an image.",
    )
