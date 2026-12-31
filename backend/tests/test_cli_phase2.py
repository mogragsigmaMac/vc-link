"""The vcl QA loop commands against a live server: output, stdin, and exit codes."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.qa_team import QaTeam

BACKEND = Path(__file__).resolve().parents[1]
VCL = BACKEND / ".venv" / "bin" / "vcl"

Run = subprocess.CompletedProcess[str]


@pytest.fixture
def vcl(qa_team: QaTeam, live_server: str, tmp_path: Path) -> Callable[..., Run]:
    def run(role: str, *args: str, stdin: str = "", **env: str) -> Run:
        return subprocess.run(
            [str(VCL), *args],
            cwd=tmp_path,
            env=os.environ | {"VCL_API_KEY": qa_team.keys[role], "VCL_BASE_URL": live_server} | env,
            input=stdin,
            check=False,
            capture_output=True,
            text=True,
        )

    return run


def _ok(result: Run) -> dict[str, Any]:
    assert result.returncode == 0, result.stdout + result.stderr
    return dict(json.loads(result.stdout))


def _error(result: Run, exit_code: int, code: str) -> dict[str, Any]:
    assert result.returncode == exit_code, result.stdout + result.stderr
    error = dict(json.loads(result.stdout)["error"])
    assert error["code"] == code
    assert error["message"]
    assert "hint" in error
    return error


def test_evidence_run_and_feedback_from_the_shell(
    vcl: Callable[..., Run], qa_team: QaTeam, tmp_path: Path
) -> None:
    codes = qa_team.chain()
    qa_team.build("git:1")
    log = tmp_path / "run.log"
    # Over the MCP limit, to show the CLI has no such limit.
    log.write_bytes(b"x" * (3 * 1024 * 1024))
    uploaded = _ok(vcl("qa", "evidence", "upload", "--file", str(log), "--json"))
    assert (uploaded["evidence_id"], uploaded["size"]) == ("EV-001", 3 * 1024 * 1024)
    piped = _ok(
        vcl(
            "qa",
            *("evidence", "upload", "--project", "VCL", "--file", "-", "--kind", "output"),
            "--json",
            stdin="piped output",
        )
    )
    assert piped["kind"] == "output"

    run = {
        "project": "VCL",
        "build_ref": "git:1",
        "evidence_ids": ["EV-001"],
        "results": [{"test_case": codes["case"], "result": "failed", "evidence_ids": ["EV-002"]}],
    }
    run_file = tmp_path / "run.json"
    run_file.write_text(json.dumps(run))
    submit = ("test-run", "submit", "--file", str(run_file), "--idempotency-key", "k", "--json")
    assert _ok(vcl("qa", *submit))["created"] is True
    assert _ok(vcl("qa", *submit))["created"] is False
    for role in ("admin", "pm", "dev", "qa"):
        listed = _ok(vcl(role, "test-run", "list", "--project", "VCL", "--json"))
        assert [row["code"] for row in listed["test_runs"]] == ["RUN-001"]
        report = _ok(vcl(role, "test-run", "get", "RUN-001", "--project", "VCL", "--json"))
        assert report["results"][0]["result"] == "failed"

    download = ("evidence", "download", "EV-002", "--json")
    saved = _ok(vcl("dev", *download))
    assert (tmp_path / saved["path"]).read_text() == "piped output"
    _error(vcl("dev", *download), 2, "VALIDATION_ERROR")
    assert _ok(vcl("pm", "evidence", "get", "EV-002", "--json"))["owner"]["code"] == "RUN-001"

    qa_team.evidence()
    feedback = {
        "title": "Saves after revoke",
        "build_ref": "git:1",
        "severity": "high",
        "repro_steps": ["Save"],
        "expected": "Refused",
        "actual": "Saved",
        "evidence_ids": ["EV-003"],
    }
    submit = ("feedback", "submit", "--file", "-", "--idempotency-key", "f", "--json")
    first = _ok(vcl("qa", *submit, stdin=json.dumps(feedback)))
    assert (first["code"], first["project"]) == ("FB-001", "VCL")
    assert _ok(vcl("qa", *submit, stdin=json.dumps(feedback)))["created"] is False
    route = ("feedback", "route", "FB-001", "--category", "prd_design", "--target")
    _error(vcl("qa", *route, codes["task"], "--json"), 2, "TARGET_KIND_MISMATCH")
    _error(vcl("qa", *route, "Revoke", "--json"), 8, "AMBIGUOUS_REF")
    _error(vcl("pm", *route, codes["prd"], "--json"), 4, "FORBIDDEN")
    assert _ok(vcl("qa", *route, codes["prd"], "--json"))["status"] == "routed_pm"

    error = _error(vcl("pm", "feedback", "resolve", "FB-001", "--json"), 7, "GATE_NOT_SATISFIED")
    assert {item["condition"] for item in error["unmet"]} == {
        "target_revised",
        "target_ready",
        "impact_acknowledged",
    }
    text = vcl("pm", "feedback", "resolve", "FB-001")
    assert text.returncode == 7
    assert f"{codes['prd']}: status is needs_revision; needs ready" in text.stderr

    mine = _ok(vcl("dev", "impact", "list", "--mine", "--json"))["impact_flags"]
    first_flag, second_flag = (flag["code"] for flag in mine)
    ack = ("impact", "ack", first_flag, "--resolution", "linked-tasks", "--task", codes["task"])
    assert _ok(vcl("dev", *ack, "--json"))["tasks"] == [codes["task"]]
    _error(
        vcl("dev", "impact", "ack", second_flag, "--resolution", "no-code-change", "--json"),
        2,
        "VALIDATION_ERROR",
    )
    inbox = vcl("dev", "inbox")
    assert second_flag in inbox.stdout
    assert codes["task"] in inbox.stdout
    assert "FB-001" in vcl("admin", "inbox").stdout

    reject = ("feedback", "triage", "FB-001", "--reject")
    _error(vcl("pm", *reject, "--json"), 2, "VALIDATION_ERROR")
    assert _ok(vcl("pm", *reject, "--reason", "by design", "--json"))["status"] == "rejected"
    _error(vcl("pm", *reject, "--reason", "again", "--json"), 7, "INVALID_STATE")
    verify = ("feedback", "verify", "FB-001", "--result", "pass", "--build-ref", "git:1")
    _error(vcl("qa", *verify, "--json"), 7, "INVALID_STATE")
    listed = _ok(vcl("qa", "feedback", "list", "--status", "rejected", "--json"))
    assert [row["code"] for row in listed["feedback"]] == ["FB-001"]


def test_ui_spec_get_accepts_a_positional_ref(vcl: Callable[..., Run], qa_team: QaTeam) -> None:
    prd = qa_team.prd()
    spec = qa_team.post("pm", "/ui-specs", title="Key page", prd=prd)["code"]
    base = ("ui-spec", "get", "--project", "VCL", "--json")
    for arguments in ((spec,), ("Key page",), (prd,), ("--ref", spec), (spec, "--ref", spec)):
        assert _ok(vcl("dev", *base, *arguments))["code"] == spec
    _error(vcl("dev", *base), 2, "VALIDATION_ERROR")
    _error(vcl("dev", *base, spec, "--ref", prd), 2, "VALIDATION_ERROR")


def test_every_failure_is_json_when_asked(vcl: Callable[..., Run], tmp_path: Path) -> None:
    (tmp_path / "list.json").write_text("[]")
    (tmp_path / "bad.json").write_text("{")
    (tmp_path / "binary").write_bytes(b"\xff\xfe\x00")
    submit = ("test-run", "submit", "--project", "VCL", "--file")
    for arguments in (
        ("task", "context"),
        ("feedback", "route", "FB-001"),
        ("feedback", "bogus"),
        ("inbox", "--bogus"),
        ("test-run", "submit"),
        (*submit, "missing.json"),
        (*submit, "list.json"),
        (*submit, "bad.json"),
        (*submit, "binary"),
        ("evidence", "upload", "--file", "missing.png"),
        ("prd", "upsert", "--project", "VCL", "--title", "x", "--body-file", "missing.md"),
    ):
        error = _error(vcl("qa", *arguments, "--json"), 2, "VALIDATION_ERROR")
        assert error["hint"], arguments
    _error(vcl("qa", "test-run", "get", "RUN-404", "--json"), 6, "NOT_FOUND")
    _error(vcl("qa", "inbox", "--json", VCL_API_KEY="vcl_bad"), 3, "UNAUTHENTICATED")
    # An admin sees two projects, so the project cannot be guessed.
    error = _error(vcl("admin", "feedback", "list", "--json"), 2, "VALIDATION_ERROR")
    assert "OTHER, VCL" in error["message"]
    assert _ok(vcl("admin", "feedback", "list", "--json", VCL_PROJECT="VCL"))["feedback"] == []


def test_phase2_help_examples_are_separate_lines() -> None:
    for command, example in (
        ("evidence upload", "vcl evidence upload --project VCL --file shot.png --json"),
        ("test-run submit", "cat run.json | vcl test-run submit --project VCL --file - --json"),
        ("feedback triage", "vcl feedback triage FB-015 --duplicate-of FB-014 --json"),
        ("impact ack", "vcl impact ack IMP-009 --resolution linked-tasks --task TASK-030 --json"),
        ("ui-spec get", "vcl ui-spec get UIS-001 --project VCL --json"),
    ):
        shown = subprocess.run(
            [str(VCL), *command.split(), "--help"], check=True, capture_output=True, text=True
        )
        lines = [line.strip() for line in shown.stdout.splitlines()]
        assert lines.index(example) > lines.index("Examples:")
