"""Pure TraceLink rules: which ends a rel allows, and which end is downstream."""

from vcl.domain.artifacts import ARTIFACTS
from vcl.domain.enums import EntityKind, TraceRel
from vcl.domain.errors import DomainError, ErrorCode

_ARTIFACT_KINDS = frozenset(ARTIFACTS)

_FEEDBACK_RELS: dict[TraceRel, frozenset[EntityKind]] = {
    TraceRel.REPORTS: frozenset({EntityKind.TEST_RUN, EntityKind.TEST_CASE}),
    TraceRel.ADDRESSES: frozenset({EntityKind.DEV_TASK}),
}

# Section 3 main chain, upstream first.
_CHAIN_ORDER = (
    EntityKind.RAW_REQUIREMENT,
    EntityKind.PRD_ITEM,
    EntityKind.UI_SPEC,
    EntityKind.SYSTEM_DESIGN,
    EntityKind.DEV_TASK,
    EntityKind.TEST_CASE,
)

# Downstream kinds that a PRD or UI spec change can invalidate.
IMPACTED_KINDS = frozenset({EntityKind.SYSTEM_DESIGN, EntityKind.DEV_TASK, EntityKind.TEST_CASE})


def require_valid_ends(rel: TraceRel, from_kind: EntityKind, to_kind: EntityKind) -> None:
    sources = _FEEDBACK_RELS.get(rel)
    if sources is not None:
        if from_kind in sources and to_kind == EntityKind.TEST_FEEDBACK:
            return
        allowed = " or ".join(sorted(kind.value for kind in sources))
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f"{rel.value} cannot link {from_kind.value} to {to_kind.value}",
            hint=f"{rel.value} links {allowed} to test_feedback.",
        )
    if from_kind not in _ARTIFACT_KINDS or to_kind not in _ARTIFACT_KINDS:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            f"{rel.value} cannot link {from_kind.value} to {to_kind.value}",
            hint="Use reports or addresses to link something to test feedback.",
        )


def points_downstream(from_kind: EntityKind, to_kind: EntityKind) -> bool:
    """Whether a stored edge runs upstream to downstream.

    `TASK implements DES` and `DES implements TASK` are both accepted when linking, so the
    chain order decides the direction. Reading only from -> to would let a reversed link hide
    a downstream item from the landing gate.
    """
    return chain_position(from_kind) <= chain_position(to_kind)


def chain_position(kind: EntityKind) -> int:
    """How far downstream a kind sits on the main chain, starting at 0 for raw requirements."""
    return _CHAIN_ORDER.index(kind)
