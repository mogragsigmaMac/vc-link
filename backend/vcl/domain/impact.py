"""ImpactFlag acknowledgement: a reason, or the tasks that carry the change."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from vcl.domain.enums import ImpactResolution
from vcl.domain.parsing import NonEmptyStr, parse_input


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NoCodeChange(_Strict):
    resolution: Literal[ImpactResolution.NO_CODE_CHANGE]
    reason: NonEmptyStr


class LinkedTasks(_Strict):
    resolution: Literal[ImpactResolution.LINKED_TASKS]
    task_refs: Annotated[list[NonEmptyStr], Field(min_length=1)]
    reason: NonEmptyStr | None = None


Acknowledgement = NoCodeChange | LinkedTasks
_ACK: TypeAdapter[Acknowledgement] = TypeAdapter(
    Annotated[Acknowledgement, Field(discriminator="resolution")]
)


def parse_acknowledgement(
    resolution: str | None,
    *,
    reason: str | None = None,
    task_refs: list[str] | None = None,
) -> Acknowledgement:
    data: dict[str, Any] = {"resolution": (resolution or "").strip().replace("-", "_")}
    if reason is not None:
        data["reason"] = reason
    if task_refs:
        data["task_refs"] = task_refs
    return parse_input(
        _ACK,
        data,
        hint=(
            "Use resolution no_code_change with a reason, or linked_tasks with task_refs. "
            "Example: vcl impact ack IMP-009 --resolution linked-tasks --task TASK-030"
        ),
    )
