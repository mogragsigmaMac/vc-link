"""The dual-path feedback state machine: submit, route, triage, gate, and verify."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest
from sqlmodel import Session, col, select
from tests.mcp_client import mcp_client, mcp_error
from tests.qa_team import QaTeam

from vcl.db.models import AuditEvent, TraceLink


def _codes(rows: list[dict[str, Any]]) -> list[str]:
    return [str(row["code"]) for row in rows]


# Submission


def test_unclassified_feedback_waits_and_reports_its_source(
    qa_team: QaTeam, session: Session
) -> None:
    case = qa_team.case()
    qa_team.build("git:1")
    qa_team.post(
        "qa",
        "/test-runs",
        build_ref="git:1",
        evidence_ids=[qa_team.evidence()],
        results=[{"test_case": case, "result": "failed", "evidence_ids": [qa_team.evidence()]}],
    )
    feedback = qa_team.feedback(test_case=case, test_run="RUN-001")
    assert feedback["code"] == "FB-001"
    assert (feedback["status"], feedback["category"]) == ("submitted", "unclassified")
    assert (feedback["baseline"], feedback["baseline_ref"]) == ("new", None)
    assert feedback["next_action"] == "route"
    assert feedback["impact_flags"] == feedback["tasks"] == feedback["targets"] == []

    links = session.exec(select(TraceLink).where(TraceLink.rel == "reports")).all()
    assert {(link.from_kind, link.to_kind) for link in links} == {
        ("test_run", "test_feedback"),
        ("test_case", "test_feedback"),
    }
    report = qa_team.get("pm", "/test-runs/detail", ref="RUN-001")
    assert _codes(report["feedback"]) == ["FB-001"]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"evidence_ids": []}, "EVIDENCE_REQUIRED"),
        ({"evidence_ids": ["EV-999"]}, "EVIDENCE_REQUIRED"),
        ({"repro_steps": []}, "VALIDATION_ERROR"),
        ({"repro_steps": ["  "]}, "VALIDATION_ERROR"),
        ({"expected": ""}, "VALIDATION_ERROR"),
        ({"actual": " "}, "VALIDATION_ERROR"),
        ({"severity": "urgent"}, "VALIDATION_ERROR"),
        ({"build_ref": "git:nope"}, "NOT_FOUND"),
        ({"category": "prd_design"}, "VALIDATION_ERROR"),
        ({"targets": ["PRD-001"]}, "VALIDATION_ERROR"),
        ({"category": "code_impl", "targets": ["PRD-001"]}, "TARGET_KIND_MISMATCH"),
    ],
)
def test_incomplete_submission_is_refused(
    qa_team: QaTeam, changes: dict[str, Any], code: str
) -> None:
    qa_team.prd()
    qa_team.build("git:1")
    body = {
        "title": "Saves after revoke",
        "build_ref": "git:1",
        "severity": "high",
        "repro_steps": ["Save"],
        "expected": "Refused",
        "actual": "Saved",
        "evidence_ids": [qa_team.evidence()],
    }
    qa_team.refuse("qa", "/feedback", code, **(body | changes))
    assert qa_team.get("qa", "/feedback")["feedback"] == []


def test_only_qa_and_admin_submit(qa_team: QaTeam) -> None:
    qa_team.feedback(idempotency_key="k")
    for role in ("pm", "dev"):
        qa_team.refuse(
            role,
            "/feedback",
            "FORBIDDEN",
            title="t",
            build_ref="git:1",
            severity="low",
            repro_steps=["s"],
            expected="e",
            actual="a",
        )


def test_submission_is_idempotent_and_baseline_auto_fills(qa_team: QaTeam) -> None:
    qa_team.build("release:1", baseline=True)
    log = qa_team.evidence()
    first = qa_team.feedback(evidence_ids=[log], idempotency_key="qa-1")
    again = qa_team.feedback(evidence_ids=[log], idempotency_key="qa-1", title="Different")
    assert first["baseline_ref"] == "release:1"
    assert (first["created"], again["created"]) == (True, False)
    assert (again["code"], again["title"]) == (first["code"], first["title"])


def test_list_puts_new_before_pre_existing_then_severity(qa_team: QaTeam) -> None:
    qa_team.feedback(title="old high", baseline="pre_existing", severity="high")
    qa_team.feedback(title="new low", severity="low")
    qa_team.feedback(title="old medium", baseline="pre_existing", severity="medium")
    qa_team.feedback(title="new high", severity="high")
    qa_team.feedback(title="newer high", severity="high")
    listed = qa_team.get("pm", "/feedback")["feedback"]
    assert [row["title"] for row in listed] == [
        "newer high",
        "new high",
        "new low",
        "old high",
        "old medium",
    ]
    assert qa_team.get("pm", "/feedback", status="fixed")["feedback"] == []


# Routing


def test_targets_must_match_the_category(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    feedback = qa_team.feedback()["code"]
    for category, target in (
        ("prd_design", codes["design"]),
        ("prd_design", codes["task"]),
        ("prd_design", codes["case"]),
        ("prd_design", feedback),
        ("code_impl", codes["prd"]),
        ("code_impl", codes["case"]),
    ):
        error = qa_team.refuse(
            "qa",
            "/feedback/route",
            "TARGET_KIND_MISMATCH",
            ref=feedback,
            category=category,
            targets=[target],
        )
        assert error["target"] == target
    route = {"ref": feedback, "category": "prd_design"}
    qa_team.refuse("qa", "/feedback/route", "AMBIGUOUS_REF", targets=["Revoke"], **route)
    qa_team.refuse("qa", "/feedback/route", "NOT_FOUND", targets=["PRD-999"], **route)
    qa_team.refuse(
        "qa",
        "/feedback/route",
        "VALIDATION_ERROR",
        ref=feedback,
        category="unclassified",
        targets=[],
    )
    qa_team.refuse(
        "dev",
        "/feedback/route",
        "FORBIDDEN",
        ref=feedback,
        category="code_impl",
        targets=[codes["task"]],
    )
    assert qa_team.detail(feedback)["status"] == "submitted"


def test_a_title_shared_with_a_disallowed_kind_is_not_ambiguous(qa_team: QaTeam) -> None:
    prd = qa_team.prd("Key page")
    qa_team.task("Key page")
    feedback = qa_team.feedback(category="prd_design", targets=["Key page"])
    assert _codes(feedback["targets"]) == [prd]


def test_prd_design_marks_targets_and_flags_downstream(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    unrelated = qa_team.task("Unrelated")
    feedback = qa_team.feedback()["code"]
    route = {"ref": feedback, "category": "prd_design", "targets": [codes["prd"]]}
    routed = qa_team.post("qa", "/feedback/route", **route)
    assert (routed["status"], routed["changed"]) == ("routed_pm", True)
    assert routed["targets"][0]["routed_version"] == 1
    assert routed["tasks"] == []
    prd = qa_team.artifact(codes["prd"])
    assert (prd["status"], prd["version"]) == ("needs_revision", 1)

    flags = qa_team.open_flags(feedback)
    assert set(flags) == {codes["design"], codes["task"], codes["case"]}
    assert unrelated not in flags

    again = qa_team.post("qa", "/feedback/route", **route)
    assert (again["changed"], again["version"]) == (False, routed["version"])
    assert qa_team.open_flags(feedback) == flags
    qa_team.refuse(
        "qa",
        "/feedback/route",
        "INVALID_STATE",
        ref=feedback,
        category="code_impl",
        targets=[codes["task"]],
    )


def test_code_impl_keeps_one_fix_task(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    feedback = qa_team.feedback()["code"]
    route = {"ref": feedback, "category": "code_impl", "targets": [codes["task"]]}
    routed = qa_team.post("qa", "/feedback/route", **route)
    assert routed["status"] == "routed_dev"
    assert routed["impact_flags"] == []
    (task,) = routed["tasks"]
    assert (task["status"], task["origin"], task["assignee"]) == ("todo", "feedback", "Dev Dan")
    assert "Revoke the key" in qa_team.artifact(task["code"])["body_md"]

    for status, changed in (("in_progress", False), ("done", True), ("cancelled", True)):
        qa_team.finish_task(task["code"], status)
        again = qa_team.post("qa", "/feedback/route", **route)
        assert again["changed"] is changed
        assert _codes(again["tasks"]) == [task["code"]]
        assert again["tasks"][0]["status"] == ("todo" if changed else "in_progress")


def test_submission_can_route_at_once(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    planned = qa_team.feedback(category="prd_design", targets=[codes["prd"]])
    assert planned["status"] == "routed_pm"
    assert len(planned["impact_flags"]) == 3
    coded = qa_team.feedback(category="code_impl", targets=[codes["design"]])
    assert coded["status"] == "routed_dev"
    assert (coded["tasks"][0]["status"], coded["tasks"][0]["assignee"]) == ("todo", None)


# The landing gate and the full prd_design loop


def test_prd_design_loop_with_gate_and_bounce_back(qa_team: QaTeam, session: Session) -> None:
    codes = qa_team.chain()
    prd, design, task, case = (codes[key] for key in ("prd", "design", "task", "case"))
    ref = qa_team.feedback(category="prd_design", targets=[prd])["code"]
    first_flags = qa_team.open_flags(ref)
    unanswered = {("impact_acknowledged", code) for code in first_flags.values()}

    assert qa_team.unmet("pm", ref) == {
        ("target_revised", prd),
        ("target_ready", prd),
        *unanswered,
    }
    qa_team.refuse("dev", "/feedback/resolve", "FORBIDDEN", ref=ref)

    # A new version alone is not enough, and neither is ready without one.
    qa_team.revise_prd(prd, "draft")
    assert qa_team.unmet("pm", ref) == {("target_ready", prd), *unanswered}
    qa_team.revise_prd(prd, "ready")
    assert qa_team.unmet("pm", ref) == unanswered

    fix = qa_team.task("Handle revoked sessions")
    linked = {"resolution": "linked_tasks", "task_refs": [fix]}
    qa_team.refuse("qa", "/impact-flags/ack", "FORBIDDEN", ref=first_flags[task], **linked)
    acked = qa_team.post("dev", "/impact-flags/ack", ref=first_flags[task], **linked)
    assert (acked["changed"], acked["tasks"]) == (True, [fix])
    repeat = qa_team.post("dev", "/impact-flags/ack", ref=first_flags[task], **linked)
    assert repeat["changed"] is False
    qa_team.refuse(
        "dev",
        "/impact-flags/ack",
        "INVALID_STATE",
        ref=first_flags[task],
        resolution="no_code_change",
        reason="changed my mind",
    )
    qa_team.ack("dev", first_flags[design])
    qa_team.ack("qa", first_flags[case])
    addresses = session.exec(select(TraceLink).where(TraceLink.rel == "addresses")).one()
    assert (addresses.from_kind, addresses.to_kind) == ("dev_task", "test_feedback")

    assert qa_team.unmet("pm", ref) == {("task_finished", fix)}
    qa_team.finish_task(fix)
    fixed = qa_team.post("pm", "/feedback/resolve", ref=ref)
    assert (fixed["status"], fixed["next_action"]) == ("fixed", "verify")

    # Verification needs QA, a registered build, and evidence.
    verify = {"ref": ref, "result": "pass", "evidence_ids": [qa_team.evidence()]}
    qa_team.refuse("pm", "/feedback/verify", "FORBIDDEN", build_ref="git:1", **verify)
    qa_team.refuse("qa", "/feedback/verify", "NOT_FOUND", build_ref="git:nope", **verify)
    qa_team.refuse(
        "qa",
        "/feedback/verify",
        "EVIDENCE_REQUIRED",
        **(verify | {"build_ref": "git:1", "evidence_ids": []}),
    )

    # Failing it repeats the routing side effects from the current version.
    reopened = qa_team.verify(ref, "fail")
    assert (reopened["status"], reopened["verify_build_ref"]) == ("reopened", "git:2")
    assert reopened["handler_role"] == "pm"
    target = reopened["targets"][0]
    assert (target["status"], target["version"], target["routed_version"]) == (
        "needs_revision",
        3,
        3,
    )
    second_flags = qa_team.open_flags(ref)
    assert set(second_flags) == set(first_flags)
    assert not set(second_flags.values()) & set(first_flags.values())
    assert {("target_revised", prd), ("target_ready", prd)} < qa_team.unmet("pm", ref)

    qa_team.revise_prd(prd)
    for entity, role in ((design, "dev"), (task, "dev"), (case, "qa")):
        qa_team.ack(role, second_flags[entity])
    qa_team.post("pm", "/feedback/resolve", ref=ref)
    verified = qa_team.verify(ref, "pass", "git:3")
    assert (verified["status"], verified["next_action"]) == ("verified", None)
    assert len(verified["evidence"]) == 3
    qa_team.refuse("qa", "/feedback/verify", "INVALID_STATE", build_ref="git:3", **verify)

    session.expire_all()
    actions = Counter(
        session.exec(
            select(AuditEvent.action).where(col(AuditEvent.action).like("test_feedback.%"))
        ).all()
    )
    assert actions == {
        "test_feedback.submit": 1,
        "test_feedback.route": 2,
        "test_feedback.resolve": 2,
        "test_feedback.verify": 2,
    }


def test_flag_can_only_be_acknowledged_completely(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    ref = qa_team.feedback(category="prd_design", targets=[codes["prd"]])["code"]
    flag = qa_team.open_flags(ref)[codes["task"]]
    for code, body in (
        ("VALIDATION_ERROR", {"resolution": "no_code_change"}),
        ("VALIDATION_ERROR", {"resolution": "no_code_change", "reason": "  "}),
        ("VALIDATION_ERROR", {"resolution": "linked_tasks"}),
        ("VALIDATION_ERROR", {"resolution": "later", "reason": "x"}),
        ("NOT_FOUND", {"resolution": "linked_tasks", "task_refs": ["TASK-999"]}),
        ("AMBIGUOUS_REF", {"resolution": "linked_tasks", "task_refs": ["Build"]}),
    ):
        qa_team.refuse("dev", "/impact-flags/ack", code, ref=flag, **body)
    assert flag in qa_team.open_flags(ref).values()


# The code_impl loop


def test_code_impl_loop_reopens_the_same_task(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    feedback = qa_team.feedback(category="code_impl", targets=[codes["task"]])
    ref, task = feedback["code"], feedback["tasks"][0]["code"]
    qa_team.refuse("pm", "/feedback/resolve", "FORBIDDEN", ref=ref)
    assert qa_team.unmet("dev", ref) == {("task_finished", task)}
    qa_team.finish_task(task, "cancelled")
    assert qa_team.unmet("dev", ref) == {("task_finished", task)}
    qa_team.finish_task(task)
    qa_team.post("dev", "/feedback/resolve", ref=ref)

    reopened = qa_team.verify(ref, "fail")
    assert (reopened["status"], reopened["handler_role"]) == ("reopened", "dev")
    assert [(row["code"], row["status"]) for row in reopened["tasks"]] == [(task, "todo")]
    qa_team.finish_task(task)
    qa_team.post("dev", "/feedback/resolve", ref=ref)
    assert qa_team.verify(ref, "pass", "git:3")["status"] == "verified"


def test_a_planned_task_can_fix_feedback(qa_team: QaTeam) -> None:
    ref = qa_team.feedback()["code"]
    extra = qa_team.post("dev", "/tasks", title="Harden revoke", addresses=ref)["code"]
    routed = qa_team.post(
        "qa", "/feedback/route", ref=ref, category="code_impl", targets=[qa_team.design()]
    )
    assert _codes(routed["tasks"]) == [extra]
    qa_team.finish_task(extra)
    qa_team.post("dev", "/feedback/resolve", ref=ref)
    # That task is not the feedback's own, so failing verification opens a dedicated one.
    reopened = qa_team.verify(ref, "fail")
    assert {row["code"]: row["status"] for row in reopened["tasks"]} == {
        extra: "done",
        "TASK-002": "todo",
    }


# Triage


@pytest.mark.parametrize("decision", ["duplicate", "rejected"])
def test_closing_withdraws_unfinished_side_effects(qa_team: QaTeam, decision: str) -> None:
    codes = qa_team.chain()
    original = qa_team.feedback(title="Original")["code"]
    body = {"duplicate_of": original} if decision == "duplicate" else {"reason": "by design"}

    planned = qa_team.feedback(title="A", category="prd_design", targets=[codes["prd"]])["code"]
    answered = qa_team.open_flags(planned)[codes["design"]]
    qa_team.ack("dev", answered, "I checked")
    closed = qa_team.post("pm", "/feedback/triage", ref=planned, **body)
    assert closed["status"] == decision
    assert qa_team.open_flags(planned) == {}
    for flag in closed["impact_flags"]:
        assert flag["closed_automatically"] is (flag["code"] != answered)
        assert flag["resolution_reason"]

    coded = qa_team.feedback(title="B", category="code_impl", targets=[codes["task"]])
    closed = qa_team.post("dev", "/feedback/triage", ref=coded["code"], **body)
    assert closed["tasks"][0]["status"] == "cancelled"
    assert (closed["duplicate_of"], closed["reject_reason"]) == (
        (original, None) if decision == "duplicate" else (None, "by design")
    )

    started = qa_team.feedback(title="C", category="code_impl", targets=[codes["task"]])
    qa_team.finish_task(started["tasks"][0]["code"], "in_progress")
    closed = qa_team.post("dev", "/feedback/triage", ref=started["code"], **body)
    assert closed["tasks"][0]["status"] == "in_progress"


def test_recategorizing_swaps_side_effects_both_ways(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    ref = qa_team.feedback(category="prd_design", targets=[codes["prd"]])["code"]
    to_code = {"ref": ref, "category": "code_impl", "targets": [codes["task"]]}
    coded = qa_team.post("pm", "/feedback/triage", **to_code)
    assert coded["status"] == "routed_dev"
    assert qa_team.open_flags(ref) == {}
    task = coded["tasks"][0]["code"]

    to_plan = {"ref": ref, "category": "prd_design", "targets": [codes["prd"]]}
    planned = qa_team.post("dev", "/feedback/triage", **to_plan)
    assert planned["status"] == "routed_pm"
    assert [(row["code"], row["status"]) for row in planned["tasks"]] == [(task, "cancelled")]
    assert len(qa_team.open_flags(ref)) == 3
    same = qa_team.post("pm", "/feedback/triage", **to_plan)
    assert (same["changed"], len(qa_team.open_flags(ref))) == (False, 3)

    back = qa_team.post("pm", "/feedback/triage", **to_code)
    assert [(row["code"], row["status"]) for row in back["tasks"]] == [(task, "todo")]
    wider = {**to_code, "targets": [codes["task"], codes["design"]]}
    assert len(qa_team.post("dev", "/feedback/triage", **wider)["targets"]) == 2


def test_only_the_handling_role_triages(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    waiting = qa_team.feedback()["code"]
    planned = qa_team.feedback(category="prd_design", targets=[codes["prd"]])["code"]
    coded = qa_team.feedback(category="code_impl", targets=[codes["task"]])["code"]
    handlers = {waiting: "qa", planned: "pm", coded: "dev"}
    for ref, handler in handlers.items():
        for role in {"pm", "dev", "qa"} - {handler}:
            qa_team.refuse(role, "/feedback/triage", "FORBIDDEN", ref=ref, reason="no")
    for ref, handler in handlers.items():
        role = handler if ref != waiting else "admin"
        assert qa_team.post(role, "/feedback/triage", ref=ref, reason="no")["status"] == "rejected"


def test_closed_and_fixed_feedback_cannot_be_triaged(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    coded = qa_team.feedback(category="code_impl", targets=[codes["task"]])
    ref = coded["code"]
    qa_team.finish_task(coded["tasks"][0]["code"])
    qa_team.post("dev", "/feedback/resolve", ref=ref)
    qa_team.refuse("admin", "/feedback/triage", "INVALID_STATE", ref=ref, reason="no")
    qa_team.verify(ref, "pass")
    qa_team.refuse("admin", "/feedback/triage", "INVALID_STATE", ref=ref, reason="no")

    original, duplicate, third = (qa_team.feedback(title=title)["code"] for title in "ABC")
    qa_team.post("qa", "/feedback/triage", ref=duplicate, duplicate_of=original)
    for action in ("triage", "resolve"):
        qa_team.refuse(
            "admin",
            f"/feedback/{action}",
            "INVALID_STATE",
            ref=duplicate,
            **({"reason": "no"} if action == "triage" else {}),
        )
    qa_team.refuse(
        "qa", "/feedback/triage", "VALIDATION_ERROR", ref=original, duplicate_of=original
    )
    error = qa_team.refuse(
        "qa", "/feedback/triage", "INVALID_STATE", ref=third, duplicate_of=duplicate
    )
    assert original in error["hint"]
    for body in ({}, {"reason": " "}, {"reason": "x", "duplicate_of": original}):
        qa_team.refuse("qa", "/feedback/triage", "VALIDATION_ERROR", ref=third, **body)


# Impact from direct PM edits


def test_editing_a_prd_or_ui_spec_flags_downstream(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    spec = qa_team.post("pm", "/ui-specs", title="Key page", prd=codes["prd"])["code"]
    qa_team.link(spec, codes["design"], "specifies")
    assert qa_team.get("qa", "/impact-flags")["impact_flags"] == []

    qa_team.revise_prd(codes["prd"])
    assert set(qa_team.open_flags(codes["prd"])) == {
        codes["design"],
        codes["task"],
        codes["case"],
    }
    qa_team.post("pm", "/ui-specs", ref=spec, expected_version=1, body_md="v2")
    flags = qa_team.get("dev", "/impact-flags", role="dev")["impact_flags"]
    from_spec = [flag for flag in flags if flag["source"]["code"] == spec]
    assert {flag["entity"]["code"] for flag in from_spec} == {codes["design"], codes["task"]}
    source = from_spec[0]["source"]
    assert (source["kind"], source["from_version"], source["to_version"]) == ("revision", 1, 2)
    diff = qa_team.get("dev", "/revisions/diff", ref=spec, from_version=1, to_version=2)
    assert "+v2" in diff["diff"]

    # Acknowledging a revision flag has no feedback to link the task to.
    acked = qa_team.post(
        "dev",
        "/impact-flags/ack",
        ref=from_spec[0]["code"],
        resolution="linked_tasks",
        task_refs=[codes["task"]],
    )
    assert acked["tasks"] == [codes["task"]]
    version = qa_team.artifact(codes["task"])["version"]
    qa_team.finish_task(codes["task"], "in_progress")
    assert qa_team.artifact(codes["task"])["version"] == version + 1
    assert len(qa_team.get("dev", "/impact-flags", role="dev")["impact_flags"]) == 3


@pytest.mark.asyncio
async def test_mcp_runs_the_gate_and_reports_unmet_items(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    qa_team.build("git:1")
    keys = qa_team.keys
    async with mcp_client(keys["qa"], keys["pm"], keys["dev"]) as (qa, pm, dev):
        project = {"project": "VCL"}
        log = await qa.call_tool("upload_evidence", {**project, "filename": "a.log", "text": "x"})
        submitted = await qa.call_tool(
            "submit_test_feedback",
            {
                **project,
                "title": "Saves after revoke",
                "build_ref": "git:1",
                "severity": "high",
                "repro_steps": ["Save"],
                "expected": "Refused",
                "actual": "Saved",
                "evidence_ids": [log.data["evidence_id"]],
            },
        )
        item = {**project, "ref": submitted.data["code"]}
        await qa.call_tool(
            "route_test_feedback", {**item, "category": "prd_design", "targets": [codes["prd"]]}
        )
        error = await mcp_error(pm, "resolve_test_feedback", **item)
        assert error["code"] == "GATE_NOT_SATISFIED"
        assert len(error["unmet"]) == 5
        listed = await dev.call_tool("list_impacted_items", {**project, "mine": True})
        assert len(listed.data["impact_flags"]) == 2
        for flag in listed.data["impact_flags"]:
            await dev.call_tool(
                "ack_impact",
                {
                    **project,
                    "ref": flag["code"],
                    "resolution": "no_code_change",
                    "reason": "copy only",
                },
            )
        await pm.call_tool("triage_test_feedback", {**item, "reason": "by design"})
        detail = await dev.call_tool("get_test_feedback", item)
        assert detail.data["status"] == "rejected"
        listed = await dev.call_tool("list_test_feedback", {**project, "status": "rejected"})
        assert len(listed.data["feedback"]) == 1
