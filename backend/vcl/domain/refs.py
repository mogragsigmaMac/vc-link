"""Pure ref matching rules. Database lookup lives in services.refs."""

from dataclasses import dataclass
from datetime import datetime

from vcl.domain.enums import EntityKind, RefIntent, RefMatch
from vcl.domain.errors import DomainError, ErrorCode


@dataclass(frozen=True, slots=True)
class RefCandidate:
    kind: EntityKind
    entity_id: str
    code: str
    title: str
    status: str
    updated_at: datetime
    project_id: str
    project_key: str

    def as_public(self) -> dict[str, str]:
        return {
            "kind": self.kind.value,
            "code": self.code,
            "title": self.title,
            "status": self.status,
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class ResolvedRef:
    candidate: RefCandidate
    query: str
    match: RefMatch

    def metadata(self) -> dict[str, str]:
        return {
            "ref": self.query,
            "code": self.candidate.code,
            "title": self.candidate.title,
            "match": self.match.value,
            "kind": self.candidate.kind.value,
        }


def normalize_query(raw: str) -> str:
    return raw.strip()


def decide_match(
    query: str,
    *,
    intent: RefIntent,
    code_hits: list[RefCandidate],
    title_hits: list[RefCandidate],
    substring_hits: list[RefCandidate],
) -> ResolvedRef:
    cleaned = normalize_query(query)
    if not cleaned:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            "ref is required",
            hint="Pass a code such as PRD-007 or a title.",
        )

    if len(code_hits) == 1:
        return ResolvedRef(candidate=code_hits[0], query=cleaned, match=RefMatch.CODE)
    if len(code_hits) > 1:
        raise _ambiguous(cleaned, code_hits)

    if len(title_hits) == 1:
        return ResolvedRef(candidate=title_hits[0], query=cleaned, match=RefMatch.TITLE)
    if len(title_hits) > 1:
        raise _ambiguous(cleaned, title_hits)

    if not substring_hits:
        raise DomainError(
            ErrorCode.NOT_FOUND,
            f'no item matches "{cleaned}"',
            hint="Retry with a project code such as PRD-007.",
            details={"ref": cleaned},
        )

    if intent == RefIntent.WRITE or len(substring_hits) > 1:
        raise _ambiguous(cleaned, substring_hits)

    return ResolvedRef(candidate=substring_hits[0], query=cleaned, match=RefMatch.SUBSTRING)


def _ambiguous(query: str, hits: list[RefCandidate]) -> DomainError:
    ordered = sorted(hits, key=lambda item: item.updated_at, reverse=True)[:5]
    count = len(hits)
    return DomainError(
        ErrorCode.AMBIGUOUS_REF,
        f'"{query}" matched {count} items; retry with a code',
        hint="Retry with a canonical code such as PRD-007.",
        details={
            "ref": query,
            "candidates": [item.as_public() for item in ordered],
        },
    )


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
