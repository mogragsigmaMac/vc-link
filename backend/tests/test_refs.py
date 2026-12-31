"""Ref dual-matching truth table for reads and writes."""

from __future__ import annotations

from sqlmodel import Session
from tests.helpers import auth_header, bootstrap_team, client


def _create_prd(http, key: str, title: str) -> dict:
    response = http.post(
        "/api/v1/prd-items",
        headers=auth_header(key),
        json={"project": "VCL", "title": title, "body_md": title},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_ref_truth_table(session: Session) -> None:
    team = bootstrap_team(session)
    pm = team["keys"]["pm"]
    with client() as http:
        first = _create_prd(http, pm, "Key revoke page behavior")
        second = _create_prd(http, pm, "Key revoke session drop")
        unique = _create_prd(http, pm, "Unique exact title item")
        duplicate_a = _create_prd(http, pm, "Shared title")
        duplicate_b = _create_prd(http, pm, "Shared title")

        exact_code = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": first["code"].lower(), "kind": "prd", "intent": "write"},
        )
        assert exact_code.status_code == 200
        assert exact_code.json()["resolved"]["match"] == "code"

        exact_title = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": "  unique exact title item  ", "kind": "prd"},
        )
        assert exact_title.status_code == 200
        assert exact_title.json()["resolved"]["match"] == "title"
        assert exact_title.json()["resolved"]["code"] == unique["code"]

        dup_read = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": "Shared title", "kind": "prd"},
        )
        assert dup_read.status_code == 409
        assert dup_read.json()["error"]["code"] == "AMBIGUOUS_REF"
        dup_write = http.post(
            "/api/v1/prd-items",
            headers=auth_header(pm),
            json={
                "project": "VCL",
                "ref": "Shared title",
                "expected_version": 1,
                "title": "Changed",
            },
        )
        assert dup_write.status_code == 409
        assert duplicate_a["code"] != duplicate_b["code"]

        substring_read = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": "Unique exact", "kind": "prd", "intent": "read"},
        )
        assert substring_read.status_code == 200
        assert substring_read.json()["resolved"]["match"] == "substring"

        substring_write = http.post(
            "/api/v1/prd-items",
            headers=auth_header(pm),
            json={
                "project": "VCL",
                "ref": "Unique exact",
                "expected_version": 1,
                "body_md": "mutated",
            },
        )
        assert substring_write.status_code == 409
        assert substring_write.json()["error"]["code"] == "AMBIGUOUS_REF"
        unchanged = http.get(
            "/api/v1/artifacts",
            headers=auth_header(pm),
            params={"project": "VCL", "ref": unique["code"]},
        )
        assert unchanged.json()["version"] == 1
        assert unchanged.json()["body_md"] == "Unique exact title item"

        multi = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": "Key revoke", "kind": "prd"},
        )
        assert multi.status_code == 409
        error = multi.json()["error"]
        assert error["code"] == "AMBIGUOUS_REF"
        assert 1 < len(error["candidates"]) <= 5
        assert {item["code"] for item in error["candidates"]} == {first["code"], second["code"]}

        missing = http.post(
            "/api/v1/refs/resolve",
            headers=auth_header(pm),
            json={"project": "VCL", "ref": "does-not-exist", "kind": "prd"},
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "NOT_FOUND"
