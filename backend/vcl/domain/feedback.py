"""TestFeedback classification, triage, and state machine rules."""

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter

from vcl.domain.enums import (
    EntityKind,
    FeedbackBaseline,
    FeedbackCategory,
    FeedbackStatus,
    Severity,
    UserRole,
)
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.parsing import NonEmptyStr, parse_input

Targets = Annotated[list[NonEmptyStr], Field(min_length=1)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Unclassified(_Strict):
    category: Literal[FeedbackCategory.UNCLASSIFIED]


class PrdDesign(_Strict):
    category: Literal[FeedbackCategory.PRD_DESIGN]
    targets: Targets


class CodeImpl(_Strict):
    category: Literal[FeedbackCategory.CODE_IMPL]
    targets: Targets


Routing = PrdDesign | CodeImpl
_ROUTING: TypeAdapter[Routing] = TypeAdapter(Annotated[Routing, Field(discriminator="category")])
_CLASSIFICATION: TypeAdapter[Unclassified | Routing] = TypeAdapter(
    Annotated[Unclassified | Routing, Field(discriminator="category")]
)


@dataclass(frozen=True, slots=True)
class MarkDuplicate:
    duplicate_of: str


@dataclass(frozen=True, slots=True)
class Reject:
    reason: str


Triage = MarkDuplicate | Reject | PrdDesign | CodeImpl


class FeedbackDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[NonEmptyStr, Field(max_length=300)]
    build_ref: NonEmptyStr
    baseline_ref: NonEmptyStr | None = None
    baseline: FeedbackBaseline = FeedbackBaseline.NEW
    severity: Severity
    category: FeedbackCategory = FeedbackCategory.UNCLASSIFIED
    targets: list[NonEmptyStr] = Field(default_factory=list)
    repro_steps: Annotated[
        list[NonEmptyStr],
        BeforeValidator(lambda value: [value] if isinstance(value, str) else value),
        Field(min_length=1),
    ]
    expected: NonEmptyStr
    actual: NonEmptyStr
    evidence_ids: list[NonEmptyStr] = Field(default_factory=list)
    test_case: NonEmptyStr | None = None
    test_run: NonEmptyStr | None = None
    idempotency_key: NonEmptyStr | None = Field(default=None, max_length=200)

    def classification(self) -> Unclassified | Routing:
        return parse_input(
            _CLASSIFICATION,
            _classified(self.category.value, self.targets),
            hint="prd_design and code_impl need targets; unclassified takes none until routing.",
        )


TARGET_KINDS: dict[FeedbackCategory, frozenset[EntityKind]] = {
    FeedbackCategory.PRD_DESIGN: frozenset({EntityKind.PRD_ITEM, EntityKind.UI_SPEC}),
    FeedbackCategory.CODE_IMPL: frozenset({EntityKind.SYSTEM_DESIGN, EntityKind.DEV_TASK}),
}

ROUTED_STATUS: dict[FeedbackCategory, FeedbackStatus] = {
    FeedbackCategory.PRD_DESIGN: FeedbackStatus.ROUTED_PM,
    FeedbackCategory.CODE_IMPL: FeedbackStatus.ROUTED_DEV,
}

_FIXER: dict[FeedbackCategory, UserRole] = {
    FeedbackCategory.PRD_DESIGN: UserRole.PM,
    FeedbackCategory.CODE_IMPL: UserRole.DEV,
}

# Waiting for the fixing role. A reopened item goes straight back to that role.
IN_FIX = frozenset({FeedbackStatus.ROUTED_PM, FeedbackStatus.ROUTED_DEV, FeedbackStatus.REOPENED})
TRIAGEABLE = IN_FIX | {FeedbackStatus.SUBMITTED}
OPEN = TRIAGEABLE | {FeedbackStatus.FIXED}


def handler_role(status: FeedbackStatus, category: FeedbackCategory) -> UserRole | None:
    """The role that must act next, or None once the feedback is closed."""
    if status in {FeedbackStatus.SUBMITTED, FeedbackStatus.FIXED}:
        return UserRole.QA
    if status in IN_FIX:
        return _FIXER.get(category)
    return None


def next_action(status: FeedbackStatus) -> str | None:
    if status == FeedbackStatus.SUBMITTED:
        return "route"
    if status in IN_FIX:
        return "resolve"
    if status == FeedbackStatus.FIXED:
        return "verify"
    return None


def require_status(
    status: FeedbackStatus,
    allowed: frozenset[FeedbackStatus],
    *,
    code: str,
    action: str,
) -> None:
    if status in allowed:
        return
    names = ", ".join(sorted(item.value for item in allowed))
    raise DomainError(
        ErrorCode.INVALID_STATE,
        f"cannot {action} {code}: status is {status.value}",
        hint=f"{action} needs status {names}.",
        details={"status": status.value},
    )


def parse_routing(category: str | None, targets: list[str] | None) -> Routing:
    return parse_input(
        _ROUTING,
        {"category": category, "targets": targets or []},
        hint=(
            "Pass category prd_design with PRD or UI spec targets, "
            "or code_impl with design or task targets."
        ),
    )


def parse_triage(
    *,
    duplicate_of: str | None = None,
    reason: str | None = None,
    category: str | None = None,
    targets: list[str] | None = None,
) -> Triage:
    """Accept exactly one of the three triage decisions."""
    chosen = [value for value in (duplicate_of, reason, category) if value is not None]
    if len(chosen) != 1 or (targets and category is None):
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "triage needs exactly one decision: duplicate_of, reason, or category with targets",
            hint=(
                "Example: vcl feedback triage FB-015 --duplicate-of FB-014, or "
                'vcl feedback triage FB-016 --reject --reason "cannot reproduce"'
            ),
        )
    if category is not None:
        return parse_routing(category, targets)
    if not chosen[0].strip():
        field = "duplicate_of" if duplicate_of is not None else "reason"
        raise DomainError(ErrorCode.VALIDATION_ERROR, f"{field} cannot be empty")
    if duplicate_of is not None:
        return MarkDuplicate(duplicate_of=duplicate_of.strip())
    return Reject(reason=chosen[0].strip())


def _classified(category: str, targets: list[str]) -> dict[str, Any]:
    # Unclassified has no targets field, so passing any there is reported as an error.
    if category == FeedbackCategory.UNCLASSIFIED and not targets:
        return {"category": category}
    return {"category": category, "targets": targets}
