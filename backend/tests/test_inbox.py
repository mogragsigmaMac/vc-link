"""The four role inboxes and the enriched task context."""

from __future__ import annotations

from typing import Any

import pytest
from tests.helpers import auth_header
from tests.mcp_client import mcp_client
from tests.qa_team import QaTeam


def _inbox(qa_team: QaTeam, role: str) -> dict[str, dict[str, Any]]:
    response = qa_team.http.get("/api/v1/inbox", headers=auth_header(qa_team.keys[role]))
    assert response.status_code == 200, response.text
    return {group["project"]: group for group in response.json()["projects"]}


def _codes(group: dict[str, Any], key: str) -> set[str]:
    return {str(item["code"]) for item in group[key]}


@pytest.mark.asyncio
async def test_each_role_sees_only_its_own_work(qa_team: QaTeam) -> None:
    for role in ("admin", "pm", "dev", "qa"):
        assert _inbox(qa_team, role) == {}

    codes = qa_team.chain()
    unassigned = qa_team.task("Unassigned", assignee=None)
    someone_elses = qa_team.task("Admin's own", assignee="Admin")
    for task in (unassigned, someone_elses):
        qa_team.link(task, codes["design"], "implements")
    waiting = qa_team.feedback(title="waiting")["code"]
    planned = qa_team.feedback(title="p", category="prd_design", targets=[codes["prd"]])["code"]
    coded = qa_team.feedback(title="c", category="code_impl", targets=[codes["task"]])
    fixed = qa_team.feedback(title="f", category="code_impl", targets=[codes["task"]])
    qa_team.finish_task(fixed["tasks"][0]["code"])
    qa_team.post("dev", "/feedback/resolve", ref=fixed["code"])
    flags = qa_team.open_flags(planned)

    pm = _inbox(qa_team, "pm")["VCL"]
    assert _codes(pm, "feedback") == {planned}
    assert pm["impact_flags"] == pm["dev_tasks"] == []

    dev = _inbox(qa_team, "dev")["VCL"]
    assert _codes(dev, "feedback") == {coded["code"]}
    assert _codes(dev, "dev_tasks") == {codes["task"], coded["tasks"][0]["code"]}
    assert _codes(dev, "impact_flags") == {
        flags[codes["design"]],
        flags[codes["task"]],
        flags[unassigned],
    }

    qa = _inbox(qa_team, "qa")["VCL"]
    assert _codes(qa, "feedback") == {waiting, fixed["code"]}
    assert {item["next_action"] for item in qa["feedback"]} == {"route", "verify"}
    assert _codes(qa, "impact_flags") == {flags[codes["case"]]}

    admin = _inbox(qa_team, "admin")["VCL"]["by_role"]
    assert _codes(admin["pm"], "feedback") == {planned}
    assert _codes(admin["dev"], "feedback") == {coded["code"]}
    assert _codes(admin["qa"], "feedback") == {waiting, fixed["code"]}
    assert flags[someone_elses] in _codes(admin["dev"], "impact_flags")
    assert someone_elses in _codes(admin["dev"], "dev_tasks")
    assert _inbox(qa_team, "other_pm") == {}

    qa_team.verify(fixed["code"], "fail")
    assert fixed["code"] in _codes(_inbox(qa_team, "dev")["VCL"], "feedback")

    async with mcp_client(qa_team.keys["pm"]) as (client,):
        result = await client.call_tool("my_inbox", {})
        assert _codes(result.data["projects"][0], "feedback") == {planned}


def test_projects_are_kept_apart(qa_team: QaTeam) -> None:
    qa_team.http.post(
        "/api/v1/admin/members",
        headers=auth_header(qa_team.keys["admin"]),
        json={"project": "OTHER", "user": "Dev Dan", "role": "dev"},
    )
    qa_team.task("Here")
    qa_team.request(
        "dev", "POST", "/tasks", json={"project": "OTHER", "title": "There", "assignee": "Dev Dan"}
    )
    inbox = _inbox(qa_team, "dev")
    assert {key: [t["title"] for t in group["dev_tasks"]] for key, group in inbox.items()} == {
        "OTHER": ["There"],
        "VCL": ["Here"],
    }


def test_task_context_has_feedback_flags_and_latest_run(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    context = qa_team.get("dev", "/tasks/context", ref=codes["task"])
    assert context["open_feedback"] == context["impact_flags"] == context["latest_test_runs"] == []

    qa_team.build("git:1")
    for result in ("passed", "failed"):
        qa_team.post(
            "qa",
            "/test-runs",
            build_ref="git:1",
            evidence_ids=[qa_team.evidence()],
            results=[
                {"test_case": codes["case"], "result": result, "evidence_ids": [qa_team.evidence()]}
            ],
        )
    open_ref = qa_team.feedback(test_case=codes["case"], test_run="RUN-002")["code"]
    closed = qa_team.feedback(title="noise", test_case=codes["case"])["code"]
    qa_team.post("qa", "/feedback/triage", ref=closed, reason="noise")
    qa_team.post(
        "qa", "/feedback/route", ref=open_ref, category="prd_design", targets=[codes["prd"]]
    )

    context = qa_team.get("dev", "/tasks/context", ref=codes["task"])
    assert [item["code"] for item in context["open_feedback"]] == [open_ref]
    assert len(context["impact_flags"]) == 3
    (latest,) = context["latest_test_runs"]
    assert (latest["test_run"], latest["result"]) == ("RUN-002", "failed")
    assert context["test_cases"][0]["last_run"] == "RUN-002"
    assert [item["code"] for item in context["prd_items"]] == [codes["prd"]]


def test_fix_task_context_includes_what_its_feedback_points_at(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    feedback = qa_team.feedback(category="code_impl", targets=[codes["design"]])
    context = qa_team.get("dev", "/tasks/context", ref=feedback["tasks"][0]["code"])
    assert [item["code"] for item in context["open_feedback"]] == [feedback["code"]]
    assert [item["code"] for item in context["system_designs"]] == [codes["design"]]
    assert [item["code"] for item in context["prd_items"]] == [codes["prd"]]


def test_trace_chain_includes_runs_and_feedback(qa_team: QaTeam) -> None:
    codes = qa_team.chain()
    ref = qa_team.feedback(category="code_impl", targets=[codes["task"]], test_case=codes["case"])
    chain = qa_team.get("pm", "/trace/chain", ref=codes["prd"])
    assert {ref["code"], ref["tasks"][0]["code"]} <= {node["code"] for node in chain["nodes"]}
    qa_team.refuse(
        "admin",
        "/trace/link",
        "VALIDATION_ERROR",
        **{"from": codes["prd"], "to": ref["code"], "rel": "reports"},
    )
