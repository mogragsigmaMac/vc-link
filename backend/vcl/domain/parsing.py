"""Turn untrusted input into domain types, reporting failures as DomainError."""

from collections.abc import Sequence
from typing import Annotated, Any

from pydantic import StringConstraints, TypeAdapter, ValidationError

from vcl.domain.errors import DomainError, ErrorCode

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def describe_errors(errors: Sequence[Any]) -> str:
    """One line per bad field: `results.0.result: Input should be ...`."""
    parts = []
    for item in errors:
        # FastAPI prefixes the location with where the value came from.
        path = [str(part) for part in item["loc"] if part not in {"body", "query", "path"}]
        parts.append(f"{'.'.join(path)}: {item['msg']}" if path else str(item["msg"]))
    return "; ".join(parts)


def parse_input[T](adapter: TypeAdapter[T], data: object, *, hint: str) -> T:
    try:
        return adapter.validate_python(data)
    except ValidationError as exc:
        raise DomainError(
            ErrorCode.VALIDATION_ERROR,
            describe_errors(exc.errors(include_url=False)),
            hint=hint,
        ) from exc
