"""TestRun submission rules, baseline fill, idempotency, and reports."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from tests.mcp_client import mcp_client
from tests.qa_team import QaTeam


def test_first_run_has_no_baseline_then_it_auto_fills(qa_team: QaTeam) -> None:
    case = qa_team.case()
    qa_team.build("git:1")

    def submit(**extra: str) -> dict[str, object]:
        return qa_team.post(
            "qa",
            "/test-runs",
            build_ref="git:1",
            evidence_ids=[qa_team.evidence()],
            results=[{"test_case": case, "result": "passed"}],
            **extra,
        )

    first = submit()
    assert (first["code"], first["baseline_ref"]) == ("RUN-001", None)
    qa_team.build("release:1", baseline=True)
    assert submit()["baseline_ref"] == "release:1"
    assert submit(baseline_ref="git:1")["baseline_ref"] == "git:1"
    assert qa_team.get("qa", "/test-runs/detail", ref="RUN-001")["baseline_ref"] is None


def test_run_updates_cases_and_every_role_reads_the_report(qa_team: QaTeam) -> None:
    passed, failed = qa_team.case("Login works"), qa_team.case("Revoke works")
    qa_team.build("git:1")
    run_log, case_log = qa_team.evidence(), qa_team.evidence()
    run = qa_team.post(
        "qa",
        "/test-runs",
        build_ref="git:1",
        summary_md="Two cases",
        evidence_ids=[run_log],
        results=[
            {"test_case": "Login works", "result": "passed"},
            {
                "test_case": failed,
                "result": "failed",
                "evidence_ids": [case_log],
                "note_md": "still saves",
            },
        ],
    )
    assert run["created"] is True
    assert run["counts"] == {"passed": 1, "failed": 1, "blocked": 0}
    for ref, result in ((passed, "passed"), (failed, "failed")):
        case = qa_team.artifact(ref)
        assert (case["last_result"], case["last_run"], case["version"]) == (result, "RUN-001", 1)

    for role in ("admin", "pm", "dev", "qa"):
        assert [row["code"] for row in qa_team.get(role, "/test-runs")["test_runs"]] == ["RUN-001"]
        report = qa_team.get(role, "/test-runs/detail", ref="run-001")
        assert [item["code"] for item in report["evidence"]] == [run_log]
        by_case = {item["test_case"]: item for item in report["results"]}
        assert by_case[passed]["evidence"] == []
        assert by_case[failed]["note_md"] == "still saves"
        assert [item["code"] for item in by_case[failed]["evidence"]] == [case_log]
    for role in ("pm", "dev"):
        qa_team.refuse(role, "/test-runs", "FORBIDDEN", build_ref="git:1")
    outsider = qa_team.request("other_pm", "GET", "/test-runs", params={"project": "VCL"})
    assert outsider.status_code == 403


def test_missing_evidence_is_refused_and_changes_nothing(qa_team: QaTeam) -> None:
    case = qa_team.case()
    qa_team.build("git:1")
    passed = [{"test_case": case, "result": "passed"}]
    log = qa_team.evidence()

    def refuse(code: str, evidence: list[str], results: list[dict[str, object]]) -> None:
        qa_team.refuse(
            "qa", "/test-runs", code, build_ref="git:1", evidence_ids=evidence, results=results
        )

    refuse("EVIDENCE_REQUIRED", [], passed)
    refuse("EVIDENCE_REQUIRED", ["EV-999"], passed)
    refuse("NOT_FOUND", [log, "EV-999"], passed)
    for result in ("failed", "blocked"):
        refuse("EVIDENCE_REQUIRED", [log], [{"test_case": case, "result": result}])
    refuse("VALIDATION_ERROR", [log], [])
    refuse("VALIDATION_ERROR", [log], passed * 2)
    refuse("VALIDATION_ERROR", [log], [{"test_case": case, "result": "skipped"}])

    assert qa_team.get("qa", "/test-runs")["test_runs"] == []
    assert qa_team.artifact(case)["last_result"] == "untested"
    assert qa_team.get("qa", "/evidence", ref=log)["owner"] is None


def test_evidence_from_another_project_does_not_count(qa_team: QaTeam) -> None:
    foreign = qa_team.request(
        "admin", "POST", "/evidence", data={"project": "OTHER"}, files={"file": ("a.log", b"x")}
    ).json()
    qa_team.build("git:1")
    qa_team.refuse(
        "qa",
        "/test-runs",
        "EVIDENCE_REQUIRED",
        build_ref="git:1",
        evidence_ids=[foreign["code"], foreign["id"]],
        results=[{"test_case": qa_team.case(), "result": "passed"}],
    )


def test_refs_must_be_registered_and_exact(qa_team: QaTeam) -> None:
    qa_team.case("Revoke ends sessions")
    qa_team.build("git:1")
    body = {
        "evidence_ids": [qa_team.evidence()],
        "results": [{"test_case": "Revoke", "result": "passed"}],
    }
    qa_team.refuse("qa", "/test-runs", "NOT_FOUND", build_ref="git:nope", **body)
    qa_team.refuse(
        "qa", "/test-runs", "NOT_FOUND", build_ref="git:1", baseline_ref="git:nope", **body
    )
    error = qa_team.refuse("qa", "/test-runs", "AMBIGUOUS_REF", build_ref="git:1", **body)
    assert [item["code"] for item in error["candidates"]] == ["TC-001"]


def test_same_idempotency_key_returns_the_first_run(qa_team: QaTeam) -> None:
    case = qa_team.case()
    qa_team.build("git:1")
    log = qa_team.evidence()

    def submit(_: int) -> dict[str, object]:
        return qa_team.post(
            "qa",
            "/test-runs",
            build_ref="git:1",
            evidence_ids=[log],
            results=[{"test_case": case, "result": "passed"}],
            idempotency_key="qa-1",
        )

    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(submit, range(4)))
    assert {run["code"] for run in runs} == {"RUN-001"}
    assert sorted(bool(run["created"]) for run in runs) == [False, False, False, True]
    assert len(qa_team.get("qa", "/test-runs")["test_runs"]) == 1


def test_passed_can_only_come_from_a_run(qa_team: QaTeam) -> None:
    case = qa_team.case()
    error = qa_team.refuse(
        "qa", "/test-cases", "INVALID_STATE", ref=case, expected_version=1, last_result="passed"
    )
    assert "test-run submit" in error["hint"]


@pytest.mark.asyncio
async def test_mcp_submits_and_reads_runs(qa_team: QaTeam) -> None:
    case = qa_team.case()
    qa_team.build("git:1")
    log, shot = qa_team.evidence(), qa_team.evidence()
    keys = qa_team.keys
    async with mcp_client(keys["qa"], keys["pm"], keys["dev"], keys["admin"]) as clients:
        run = await clients[0].call_tool(
            "submit_test_run",
            {
                "project": "VCL",
                "build_ref": "git:1",
                "evidence_ids": [log],
                "results": [{"test_case": case, "result": "blocked", "evidence_ids": [shot]}],
            },
        )
        assert run.data["code"] == "RUN-001"
        for client in clients:
            listed = await client.call_tool("list_test_runs", {"project": "VCL"})
            assert listed.data["test_runs"][0]["counts"]["blocked"] == 1
            report = await client.call_tool("get_test_run", {"project": "VCL", "ref": "RUN-001"})
            assert report.data["results"][0]["evidence"][0]["code"] == shot
