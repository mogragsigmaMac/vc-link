"""HTTP request and response models. These feed the OpenAPI contract."""

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    database: str


class UserOut(BaseModel):
    id: str
    name: str
    role: str
    status: str


class ProjectOut(BaseModel):
    id: str
    key: str
    name: str
    status: str = "active"


class PrincipalOut(BaseModel):
    user: UserOut
    role: str
    projects: list[ProjectOut]
    key_id: str
    channel: str


class ErrorBody(BaseModel):
    code: str
    message: str
    hint: str | None = None
    current_version: int | None = None
    ref: str | None = None
    candidates: list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody = Field(...)


class LoginRequest(BaseModel):
    api_key: str


class LoginResponse(BaseModel):
    user: UserOut
    role: str
    expires_at: str


class ProjectCreateRequest(BaseModel):
    key: str
    name: str


class MemberAddRequest(BaseModel):
    project: str
    user: str
    role: str


class UserDisableRequest(BaseModel):
    user: str


class KeyIssueRequest(BaseModel):
    user: str
    label: str | None = None
    expires_days: int | None = None


class KeyRevokeRequest(BaseModel):
    prefix: str
    dry_run: bool = False


class ProjectArchiveRequest(BaseModel):
    key: str
    dry_run: bool = False


class ArtifactUpsertRequest(BaseModel):
    project: str
    title: str | None = None
    body_md: str | None = None
    ref: str | None = None
    expected_version: int | None = None
    status: str | None = None
    change_note: str | None = None
    source: str | None = None
    acceptance_md: str | None = None
    prd: str | None = None
    design_kind: str | None = None
    assignee: str | None = None
    steps_md: str | None = None
    expected_md: str | None = None
    last_result: str | None = None


class TraceLinkRequest(BaseModel):
    project: str
    from_ref: str = Field(alias="from")
    to_ref: str = Field(alias="to")
    rel: str
    from_kind: str | None = None
    to_kind: str | None = None
    dry_run: bool = False

    model_config = {"populate_by_name": True}


class BuildRegisterRequest(BaseModel):
    project: str
    build_ref: str
    env_url: str | None = None
    notes_md: str = ""
    baseline: bool = False


class ResolveRefRequest(BaseModel):
    project: str
    ref: str
    kind: str | None = None
    intent: str = "read"


class SearchRequest(BaseModel):
    project: str
    query: str = ""
    kind: str | None = None
    status: str | None = None


class McpImageUploadRequest(BaseModel):
    project: str
    ref: str
    content_base64: str
    filename: str = "image.bin"
    caption: str = ""


class RevisionDiffQuery(BaseModel):
    project: str
    ref: str
    from_version: int
    to_version: int
    kind: str | None = None
