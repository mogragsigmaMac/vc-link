"""Shared fixtures: real PostgreSQL, migrated schema, isolated tables."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlmodel import Session

from vcl.db.session import get_engine, reset_engine
from vcl.db.settings import get_settings

TABLES = (
    "audit_events",
    "web_sessions",
    "api_keys",
    "project_members",
    "users",
    "projects",
)


def pytest_configure() -> None:
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl",
    )
    get_settings.cache_clear()
    reset_engine()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    from alembic import command
    from alembic.config import Config

    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables(migrated_database: None) -> Iterator[None]:
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
    yield
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def session() -> Iterator[Session]:
    db = Session(get_engine())
    try:
        yield db
        db.commit()
    finally:
        db.close()
