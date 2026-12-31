"""Helpers shared by every vcl command group."""

from __future__ import annotations

import json
from typing import Annotated, Any, NoReturn

import typer

from vcl.adapters.cli.client import CliError, load_api_key, read_text_file, request_json

JsonFlag = Annotated[bool, typer.Option("--json", help="Print JSON.")]
ProjectOption = Annotated[
    str | None,
    typer.Option(
        "--project",
        envvar="VCL_PROJECT",
        help="Project key. Can be omitted when you belong to one project.",
    ),
]


def command_group(help_text: str, examples: list[str]) -> typer.Typer:
    example_block = "\n".join(f"  {line}" for line in examples)
    return typer.Typer(
        help=f"{help_text}\n\nExamples:\n\n\b\n{example_block}",
        no_args_is_help=True,
        add_completion=False,
        rich_markup_mode=None,
        context_settings={"help_option_names": ["-h", "--help"]},
    )


def fail(error: CliError, *, json_output: bool = False) -> NoReturn:
    if json_output:
        body: dict[str, Any] = {
            "code": error.code,
            "message": error.message,
            "hint": error.hint,
        }
        body.update(error.details)
        typer.echo(json.dumps({"error": body}, ensure_ascii=False))
        raise typer.Exit(error.exit_code)
    typer.echo(f"Error: {error.message}", err=True)
    if error.hint:
        typer.echo(error.hint, err=True)
    if error.code == "AMBIGUOUS_REF":
        for candidate in error.details.get("candidates") or []:
            typer.echo(
                f"  {candidate.get('code')}: {candidate.get('title')} ({candidate.get('status')})",
                err=True,
            )
    for item in error.details.get("unmet") or []:
        typer.echo(f"  {item.get('code')}: {item.get('reason')}", err=True)
    raise typer.Exit(error.exit_code)


def fail_usage(message: str, example: str, *, json_output: bool) -> NoReturn:
    fail(
        CliError(message, exit_code=2, hint=f"Example: {example}", code="VALIDATION_ERROR"),
        json_output=json_output,
    )


def require(value: str | None, flag: str, example: str, *, json_output: bool) -> str:
    if value is None or not str(value).strip():
        fail_usage(f"{flag} is required.", example, json_output=json_output)
    return str(value).strip()


def project_or_only(value: str | None, example: str, *, json_output: bool) -> str:
    """The given project, or the caller's project when there is exactly one."""
    if value is not None and value.strip():
        return value.strip()
    try:
        payload = request_json("GET", "/api/v1/projects", api_key=load_api_key())
    except CliError as exc:
        fail(exc, json_output=json_output)
    active = [item["key"] for item in payload["projects"] if item["status"] == "active"]
    if len(active) != 1:
        found = f"you can access {', '.join(active)}" if active else "you have no active project"
        fail_usage(f"--project is required: {found}.", example, json_output=json_output)
    return str(active[0])


def call(
    method: str,
    path: str,
    *,
    json_output: bool,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    files: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    try:
        api_key = load_api_key()
        payload = request_json(
            method,
            path,
            api_key=api_key,
            timeout=timeout,
            json_body=json_body,
            params=params,
            data=data,
            files=files,
        )
    except CliError as exc:
        fail(exc, json_output=json_output)
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
    return payload


def read_json_object(path: str, example: str, *, json_output: bool) -> dict[str, Any]:
    """Read a JSON object from a file, or from stdin when the path is `-`."""
    try:
        parsed = json.loads(read_text_file(path))
    except CliError as exc:
        fail(exc, json_output=json_output)
    except json.JSONDecodeError as exc:
        fail_usage(
            f"{'stdin' if path == '-' else path} is not valid JSON: line {exc.lineno}, {exc.msg}.",
            example,
            json_output=json_output,
        )
    if not isinstance(parsed, dict):
        fail_usage(f"{path} must contain a JSON object.", example, json_output=json_output)
    return parsed
