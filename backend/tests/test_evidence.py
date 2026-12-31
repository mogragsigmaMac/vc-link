"""Evidence upload, storage, download, and single ownership."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from tests.mcp_client import mcp_client, mcp_error
from tests.qa_team import QaTeam

from vcl.db.models import Evidence, TestFeedback, TestRun

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
MB = 1024 * 1024


def test_upload_stores_the_file_and_every_role_can_download_it(
    qa_team: QaTeam, data_dir: Path
) -> None:
    content = b"line one\nline two\n"
    response = qa_team.request(
        "qa",
        "POST",
        "/evidence",
        data={"project": "VCL"},
        files={"file": ("../../etc/run.log", content)},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == body["evidence_id"] == "EV-001"
    assert body["kind"] == "log"
    assert body["size"] == len(content)
    assert body["sha256"] == hashlib.sha256(content).hexdigest()
    assert body["owner"] is None

    stored = [path for path in data_dir.rglob("*") if path.is_file()]
    assert [path.name.endswith("_run.log") for path in stored] == [True]
    assert stored[0].read_bytes() == content

    for role in ("admin", "pm", "dev", "qa"):
        download = qa_team.request(
            role, "GET", "/evidence/content", params={"project": "VCL", "ref": "EV-001"}
        )
        assert download.content == content
        assert "attachment" in download.headers["content-disposition"]
        assert download.headers["x-content-type-options"] == "nosniff"
        assert qa_team.get(role, "/evidence", ref="ev-001")["filename"] == "run.log"

    outsider = qa_team.request(
        "other_pm", "GET", "/evidence/content", params={"project": "VCL", "ref": "EV-001"}
    )
    assert outsider.status_code == 403


@pytest.mark.parametrize(
    ("name", "kind"),
    [("a.png", "screenshot"), ("a.mp4", "recording"), ("a.log", "log"), ("a.txt", "output")],
)
def test_kind_is_inferred_from_the_filename(qa_team: QaTeam, name: str, kind: str) -> None:
    code = qa_team.evidence(name=name)
    assert qa_team.get("qa", "/evidence", ref=code)["kind"] == kind


@pytest.mark.parametrize(
    ("role", "data", "content", "code"),
    [
        ("pm", {}, b"x", "FORBIDDEN"),
        ("dev", {}, b"x", "FORBIDDEN"),
        ("qa", {}, b"", "VALIDATION_ERROR"),
        ("qa", {"kind": "video"}, b"x", "VALIDATION_ERROR"),
        ("qa", {"project": "OTHER"}, b"x", "FORBIDDEN"),
    ],
)
def test_refused_upload_leaves_no_file(
    qa_team: QaTeam, data_dir: Path, role: str, data: dict[str, str], content: bytes, code: str
) -> None:
    response = qa_team.request(
        role,
        "POST",
        "/evidence",
        data={"project": "VCL", **data},
        files={"file": ("a.log", content)},
    )
    assert response.json()["error"]["code"] == code
    assert not [path for path in data_dir.rglob("*") if path.is_file()]


def test_evidence_has_one_owner(qa_team: QaTeam) -> None:
    qa_team.build("git:1")
    case = qa_team.case()
    shared = qa_team.evidence()
    run = {"build_ref": "git:1", "results": [{"test_case": case, "result": "passed"}]}
    qa_team.post("qa", "/test-runs", evidence_ids=[shared], **run)
    assert qa_team.get("qa", "/evidence", ref=shared)["owner"] == {
        "kind": "test_run",
        "code": "RUN-001",
    }
    error = qa_team.refuse("qa", "/test-runs", "CONFLICT", evidence_ids=[shared], **run)
    assert "RUN-001" in error["message"]
    assert "Upload the file again" in error["hint"]

    twice = qa_team.evidence()
    qa_team.refuse(
        "qa",
        "/test-runs",
        "CONFLICT",
        build_ref="git:1",
        evidence_ids=[twice],
        results=[{"test_case": case, "result": "failed", "evidence_ids": [twice]}],
    )
    assert qa_team.get("qa", "/evidence", ref=twice)["owner"] is None


def test_database_rejects_two_owners(qa_team: QaTeam, session: Session) -> None:
    qa_team.build("git:1")
    qa_team.post(
        "qa",
        "/test-runs",
        build_ref="git:1",
        evidence_ids=[qa_team.evidence()],
        results=[{"test_case": qa_team.case(), "result": "passed"}],
    )
    qa_team.feedback()
    row = session.exec(select(Evidence).where(Evidence.code == "EV-001")).one()
    assert row.test_run_id == session.exec(select(TestRun.id)).one()
    row.feedback_id = session.exec(select(TestFeedback.id)).one()
    session.add(row)
    with pytest.raises(IntegrityError, match="ck_evidences_single_owner"):
        session.flush()
    session.rollback()


@pytest.mark.asyncio
async def test_mcp_accepts_text_and_small_images_only(qa_team: QaTeam) -> None:
    async with mcp_client(qa_team.keys["qa"], qa_team.keys["pm"]) as (qa, pm):
        log = await qa.call_tool(
            "upload_evidence", {"project": "VCL", "filename": "run.log", "text": "a" * 2 * MB}
        )
        assert log.data["code"] == "EV-001"
        assert log.data["size"] == 2 * MB
        image = await qa.call_tool(
            "upload_evidence",
            {
                "project": "VCL",
                "filename": "shot.png",
                "content_base64": base64.encodebytes(PNG).decode(),
            },
        )
        assert image.data["kind"] == "screenshot"

        too_large = await mcp_error(
            qa, "upload_evidence", project="VCL", filename="big.log", text="a" * (2 * MB + 1)
        )
        assert too_large["code"] == "PAYLOAD_TOO_LARGE"
        assert "vcl evidence upload --project VCL --file big.log" in too_large["hint"]

        binary = base64.b64encode(b"\x00\x01\x02\xff").decode()
        for arguments in (
            {"content_base64": binary},
            {"content_base64": "not base64!"},
            {"text": "a", "content_base64": binary},
            {},
        ):
            error = await mcp_error(
                qa, "upload_evidence", project="VCL", filename="a.bin", **arguments
            )
            assert error["code"] == "VALIDATION_ERROR"
        denied = await mcp_error(pm, "upload_evidence", project="VCL", filename="a", text="a")
        assert denied["code"] == "FORBIDDEN"

        first = await pm.call_tool("get_evidence", {"project": "VCL", "ref": "EV-001"})
        assert first.structured_content["text"] == "a" * 20_000
        assert first.structured_content["next_offset"] == 20_000
        last = await pm.call_tool(
            "get_evidence", {"project": "VCL", "ref": "EV-001", "offset": 2 * MB - 5}
        )
        assert last.structured_content["text"] == "aaaaa"
        assert last.structured_content["next_offset"] is None
        shot = await pm.call_tool("get_evidence", {"project": "VCL", "ref": "EV-002"})
        assert [block.type for block in shot.content] == ["text", "image"]
        assert base64.b64decode(shot.content[1].data) == PNG
