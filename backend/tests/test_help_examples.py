"""--help Examples must stay on separate copy-pasteable lines."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl")
    return subprocess.run(
        cmd,
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def _assert_examples_on_own_lines(help_text: str, examples: list[str]) -> None:
    lines = [line.rstrip() for line in help_text.splitlines()]
    stripped = [line.strip() for line in lines]
    assert "Examples:" in stripped
    examples_index = stripped.index("Examples:")
    assert stripped[examples_index] == "Examples:"
    for example in examples:
        matching = [line for line in stripped if line == example]
        assert matching, f"missing standalone example line: {example!r}\n{help_text}"
        assert stripped.index(example) > examples_index


def test_vcl_help_examples_are_separate_lines() -> None:
    root = _run(["uv", "run", "vcl", "--help"])
    assert root.returncode == 0, root.stderr
    _assert_examples_on_own_lines(
        root.stdout,
        [
            "vcl --help",
            "vcl auth whoami",
            "VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami --json",
        ],
    )

    admin_create = _run(["uv", "run", "vcl", "admin", "project", "create", "--help"])
    assert admin_create.returncode == 0, admin_create.stderr
    _assert_examples_on_own_lines(
        admin_create.stdout,
        ['vcl admin project create --key VCL --name "VC Link" --json'],
    )

    key_revoke = _run(["uv", "run", "vcl", "admin", "key", "revoke", "--help"])
    assert key_revoke.returncode == 0, key_revoke.stderr
    _assert_examples_on_own_lines(
        key_revoke.stdout,
        [
            "vcl admin key revoke --prefix a1b2c3d4 --dry-run --json",
            "vcl admin key revoke --prefix a1b2c3d4 --json",
        ],
    )

    whoami = _run(["uv", "run", "vcl", "auth", "whoami", "--help"])
    assert whoami.returncode == 0, whoami.stderr
    _assert_examples_on_own_lines(
        whoami.stdout,
        [
            "vcl auth whoami",
            "vcl auth whoami --json",
            "VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami --json",
        ],
    )


def test_admin_help_examples_are_separate_lines() -> None:
    root = _run(["uv", "run", "vcl-admin", "--help"])
    assert root.returncode == 0, root.stderr
    _assert_examples_on_own_lines(
        root.stdout,
        [
            "vcl-admin --help",
            'vcl-admin bootstrap --name "Admin"',
            'vcl-admin reset-key --name "Admin"',
        ],
    )

    bootstrap = _run(["uv", "run", "vcl-admin", "bootstrap", "--help"])
    assert bootstrap.returncode == 0, bootstrap.stderr
    _assert_examples_on_own_lines(
        bootstrap.stdout,
        [
            'vcl-admin bootstrap --name "Admin"',
            'vcl-admin bootstrap --name "Admin" --json',
        ],
    )
