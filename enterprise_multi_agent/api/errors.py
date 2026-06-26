"""Centralized error handling.

Converts uncaught exceptions and validation errors into a consistent JSON shape
(:class:`ErrorResponse`) carrying the request id, so clients and log aggregators
always see structured errors.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from enterprise_multi_agent.monitoring.logging import get_logger

logger = get_logger(__name__)


class APIError(Exception):
    def __init__(self, message: str, *, status_code: int = 400, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def _api_error(request: Request, exc: APIError) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "detail": exc.detail, "request_id": rid},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=422,
            content={
                "error": "validation_error",
                "detail": jsonable_encoder(exc.errors()),
                "request_id": rid,
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        logger.error("unhandled_exception", error=str(exc), request_id=rid)
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "detail": str(exc), "request_id": rid},
        )
