"""Full 4-role RBAC matrix, cross-project isolation, and TraceLink write rule."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session
from tests.helpers import auth_header, bootstrap_team, client

from vcl.domain.enums import UserRole
from vcl.domain.rbac import MATRIX, Operation, role_allows

ROLES = (UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA)


@pytest.mark.parametrize("operation", list(Operation))
@pytest.mark.parametrize("role", ROLES)
def test_permission_matrix_cell(role: UserRole, operation: Operation) -> None:
    expected = role in MATRIX[operation]
    assert role_allows(role, operation) is expected


def test_matrix_covers_every_role_and_operation() -> None:
    assert set(MATRIX) == set(Operation)
    for allowed in MATRIX.values():
        assert allowed <= set(ROLES)


def _seed_chain(http: TestClient, keys: dict[str, str]) -> dict[str, str]:
    pm = auth_header(keys["pm"])
    dev = auth_header(keys["dev"])
    qa = auth_header(keys["qa"])
    req = http.post(
        "/api/v1/requirements",
        headers=pm,
        json={"project": "VCL", "title": "Need login", "body_md": "raw"},
    )
    assert req.status_code == 200, req.text
    prd = http.post(
        "/api/v1/prd-items",
        headers=pm,
        json={"project": "VCL", "title": "Login page", "body_md": "prd"},
    )
    assert prd.status_code == 200, prd.text
    design = http.post(
        "/api/v1/system-designs",
        headers=dev,
        json={"project": "VCL", "title": "Auth module", "design_kind": "module"},
    )
    assert design.status_code == 200, design.text
    task = http.post(
        "/api/v1/tasks",
        headers=dev,
        json={"project": "VCL", "title": "Build login", "assignee": "Dev Dan"},
    )
    assert task.status_code == 200, task.text
    case = http.post(
        "/api/v1/test-cases",
        headers=qa,
        json={"project": "VCL", "title": "Login works"},
    )
    assert case.status_code == 200, case.text
    return {
        "req": req.json()["code"],
        "prd": prd.json()["code"],
        "design": design.json()["code"],
        "task": task.json()["code"],
        "case": case.json()["code"],
    }


def test_non_admin_cannot_manage_projects_or_keys(session: Session) -> None:
    team = bootstrap_team(session)
    with client() as http:
        for role in ("pm", "dev", "qa"):
            created = http.post(
                "/api/v1/admin/projects",
                headers=auth_header(team["keys"][role]),
                json={"key": "NOPE", "name": "Nope"},
            )
            assert created.status_code == 403
            issued = http.post(
                "/api/v1/admin/keys",
                headers=auth_header(team["keys"][role]),
                json={"user": "Pat PM"},
            )
            assert issued.status_code == 403


def test_role_write_gates_and_reads(session: Session) -> None:
    team = bootstrap_team(session)
    keys = team["keys"]
    with client() as http:
        codes = _seed_chain(http, keys)
        denied = http.post(
            "/api/v1/prd-items",
            headers=auth_header(keys["dev"]),
            json={"project": "VCL", "title": "Dev cannot write PRD"},
        )
        assert denied.status_code == 403
        denied_task = http.post(
            "/api/v1/tasks",
            headers=auth_header(keys["pm"]),
            json={"project": "VCL", "title": "PM cannot write task"},
        )
        assert denied_task.status_code == 403
        denied_case = http.post(
            "/api/v1/test-cases",
            headers=auth_header(keys["dev"]),
            json={"project": "VCL", "title": "Dev cannot write case"},
        )
        assert denied_case.status_code == 403
        denied_build = http.post(
            "/api/v1/builds",
            headers=auth_header(keys["qa"]),
            json={"project": "VCL", "build_ref": "git:qa"},
        )
        assert denied_build.status_code == 403
        for role in ("admin", "pm", "dev", "qa"):
            read = http.get(
                "/api/v1/artifacts",
                headers=auth_header(keys[role]),
                params={"project": "VCL", "ref": codes["prd"]},
            )
            assert read.status_code == 200, read.text
            inbox = http.get("/api/v1/inbox", headers=auth_header(keys[role]))
            assert inbox.status_code == 200


def test_cross_project_isolation(session: Session) -> None:
    team = bootstrap_team(session)
    with client() as http:
        created = http.post(
            "/api/v1/prd-items",
            headers=auth_header(team["keys"]["other_pm"]),
            json={"project": "OTHER", "title": "Secret PRD"},
        )
        assert created.status_code == 200, created.text
        leaked = http.get(
            "/api/v1/artifacts",
            headers=auth_header(team["keys"]["pm"]),
            params={"project": "OTHER", "ref": created.json()["code"]},
        )
        assert leaked.status_code == 403
        listed = http.get("/api/v1/projects", headers=auth_header(team["keys"]["pm"]))
        keys = {item["key"] for item in listed.json()["projects"]}
        assert keys == {"VCL"}
        admin_listed = http.get("/api/v1/projects", headers=auth_header(team["keys"]["admin"]))
        admin_keys = {item["key"] for item in admin_listed.json()["projects"]}
        assert {"VCL", "OTHER"} <= admin_keys


def test_tracelink_requires_write_on_at_least_one_end(session: Session) -> None:
    team = bootstrap_team(session)
    keys = team["keys"]
    with client() as http:
        codes = _seed_chain(http, keys)
        qa_ok = http.post(
            "/api/v1/trace/link",
            headers=auth_header(keys["qa"]),
            json={
                "project": "VCL",
                "from": codes["prd"],
                "to": codes["case"],
                "rel": "verifies",
            },
        )
        assert qa_ok.status_code == 200, qa_ok.text
        qa_denied = http.post(
            "/api/v1/trace/link",
            headers=auth_header(keys["qa"]),
            json={
                "project": "VCL",
                "from": codes["prd"],
                "to": codes["design"],
                "rel": "specifies",
            },
        )
        assert qa_denied.status_code == 403
        pm_denied_body = http.post(
            "/api/v1/system-designs",
            headers=auth_header(keys["pm"]),
            json={"project": "VCL", "ref": codes["design"], "expected_version": 1, "title": "Nope"},
        )
        assert pm_denied_body.status_code == 403
