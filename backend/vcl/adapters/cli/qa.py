"""QA loop commands: evidence, test runs, feedback, and impact flags."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any

import typer

from vcl.adapters.cli.client import CliError, download_file, load_api_key
from vcl.adapters.cli.common import (
    JsonFlag,
    ProjectOption,
    call,
    command_group,
    fail,
    fail_usage,
    project_or_only,
    read_json_object,
    require,
)

# Recordings can be large, and the server hashes the whole file before it answers.
_UPLOAD_TIMEOUT = 600.0

evidence_app = command_group(
    "Evidence files: logs, screenshots, recordings, and command output.",
    ["vcl evidence upload --project VCL --file shot.png --json"],
)
test_run_app = command_group(
    "Test runs and their per-case results.",
    [
        "vcl test-run submit --file run.json --idempotency-key qa-run-01 --json",
        "vcl test-run get RUN-006 --project VCL --json",
    ],
)
feedback_app = command_group(
    "Test feedback: submit, route, triage, resolve, and verify.",
    [
        "vcl feedback submit --project VCL --file feedback.json --json",
        "vcl feedback route FB-014 --category prd_design --target PRD-007 --json",
    ],
)
impact_app = command_group(
    "Impact flags on work downstream of a change.",
    [
        "vcl impact list --project VCL --mine --json",
        "vcl impact ack IMP-009 --resolution linked-tasks --task TASK-030 --json",
    ],
)

RefArgument = Annotated[str, typer.Argument(help="Code or exact title.")]
FileOption = Annotated[
    str | None, typer.Option("--file", help="JSON file, or - to read from stdin.")
]
KeyOption = Annotated[
    str | None,
    typer.Option("--idempotency-key", help="Repeating a key returns the first record."),
]
CategoryOption = Annotated[
    str | None, typer.Option("--category", help="prd_design (PM fixes) or code_impl (dev fixes).")
]
TargetOption = Annotated[
    list[str] | None, typer.Option("--target", help="What needs fixing. Repeatable.")
]


@evidence_app.command("upload")
def evidence_upload(
    file: Annotated[
        str | None, typer.Option("--file", help="File to upload, or - to read from stdin.")
    ] = None,
    project: ProjectOption = None,
    kind: Annotated[
        str | None,
        typer.Option("--kind", help="screenshot, log, recording, or output. Guessed if omitted."),
    ] = None,
    name: Annotated[
        str | None, typer.Option("--name", help="Stored filename. Defaults to the file's own.")
    ] = None,
    json_output: JsonFlag = False,
) -> None:
    """Upload one evidence file and print its EV code.

    Examples:

    \b
      vcl evidence upload --project VCL --file shot.png --json
      vcl evidence upload --project VCL --file run.log --kind log --json
      make test 2>&1 | vcl evidence upload --project VCL --file - --name test.log --json
    """
    example = "vcl evidence upload --project VCL --file shot.png"
    source = require(file, "--file", example, json_output=json_output)
    if source != "-" and not Path(source).is_file():
        fail_usage(f"file not found: {source}", example, json_output=json_output)
    project_key = project_or_only(project, example, json_output=json_output)
    data = {"project": project_key} | ({"kind": kind} if kind else {})
    if source == "-":
        payload = _upload(name or "stdin.log", sys.stdin.buffer.read(), data, json_output)
    else:
        try:
            with Path(source).open("rb") as handle:
                payload = _upload(name or Path(source).name, handle, data, json_output)
        except OSError as exc:
            fail_usage(f"cannot read {source}: {exc.strerror}", example, json_output=json_output)
    if not json_output:
        typer.echo(f"evidence: {payload['code']} {payload['kind']} {payload['size']} bytes")


@evidence_app.command("get")
def evidence_get(
    ref: Annotated[str, typer.Argument(help="Evidence code.")],
    project: ProjectOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Show what an evidence file is and which record it belongs to.

    Examples:

    \b
      vcl evidence get EV-030 --project VCL --json
    """
    example = "vcl evidence get EV-030 --project VCL"
    payload = call(
        "GET",
        "/api/v1/evidence",
        json_output=json_output,
        params={"project": project_or_only(project, example, json_output=json_output), "ref": ref},
    )
    if not json_output:
        owner = payload.get("owner") or {}
        typer.echo(f"{payload['code']}: {payload['filename']} ({payload['kind']})")
        typer.echo(f"size: {payload['size']} sha256: {payload['sha256']}")
        typer.echo(f"attached to: {owner.get('code', 'nothing yet')}")


