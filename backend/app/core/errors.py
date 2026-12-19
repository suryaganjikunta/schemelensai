import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as SATimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.database import DatabaseUnavailableError
from app.core.responses import error_response
from app.eligibility.exceptions import ApplicantValidationError, InvalidSchemeConfigError

logger = logging.getLogger(__name__)

_ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "too_many_requests",
    502: "bad_gateway",
    503: "service_unavailable",
}


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _ERROR_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else HTTPStatus(exc.status_code).phrase
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # The submitted input is deliberately left out so request values are never echoed back.
    details = [{"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]} for err in exc.errors()]
    return error_response(422, "validation_error", "Request validation failed", details=details)


async def applicant_validation_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApplicantValidationError)
    details = [{"msg": msg} for msg in exc.errors]
    return error_response(422, "validation_error", "Applicant validation failed", details=details)


async def database_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    # Log only route + exception class; never log connection strings or raw SQLAlchemy args.
    logger.warning("Database unavailable on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return error_response(503, "service_unavailable", "Database is currently unavailable")


async def sqlalchemy_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unexpected database error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return error_response(500, "internal_error", "An unexpected error occurred")


async def invalid_scheme_config_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, InvalidSchemeConfigError)
    logger.error(
        "Invalid scheme configuration for '%s' on %s %s: %s",
        exc.scheme_slug,
        request.method,
        request.url.path,
        "; ".join(exc.reasons),
    )
    return error_response(500, "internal_error", "An unexpected error occurred")


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full traceback goes to the server log only; the client gets a generic message.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return error_response(500, "internal_error", "An unexpected error occurred")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ApplicantValidationError, applicant_validation_handler)
    app.add_exception_handler(DatabaseUnavailableError, database_unavailable_handler)
    app.add_exception_handler(OperationalError, database_unavailable_handler)
    app.add_exception_handler(InterfaceError, database_unavailable_handler)
    app.add_exception_handler(SATimeoutError, database_unavailable_handler)
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)
    app.add_exception_handler(InvalidSchemeConfigError, invalid_scheme_config_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
