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
