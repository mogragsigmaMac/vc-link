"""Domain and services must stay independent of entry frameworks."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "vcl"
FORBIDDEN = ("fastapi", "fastmcp", "typer", "starlette")


def _imports(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_domain_and_services_do_not_import_entry_frameworks() -> None:
    for folder in ("domain", "services"):
        for path in (ROOT / folder).rglob("*.py"):
            source = _imports(path).lower()
            for name in FORBIDDEN:
                assert f"import {name}" not in source
                assert f"from {name}" not in source


def test_cli_does_not_import_database_modules() -> None:
    for path in (ROOT / "adapters" / "cli").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "vcl.db" not in source
        assert "sqlmodel" not in source
        assert "sqlalchemy" not in source
