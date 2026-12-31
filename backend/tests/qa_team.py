"""Drive the QA loop over HTTP as each role, for the Phase 2 tests."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session
from tests.helpers import auth_header, bootstrap_team, client


class QaTeam:
    """Every method takes the acting role first, and returns the JSON body of a 200 response."""

    def __init__(self, session: Session) -> None:
        self.keys: dict[str, str] = bootstrap_team(session)["keys"]
        self.http = client()

    def request(self, role: str, method: str, path: str, **kwargs: Any) -> Any:
        return self.http.request(
            method, f"/api/v1{path}", headers=auth_header(self.keys[role]), **kwargs
        )

    def get(self, role: str, path: str, /, **params: Any) -> dict[str, Any]:
        response = self.request(role, "GET", path, params={"project": "VCL", **params})
        assert response.status_code == 200, response.text
        return dict(response.json())

    def post(self, role: str, path: str, /, **body: Any) -> dict[str, Any]:
        response = self.request(role, "POST", path, json={"project": "VCL", **body})
        assert response.status_code == 200, response.text
        return dict(response.json())

    def refuse(self, role: str, path: str, code: str, /, **body: Any) -> dict[str, Any]:
        """Expect this POST to fail with the given error code."""
        response = self.request(role, "POST", path, json={"project": "VCL", **body})
        assert response.status_code >= 400, response.text
        error = dict(response.json()["error"])
        assert error["code"] == code, error
        return error

    def evidence(self, content: bytes = b"log line\n", name: str = "run.log") -> str:
        response = self.request(
            "qa", "POST", "/evidence", data={"project": "VCL"}, files={"file": (name, content)}
        )
        assert response.status_code == 200, response.text
        return str(response.json()["code"])

    def build(self, ref: str, *, baseline: bool = False) -> str:
        self.post("dev", "/builds", build_ref=ref, baseline=baseline)
        return ref

    def prd(self, title: str = "Revoke behavior", status: str = "ready") -> str:
        return str(self.post("pm", "/prd-items", title=title, body_md="v1", status=status)["code"])

    def design(self, title: str = "Auth module") -> str:
        return str(self.post("dev", "/system-designs", title=title)["code"])

    def task(self, title: str = "Build revoke", assignee: str | None = "Dev Dan") -> str:
        return str(self.post("dev", "/tasks", title=title, assignee=assignee)["code"])

    def case(self, title: str = "Revoke ends sessions") -> str:
        return str(self.post("qa", "/test-cases", title=title)["code"])

    def link(self, source: str, target: str, rel: str) -> None:
        self.post("admin", "/trace/link", **{"from": source, "to": target, "rel": rel})

    def chain(self) -> dict[str, str]:
        """PRD -> design -> task, with a test case verifying the PRD."""
        codes = {
            "prd": self.prd(),
            "design": self.design(),
            "task": self.task(),
            "case": self.case(),
        }
        self.link(codes["prd"], codes["design"], "specifies")
        self.link(codes["task"], codes["design"], "implements")
        self.link(codes["case"], codes["prd"], "verifies")
        return codes

    def feedback(self, **overrides: Any) -> dict[str, Any]:
        self.build("git:1")
        fields: dict[str, Any] = {
            "title": "Saves after revoke",
            "build_ref": "git:1",
            "severity": "high",
            "repro_steps": ["Log in", "Revoke the key", "Save"],
            "expected": "The save is refused",
            "actual": "The save succeeds",
        }
        fields |= overrides
        fields.setdefault("evidence_ids", [self.evidence()])
        return self.post("qa", "/feedback", **fields)

    def detail(self, ref: str) -> dict[str, Any]:
        return self.get("qa", "/feedback/detail", ref=ref)

    def artifact(self, ref: str) -> dict[str, Any]:
        return self.get("qa", "/artifacts", ref=ref)

    def set_status(self, role: str, path: str, ref: str, status: str) -> dict[str, Any]:
        version = self.artifact(ref)["version"]
        return self.post(role, path, ref=ref, expected_version=version, status=status)

    def finish_task(self, ref: str, status: str = "done") -> None:
        self.set_status("dev", "/tasks", ref, status)

    def revise_prd(self, ref: str, status: str = "ready") -> None:
        self.set_status("pm", "/prd-items", ref, status)

    def ack(self, role: str, ref: str, reason: str = "no change needed") -> dict[str, Any]:
        return self.post(
            role, "/impact-flags/ack", ref=ref, resolution="no_code_change", reason=reason
        )

    def open_flags(self, source: str) -> dict[str, str]:
        """Unacknowledged flags from one source, as flagged entity code -> flag code."""
        flags = self.get("qa", "/impact-flags")["impact_flags"]
        return {
            flag["entity"]["code"]: flag["code"]
            for flag in flags
            if flag["source"]["code"] == source
        }

    def verify(self, ref: str, result: str, build_ref: str = "git:2") -> dict[str, Any]:
        self.build(build_ref)
        return self.post(
            "qa",
            "/feedback/verify",
            ref=ref,
            result=result,
            build_ref=build_ref,
            evidence_ids=[self.evidence()],
        )

    def unmet(self, role: str, ref: str) -> set[tuple[str, str]]:
        error = self.refuse(role, "/feedback/resolve", "GATE_NOT_SATISFIED", ref=ref)
        assert all(item["reason"] for item in error["unmet"])
        return {(item["condition"], item["code"]) for item in error["unmet"]}
