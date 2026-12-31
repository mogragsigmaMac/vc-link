"""Traceability entity metadata: owning role, code prefix, and status sets."""

from dataclasses import dataclass

from vcl.domain.enums import (
    DevTaskStatus,
    EntityKind,
    PrdItemStatus,
    RawRequirementStatus,
    SystemDesignStatus,
    TestCaseStatus,
    UiSpecStatus,
    UserRole,
)


@dataclass(frozen=True, slots=True)
class ArtifactSpec:
    kind: EntityKind
    prefix: str
    owner: UserRole
    statuses: frozenset[str]
    default_status: str
    table: str


ARTIFACTS: dict[EntityKind, ArtifactSpec] = {
    EntityKind.RAW_REQUIREMENT: ArtifactSpec(
        kind=EntityKind.RAW_REQUIREMENT,
        prefix="REQ",
        owner=UserRole.PM,
        statuses=frozenset(item.value for item in RawRequirementStatus),
        default_status=RawRequirementStatus.CAPTURED.value,
        table="raw_requirements",
    ),
    EntityKind.PRD_ITEM: ArtifactSpec(
        kind=EntityKind.PRD_ITEM,
        prefix="PRD",
        owner=UserRole.PM,
        statuses=frozenset(item.value for item in PrdItemStatus),
        default_status=PrdItemStatus.DRAFT.value,
        table="prd_items",
    ),
    EntityKind.UI_SPEC: ArtifactSpec(
        kind=EntityKind.UI_SPEC,
        prefix="UIS",
        owner=UserRole.PM,
        statuses=frozenset(item.value for item in UiSpecStatus),
        default_status=UiSpecStatus.DRAFT.value,
        table="ui_specs",
    ),
    EntityKind.SYSTEM_DESIGN: ArtifactSpec(
        kind=EntityKind.SYSTEM_DESIGN,
        prefix="DES",
        owner=UserRole.DEV,
        statuses=frozenset(item.value for item in SystemDesignStatus),
        default_status=SystemDesignStatus.DRAFT.value,
        table="system_designs",
    ),
    EntityKind.DEV_TASK: ArtifactSpec(
        kind=EntityKind.DEV_TASK,
        prefix="TASK",
        owner=UserRole.DEV,
        statuses=frozenset(item.value for item in DevTaskStatus),
        default_status=DevTaskStatus.TODO.value,
        table="dev_tasks",
    ),
    EntityKind.TEST_CASE: ArtifactSpec(
        kind=EntityKind.TEST_CASE,
        prefix="TC",
        owner=UserRole.QA,
        statuses=frozenset(item.value for item in TestCaseStatus),
        default_status=TestCaseStatus.DRAFT.value,
        table="test_cases",
    ),
}

# Every project-scoped record has a code; only ARTIFACTS carry Markdown revisions.
CODE_PREFIXES: dict[EntityKind, str] = {
    **{kind: spec.prefix for kind, spec in ARTIFACTS.items()},
    EntityKind.TEST_RUN: "RUN",
    EntityKind.TEST_FEEDBACK: "FB",
    EntityKind.EVIDENCE: "EV",
    EntityKind.IMPACT_FLAG: "IMP",
}

KIND_ALIASES: dict[str, EntityKind] = {
    "raw_requirement": EntityKind.RAW_REQUIREMENT,
    "requirement": EntityKind.RAW_REQUIREMENT,
    "req": EntityKind.RAW_REQUIREMENT,
    "prd_item": EntityKind.PRD_ITEM,
    "prd": EntityKind.PRD_ITEM,
    "ui_spec": EntityKind.UI_SPEC,
    "uis": EntityKind.UI_SPEC,
    "system_design": EntityKind.SYSTEM_DESIGN,
    "design": EntityKind.SYSTEM_DESIGN,
    "des": EntityKind.SYSTEM_DESIGN,
    "dev_task": EntityKind.DEV_TASK,
    "task": EntityKind.DEV_TASK,
    "test_case": EntityKind.TEST_CASE,
    "tc": EntityKind.TEST_CASE,
    "test_run": EntityKind.TEST_RUN,
    "run": EntityKind.TEST_RUN,
    "test_feedback": EntityKind.TEST_FEEDBACK,
    "feedback": EntityKind.TEST_FEEDBACK,
    "fb": EntityKind.TEST_FEEDBACK,
    "evidence": EntityKind.EVIDENCE,
    "ev": EntityKind.EVIDENCE,
    "impact_flag": EntityKind.IMPACT_FLAG,
    "impact": EntityKind.IMPACT_FLAG,
    "imp": EntityKind.IMPACT_FLAG,
}


def parse_entity_kind(raw: str | None) -> EntityKind | None:
    if raw is None:
        return None
    cleaned = raw.strip().lower().replace("-", "_")
    if not cleaned:
        return None
    kind = KIND_ALIASES.get(cleaned)
    if kind is None:
        raise ValueError(cleaned)
    return kind


def format_code(kind: EntityKind, sequence: int) -> str:
    return f"{CODE_PREFIXES[kind]}-{sequence:03d}"


def owner_role(kind: EntityKind) -> UserRole:
    return ARTIFACTS[kind].owner
