"""Optimistic locking, revision diff, UI images, test-case passed rejection, builds."""

from __future__ import annotations

import base64

from sqlmodel import Session, select
from tests.helpers import auth_header, bootstrap_team, client

from vcl.db.models import Build
from vcl.db.models import TestCase as TestCaseRow


def test_version_conflict_and_revision_diff(session: Session) -> None:
    team = bootstrap_team(session)
    pm = auth_header(team["keys"]["pm"])
    with client() as http:
        created = http.post(
            "/api/v1/prd-items",
            headers=pm,
            json={"project": "VCL", "title": "Login page", "body_md": "version one"},
        )
        assert created.status_code == 200, created.text
        code = created.json()["code"]
        conflict = http.post(
            "/api/v1/prd-items",
            headers=pm,
            json={
                "project": "VCL",
                "ref": code,
                "expected_version": 9,
                "body_md": "nope",
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "VERSION_CONFLICT"
        assert conflict.json()["error"]["current_version"] == 1

        updated = http.post(
            "/api/v1/prd-items",
            headers=pm,
            json={
                "project": "VCL",
                "ref": code,
                "expected_version": 1,
                "body_md": "version two",
                "change_note": "clarify login",
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["version"] == 2
        diff = http.get(
            "/api/v1/revisions/diff",
            headers=pm,
            params={
                "project": "VCL",
                "ref": code,
                "from_version": 1,
                "to_version": 2,
            },
        )
        assert diff.status_code == 200, diff.text
        body = diff.json()
        assert "version one" in body["diff"]
        assert "version two" in body["diff"]
        assert body["change_note"] == "clarify login"


def test_ui_spec_image_upload_and_mcp_limit(session: Session) -> None:
    team = bootstrap_team(session)
    pm = auth_header(team["keys"]["pm"])
    with client() as http:
        prd = http.post(
            "/api/v1/prd-items",
            headers=pm,
            json={"project": "VCL", "title": "Login page"},
        )
        spec = http.post(
            "/api/v1/ui-specs",
            headers=pm,
            json={
                "project": "VCL",
                "prd": prd.json()["code"],
                "title": "Login UI",
                "body_md": "layout",
            },
        )
        assert spec.status_code == 200, spec.text
        uploaded = http.post(
            "/api/v1/ui-specs/images",
            headers=pm,
            data={"project": "VCL", "ref": spec.json()["code"], "caption": "mock"},
            files={"file": ("mockup.png", b"png-bytes", "image/png")},
        )
        assert uploaded.status_code == 200, uploaded.text
        assert uploaded.json()["sha256"]
        fetched = http.get(
            "/api/v1/ui-specs",
            headers=pm,
            params={"project": "VCL", "ref": prd.json()["code"]},
        )
        assert fetched.status_code == 200, fetched.text
        assert fetched.json()["images"]

        too_big = base64.b64encode(b"x" * (2 * 1024 * 1024 + 1)).decode("ascii")
        rejected = http.post(
            "/api/v1/ui-specs/images/mcp",
            headers=pm,
            json={
                "project": "VCL",
                "ref": spec.json()["code"],
                "content_base64": too_big,
                "filename": "big.png",
            },
        )
        assert rejected.status_code == 413, rejected.text
        assert rejected.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
        assert "CLI" in (rejected.json()["error"]["hint"] or "")


def test_testcase_direct_passed_is_rejected(session: Session) -> None:
    team = bootstrap_team(session)
    qa = auth_header(team["keys"]["qa"])
    with client() as http:
        created = http.post(
            "/api/v1/test-cases",
            headers=qa,
            json={"project": "VCL", "title": "Login works", "last_result": "passed"},
        )
        assert created.status_code == 409
        assert created.json()["error"]["code"] == "INVALID_STATE"
        ok = http.post(
            "/api/v1/test-cases",
            headers=qa,
            json={"project": "VCL", "title": "Login works"},
        )
        assert ok.status_code == 200, ok.text
        updated = http.post(
            "/api/v1/test-cases",
            headers=qa,
            json={
                "project": "VCL",
                "ref": ok.json()["code"],
                "expected_version": 1,
                "last_result": "passed",
            },
        )
        assert updated.status_code == 409
    session.expire_all()
    rows = session.exec(select(TestCaseRow)).all()
    assert all(row.last_result != "passed" for row in rows)


def test_build_idempotent_register_and_single_baseline(session: Session) -> None:
    team = bootstrap_team(session)
    dev = auth_header(team["keys"]["dev"])
    with client() as http:
        first = http.post(
            "/api/v1/builds",
            headers=dev,
            json={"project": "VCL", "build_ref": "git:aaa", "baseline": True},
        )
        assert first.status_code == 200, first.text
        again = http.post(
            "/api/v1/builds",
            headers=dev,
            json={"project": "VCL", "build_ref": "git:aaa"},
        )
        assert again.status_code == 200
        assert again.json()["id"] == first.json()["id"]
        assert again.json()["created"] is False
        second = http.post(
            "/api/v1/builds",
            headers=dev,
            json={"project": "VCL", "build_ref": "git:bbb", "baseline": True},
        )
        assert second.status_code == 200, second.text
        listed = http.get("/api/v1/builds", headers=dev, params={"project": "VCL"})
        baselines = [item for item in listed.json()["builds"] if item["is_baseline"]]
        assert len(baselines) == 1
        assert baselines[0]["build_ref"] == "git:bbb"
    session.expire_all()
    rows = session.exec(select(Build).where(Build.is_baseline.is_(True))).all()  # type: ignore[attr-defined]
    assert len(rows) == 1
