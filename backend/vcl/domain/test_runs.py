"""Input shape of a TestRun submission. Evidence rules live in services.runs."""

from pydantic import BaseModel, ConfigDict, Field

from vcl.domain.enums import RunResult
from vcl.domain.parsing import NonEmptyStr


class CaseResultDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_case: NonEmptyStr
    result: RunResult
    evidence_ids: list[NonEmptyStr] = Field(default_factory=list)
    note_md: str = ""


class RunDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    build_ref: NonEmptyStr
    baseline_ref: NonEmptyStr | None = None
    summary_md: str = ""
    evidence_ids: list[NonEmptyStr] = Field(default_factory=list)
    results: list[CaseResultDraft] = Field(default_factory=list)
    idempotency_key: NonEmptyStr | None = Field(default=None, max_length=200)