@evidence_app.command("download")
def evidence_download(
    ref: Annotated[str, typer.Argument(help="Evidence code.")],
    project: ProjectOption = None,
    output: Annotated[
        str | None, typer.Option("--output", help="Where to save it. Defaults to its own name.")
    ] = None,
    json_output: JsonFlag = False,
) -> None:
    """Save an evidence file locally. An existing file is never overwritten.

    Examples:

    \b
      vcl evidence download EV-030 --project VCL --json
      vcl evidence download EV-030 --project VCL --output run.log --json
    """
    example = "vcl evidence download EV-030 --project VCL --output run.log"
    params = {"project": project_or_only(project, example, json_output=json_output), "ref": ref}
    try:
        saved = download_file(
            "/api/v1/evidence/content", api_key=load_api_key(), params=params, output=output
        )
    except CliError as exc:
        fail(exc, json_output=json_output)
    if json_output:
        typer.echo(json.dumps({"ref": ref, "path": str(saved), "size": saved.stat().st_size}))
    else:
        typer.echo(f"saved: {saved}")


@test_run_app.command("submit")
def test_run_submit(
    file: FileOption = None,
    project: ProjectOption = None,
    idempotency_key: KeyOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Submit one round of real testing on a registered build.

    The JSON needs build_ref, evidence_ids for the whole run, and results. Failed and blocked
    results each need their own evidence_ids.

    Examples:

    \b
      vcl test-run submit --file run.json --idempotency-key qa-run-01 --json
      cat run.json | vcl test-run submit --project VCL --file - --json
    """
    example = "vcl test-run submit --project VCL --file run.json"
    body = _submission(file, project, idempotency_key, example, json_output)
    payload = call("POST", "/api/v1/test-runs", json_output=json_output, json_body=body)
    if not json_output:
        _print_run(payload)


@test_run_app.command("list")
def test_run_list(project: ProjectOption = None, json_output: JsonFlag = False) -> None:
    """List test runs, newest first.

    Examples:

    \b
      vcl test-run list --project VCL --json
    """
    example = "vcl test-run list --project VCL"
    payload = call(
        "GET",
        "/api/v1/test-runs",
        json_output=json_output,
        params={"project": project_or_only(project, example, json_output=json_output)},
    )
    if not json_output:
        for run in payload["test_runs"]:
            _print_run(run)


@test_run_app.command("get")
def test_run_get(
    ref: Annotated[str, typer.Argument(help="Test run code.")],
    project: ProjectOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Show a test run: case results, evidence, and the feedback it led to.

    Examples:

    \b
      vcl test-run get RUN-006 --project VCL --json
    """
    example = "vcl test-run get RUN-006 --project VCL"
    payload = call(
        "GET",
        "/api/v1/test-runs/detail",
        json_output=json_output,
        params={"project": project_or_only(project, example, json_output=json_output), "ref": ref},
    )
    if json_output:
        return
    _print_run(payload)
    typer.echo(f"evidence: {_codes(payload['evidence'])}")
    for item in payload["results"]:
        typer.echo(f"  {item['test_case']}: {item['result']} {_codes(item['evidence'])}".rstrip())
    for item in payload["feedback"]:
        typer.echo(f"feedback: {item['code']} {item['title']} ({item['status']})")


@feedback_app.command("submit")
def feedback_submit(
    file: FileOption = None,
    project: ProjectOption = None,
    idempotency_key: KeyOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Report a problem found in real testing.

    The JSON needs title, build_ref, severity, repro_steps, expected, actual, and evidence_ids.
    Add category and targets to route it straight away.

    Examples:

    \b
      vcl feedback submit --project VCL --file feedback.json --idempotency-key qa-014 --json
      cat feedback.json | vcl feedback submit --project VCL --file - --json
    """
    example = "vcl feedback submit --project VCL --file feedback.json"
    body = _submission(file, project, idempotency_key, example, json_output)
    payload = call("POST", "/api/v1/feedback", json_output=json_output, json_body=body)
    _print_feedback(payload, json_output)


@feedback_app.command("list")
def feedback_list(
    project: ProjectOption = None,
    status: Annotated[str | None, typer.Option("--status")] = None,
    category: Annotated[str | None, typer.Option("--category")] = None,
    json_output: JsonFlag = False,
) -> None:
    """List feedback: new before pre-existing, then by severity, then newest first.

    Examples:

    \b
      vcl feedback list --project VCL --json
      vcl feedback list --project VCL --status fixed --json
    """
    example = "vcl feedback list --project VCL"
    params = {
        "project": project_or_only(project, example, json_output=json_output),
        "status": status,
        "category": category,
    }
    payload = call(
        "GET",
        "/api/v1/feedback",
        json_output=json_output,
        params={key: value for key, value in params.items() if value is not None},
    )
    if not json_output:
        for item in payload["feedback"]:
            typer.echo(feedback_line(item))


@feedback_app.command("get")
def feedback_get(
    ref: RefArgument, project: ProjectOption = None, json_output: JsonFlag = False
) -> None:
    """Show one feedback item with its evidence, impact flags, and tasks.

    Examples:

    \b
      vcl feedback get FB-014 --project VCL --json
    """
    example = "vcl feedback get FB-014 --project VCL"
    payload = call(
        "GET",
        "/api/v1/feedback/detail",
        json_output=json_output,
        params={"project": project_or_only(project, example, json_output=json_output), "ref": ref},
    )
    _print_feedback(payload, json_output)


@feedback_app.command("route")
def feedback_route(
    ref: RefArgument,
    project: ProjectOption = None,
    category: CategoryOption = None,
    target: TargetOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Send submitted feedback to the role that fixes it. Repeating it changes nothing.

    prd_design targets PRD items or UI specs. code_impl targets designs or dev tasks.

    Examples:

    \b
      vcl feedback route FB-014 --category prd_design --target PRD-007 --json
      vcl feedback route FB-015 --category code_impl --target TASK-021 --json
    """
    example = "vcl feedback route FB-014 --category prd_design --target PRD-007"
    chosen = require(category, "--category", example, json_output=json_output)
    if not target:
        fail_usage("--target is required.", example, json_output=json_output)
    _feedback_action(
        "route", ref, project, example, json_output, {"category": chosen, "targets": target}
    )


@feedback_app.command("triage")
def feedback_triage(
    ref: RefArgument,
    project: ProjectOption = None,
    duplicate_of: Annotated[
        str | None, typer.Option("--duplicate-of", help="Close it as a duplicate of this one.")
    ] = None,
    reject: Annotated[
        bool, typer.Option("--reject", help="Close it as not a problem. Needs --reason.")
    ] = False,
    reason: Annotated[str | None, typer.Option("--reason")] = None,
    category: CategoryOption = None,
    target: TargetOption = None,
    json_output: JsonFlag = False,
) -> None:
    """Close feedback your role is handling, or move it to the other path.

    Examples:

    \b
      vcl feedback triage FB-015 --duplicate-of FB-014 --json
      vcl feedback triage FB-016 --reject --reason "cannot reproduce" --json
      vcl feedback triage FB-017 --category code_impl --target TASK-021 --json
    """
    example = 'vcl feedback triage FB-016 --reject --reason "cannot reproduce"'
    if reject:
        reason = require(reason, "--reason", example, json_output=json_output)
    elif reason is not None:
        fail_usage("--reason only applies with --reject.", example, json_output=json_output)
    _feedback_action(
        "triage",
        ref,
        project,
        example,
        json_output,
        {
            "duplicate_of": duplicate_of,
            "reason": reason,
            "category": category,
            "targets": target or None,
        },
    )


@feedback_app.command("resolve")
def feedback_resolve(
    ref: RefArgument, project: ProjectOption = None, json_output: JsonFlag = False
) -> None:
    """Mark feedback fixed. Exits 7 and lists what is unfinished if the gate is not met.

    Examples:

    \b
      vcl feedback resolve FB-014 --json
    """
    _feedback_action(
        "resolve", ref, project, "vcl feedback resolve FB-014 --project VCL", json_output, {}
    )


@feedback_app.command("verify")
def feedback_verify(
    ref: RefArgument,
    project: ProjectOption = None,
    result: Annotated[str | None, typer.Option("--result", help="pass or fail.")] = None,
    build_ref: Annotated[
        str | None, typer.Option("--build-ref", help="Registered build you re-tested.")
    ] = None,
    evidence: Annotated[
        list[str] | None, typer.Option("--evidence", help="Evidence code. Repeatable.")
    ] = None,
    json_output: JsonFlag = False,
) -> None:
    """Record a real re-test of fixed feedback. fail reopens it.

    Examples:

    \b
      vcl feedback verify FB-014 --result pass --build-ref git:7b2d9e1 --evidence EV-040 --json
    """
    example = "vcl feedback verify FB-014 --result pass --build-ref git:7b2d9e1 --evidence EV-040"
    body = {
        "result": require(result, "--result", example, json_output=json_output),
        "build_ref": require(build_ref, "--build-ref", example, json_output=json_output),
        "evidence_ids": evidence or [],
    }
    _feedback_action("verify", ref, project, example, json_output, body)


@impact_app.command("list")
def impact_list(
    project: ProjectOption = None,
    role: Annotated[str | None, typer.Option("--role", help="pm, dev, or qa.")] = None,
    mine: Annotated[bool, typer.Option("--mine", help="Only flags for you.")] = False,
    json_output: JsonFlag = False,
) -> None:
    """List unacknowledged impact flags.

    Examples:

    \b
      vcl impact list --project VCL --mine --json
      vcl impact list --project VCL --role dev --json
    """
    example = "vcl impact list --project VCL --mine"
    params: dict[str, Any] = {
        "project": project_or_only(project, example, json_output=json_output),
        "mine": mine,
    }
    if role is not None:
        params["role"] = role
    payload = call("GET", "/api/v1/impact-flags", json_output=json_output, params=params)
    if not json_output:
        for flag in payload["impact_flags"]:
            typer.echo(impact_line(flag))


@impact_app.command("ack")
def impact_ack(
    ref: Annotated[str, typer.Argument(help="Impact flag code.")],
    project: ProjectOption = None,
    resolution: Annotated[
        str | None, typer.Option("--resolution", help="no-code-change or linked-tasks.")
    ] = None,
    reason: Annotated[
        str | None, typer.Option("--reason", help="Required with no-code-change.")
    ] = None,
    task: Annotated[
        list[str] | None,
        typer.Option("--task", help="Task carrying the change. Repeatable, with linked-tasks."),
    ] = None,
    json_output: JsonFlag = False,
) -> None:
    """Acknowledge an impact flag your role owns.

    Examples:

    \b
      vcl impact ack IMP-009 --resolution linked-tasks --task TASK-030 --json
      vcl impact ack IMP-010 --resolution no-code-change --reason "copy only" --json
    """
    example = "vcl impact ack IMP-009 --resolution linked-tasks --task TASK-030"
    body = {
        "resolution": require(resolution, "--resolution", example, json_output=json_output),
        "ref": ref,
        "reason": reason,
        "task_refs": task or None,
        "project": project_or_only(project, example, json_output=json_output),
    }
    payload = call("POST", "/api/v1/impact-flags/ack", json_output=json_output, json_body=body)
    if not json_output:
        typer.echo(f"{payload['code']}: {payload['resolution']} {', '.join(payload['tasks'])}")


def impact_line(flag: dict[str, Any]) -> str:
    entity = flag["entity"]
    return f"{flag['code']} on {entity['code']} ({flag['owner_role']}): {flag['reason']}"


def feedback_line(item: dict[str, Any]) -> str:
    action = f", next: {item['next_action']}" if item.get("next_action") else ""
    return (
        f"{item['code']}: {item['title']} "
        f"({item['severity']}, {item['baseline']}, {item['status']}{action})"
    )


def _upload(name: str, source: Any, data: dict[str, Any], json_output: bool) -> dict[str, Any]:
    return call(
        "POST",
        "/api/v1/evidence",
        json_output=json_output,
        data=data,
        files={"file": (name, source)},
        timeout=_UPLOAD_TIMEOUT,
    )


def _submission(
    file: str | None,
    project: str | None,
    idempotency_key: str | None,
    example: str,
    json_output: bool,
) -> dict[str, Any]:
    """The JSON file, with --project and --idempotency-key taking precedence over its fields."""
    path = require(file, "--file", example, json_output=json_output)
    body = read_json_object(path, example, json_output=json_output)
    body["project"] = project_or_only(
        project or body.get("project"), example, json_output=json_output
    )
    if idempotency_key is not None:
        body["idempotency_key"] = idempotency_key
    return body


def _feedback_action(
    action: str,
    ref: str,
    project: str | None,
    example: str,
    json_output: bool,
    body: dict[str, Any],
) -> None:
    project_key = project_or_only(project, example, json_output=json_output)
    payload = call(
        "POST",
        f"/api/v1/feedback/{action}",
        json_output=json_output,
        json_body={"project": project_key, "ref": ref, **body},
    )
    _print_feedback(payload, json_output)


def _print_run(run: dict[str, Any]) -> None:
    counts = ", ".join(f"{count} {name}" for name, count in run["counts"].items())
    baseline = run["baseline_ref"] or "none"
    typer.echo(f"{run['code']}: {counts} on {run['build_ref']} (baseline {baseline})")


def _print_feedback(payload: dict[str, Any], json_output: bool) -> None:
    if json_output:
        return
    typer.echo(feedback_line(payload))
    for target in payload["targets"]:
        typer.echo(f"  target {target['code']}: {target['status']} v{target['version']}")
    for flag in payload["impact_flags"]:
        state = flag["resolution"] or "not acknowledged"
        typer.echo(f"  impact {flag['code']} on {flag['entity']['code']}: {state}")
    for task in payload["tasks"]:
        typer.echo(f"  task {task['code']}: {task['status']}")


def _codes(evidence: list[dict[str, Any]]) -> str:
    return ", ".join(item["code"] for item in evidence)
