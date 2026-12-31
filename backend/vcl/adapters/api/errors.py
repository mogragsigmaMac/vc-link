"""Map domain errors onto HTTP responses."""

from fastapi import Request
from fastapi.responses import JSONResponse

from vcl.domain.errors import DomainError, ErrorCode

_STATUS = {
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.INVALID_KEY: 401,
    ErrorCode.KEY_REVOKED: 401,
    ErrorCode.KEY_EXPIRED: 401,
    ErrorCode.USER_DISABLED: 403,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFLICT: 409,
    ErrorCode.BOOTSTRAP_REFUSED: 409,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.DATABASE_UNAVAILABLE: 503,
}


def domain_error_response(error: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=_STATUS.get(error.code, 400),
        content={
            "error": {
                "code": error.code.value,
                "message": error.message,
                "hint": error.hint,
            }
        },
    )


async def domain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, DomainError):
        raise exc
    return domain_error_response(exc)
