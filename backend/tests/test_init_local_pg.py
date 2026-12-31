"""deploy/init-local-pg.sh must stay version-agnostic and free of dead helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "init-local-pg.sh"


def test_init_local_pg_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_init_local_pg_detects_cluster_version_dynamically() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "pg_lsclusters" in source
    assert "pg_ctlcluster 16" not in source
    assert "psql_super" not in source
    assert "found = 1" in source


def test_init_local_pg_awk_emits_a_single_cluster_line() -> None:
    sample = "\n".join(
        [
            "16 main 5432 down postgres /var/lib/postgresql/16/main /var/log/postgresql/a.log",
            "17 main 5433 online postgres /var/lib/postgresql/17/main /var/log/postgresql/b.log",
        ]
    )
    result = subprocess.run(
        [
            "awk",
            '$4 == "online" { print $1, $2; found = 1; exit } '
            "NR == 1 { first_ver = $1; first_name = $2 } "
            'END { if (!found && first_ver != "") print first_ver, first_name }',
        ],
        input=sample,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert lines == ["17 main"]
