"""HTTP response models. These feed the OpenAPI contract."""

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


class ErrorResponse(BaseModel):
    error: ErrorBody = Field(...)
