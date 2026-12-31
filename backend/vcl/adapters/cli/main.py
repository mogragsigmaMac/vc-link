"""Typer entry for the vcl HTTP CLI."""

from __future__ import annotations

import json
from typing import Annotated

import typer

from vcl.adapters.cli.client import CliError, load_api_key, request_json

app = typer.Typer(
    name="vcl",
    help=(
        "VC Link CLI. Talks to /api/v1 over HTTP and never opens the database.\n\n"
        "Examples:\n\n"
        "\b\n"
        "  vcl --help\n"
        "  vcl auth whoami\n"
        "  VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami --json"
    ),
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
    context_settings={"help_option_names": ["-h", "--help"]},
)
auth_app = typer.Typer(
    help=(
        "Authentication commands.\n\n"
        "Examples:\n\n"
        "\b\n"
        "  vcl auth --help\n"
        "  vcl auth whoami\n"
        "  vcl auth whoami --json"
    ),
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
    context_settings={"help_option_names": ["-h", "--help"]},
)
app.add_typer(auth_app, name="auth")


def _fail(error: CliError, *, json_output: bool = False) -> None:
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "error": {
                        "code": error.code,
                        "message": error.message,
                        "hint": error.hint,
                    }
                },
                ensure_ascii=False,
            )
        )
        raise typer.Exit(error.exit_code)
    typer.echo(f"Error: {error.message}", err=True)
    if error.hint:
        typer.echo(error.hint, err=True)
    raise typer.Exit(error.exit_code)


@app.callback()
def _root() -> None:
    """VC Link command-line client.

    Examples:

    \b
      vcl --help
      vcl auth whoami
      VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami --json
    """


@auth_app.callback()
def _auth() -> None:
    """Inspect the current API key.

    Examples:

    \b
      vcl auth --help
      vcl auth whoami
      vcl auth whoami --json
    """


@auth_app.command("whoami")
def whoami(
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print the Principal as JSON."),
    ] = False,
) -> None:
    """Return the Principal for VCL_API_KEY or ~/.config/vcl/credentials.

    Examples:

    \b
      vcl auth whoami
      vcl auth whoami --json
      VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami --json
    """
    try:
        api_key = load_api_key()
        payload = request_json("GET", "/api/v1/auth/whoami", api_key=api_key)
    except CliError as exc:
        _fail(exc, json_output=json_output)
        return

    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    user = payload.get("user", {})
    typer.echo(f"user: {user.get('name')} ({payload.get('role')})")
    typer.echo(f"user_id: {user.get('id')}")
    typer.echo(f"role: {payload.get('role')}")
    typer.echo(f"key_id: {payload.get('key_id')}")
    typer.echo(f"channel: {payload.get('channel')}")
    projects = payload.get("projects") or []
    typer.echo(f"projects: {len(projects)}")
    for project in projects:
        typer.echo(f"  - {project.get('key')}: {project.get('name')}")


def run() -> None:
    app()
