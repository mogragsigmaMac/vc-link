"""Section 2 permission matrix. Checked once in domain services."""

from enum import StrEnum

from vcl.domain.enums import EntityKind, UserRole
from vcl.domain.errors import DomainError, ErrorCode
from vcl.domain.principal import Principal


class Operation(StrEnum):
    MANAGE_PROJECTS = "manage_projects"
    MANAGE_KEYS = "manage_keys"
    VIEW_AUDIT = "view_audit"
    READ_PROJECT = "read_project"
    WRITE_PM_ARTIFACTS = "write_pm_artifacts"
    WRITE_SYSTEM_DESIGN = "write_system_design"
    WRITE_DEV_TASK = "write_dev_task"
    REGISTER_BUILD = "register_build"
    LINK_TRACE = "link_trace"
    WRITE_TEST_CASE = "write_test_case"
    UPLOAD_EVIDENCE = "upload_evidence"
    SUBMIT_TEST_RUN = "submit_test_run"
    READ_REPORTS = "read_reports"
    SUBMIT_FEEDBACK = "submit_feedback"
    TRIAGE_FEEDBACK = "triage_feedback"
    RESOLVE_PM_FEEDBACK = "resolve_pm_feedback"
    RESOLVE_DEV_FEEDBACK = "resolve_dev_feedback"
    ACK_IMPACT = "ack_impact"
    VERIFY_FEEDBACK = "verify_feedback"
    VIEW_INBOX = "view_inbox"


# ✓ cells from the Section 2 matrix. Empty cells are denied.
MATRIX: dict[Operation, frozenset[UserRole]] = {
    Operation.MANAGE_PROJECTS: frozenset({UserRole.ADMIN}),
    Operation.MANAGE_KEYS: frozenset({UserRole.ADMIN}),
    Operation.VIEW_AUDIT: frozenset({UserRole.ADMIN}),
    Operation.READ_PROJECT: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
    Operation.WRITE_PM_ARTIFACTS: frozenset({UserRole.ADMIN, UserRole.PM}),
    Operation.WRITE_SYSTEM_DESIGN: frozenset({UserRole.ADMIN, UserRole.DEV}),
    Operation.WRITE_DEV_TASK: frozenset({UserRole.ADMIN, UserRole.DEV}),
    Operation.REGISTER_BUILD: frozenset({UserRole.ADMIN, UserRole.DEV}),
    Operation.LINK_TRACE: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
    Operation.WRITE_TEST_CASE: frozenset({UserRole.ADMIN, UserRole.QA}),
    Operation.UPLOAD_EVIDENCE: frozenset({UserRole.ADMIN, UserRole.QA}),
    Operation.SUBMIT_TEST_RUN: frozenset({UserRole.ADMIN, UserRole.QA}),
    Operation.READ_REPORTS: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
    Operation.SUBMIT_FEEDBACK: frozenset({UserRole.ADMIN, UserRole.QA}),
    Operation.TRIAGE_FEEDBACK: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
    Operation.RESOLVE_PM_FEEDBACK: frozenset({UserRole.ADMIN, UserRole.PM}),
    Operation.RESOLVE_DEV_FEEDBACK: frozenset({UserRole.ADMIN, UserRole.DEV}),
    Operation.ACK_IMPACT: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
    Operation.VERIFY_FEEDBACK: frozenset({UserRole.ADMIN, UserRole.QA}),
    Operation.VIEW_INBOX: frozenset({UserRole.ADMIN, UserRole.PM, UserRole.DEV, UserRole.QA}),
}

WRITE_OPERATION_FOR_KIND: dict[EntityKind, Operation] = {
    EntityKind.RAW_REQUIREMENT: Operation.WRITE_PM_ARTIFACTS,
    EntityKind.PRD_ITEM: Operation.WRITE_PM_ARTIFACTS,
    EntityKind.UI_SPEC: Operation.WRITE_PM_ARTIFACTS,
    EntityKind.SYSTEM_DESIGN: Operation.WRITE_SYSTEM_DESIGN,
    EntityKind.DEV_TASK: Operation.WRITE_DEV_TASK,
    EntityKind.TEST_CASE: Operation.WRITE_TEST_CASE,
    EntityKind.TEST_RUN: Operation.SUBMIT_TEST_RUN,
    EntityKind.TEST_FEEDBACK: Operation.SUBMIT_FEEDBACK,
    EntityKind.EVIDENCE: Operation.UPLOAD_EVIDENCE,
    EntityKind.IMPACT_FLAG: Operation.ACK_IMPACT,
}


def role_allows(role: UserRole, operation: Operation) -> bool:
    return role in MATRIX[operation]


def require_operation(principal: Principal, operation: Operation) -> None:
    if not role_allows(principal.role, operation):
        raise DomainError(
            ErrorCode.FORBIDDEN,
            f"role {principal.role.value} cannot perform {operation.value}",
            hint="Ask an admin if this action should be allowed for your role.",
        )


def can_write_kind(principal: Principal, kind: EntityKind) -> bool:
    return role_allows(principal.role, WRITE_OPERATION_FOR_KIND[kind])


def require_write_kind(principal: Principal, kind: EntityKind) -> None:
    require_operation(principal, WRITE_OPERATION_FOR_KIND[kind])


def can_access_project(principal: Principal, project_key: str) -> bool:
    if principal.role == UserRole.ADMIN:
        return True
    return any(project.key == project_key for project in principal.projects)
