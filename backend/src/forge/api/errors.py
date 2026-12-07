"""RFC 9457 Problem Details for every error response. No internal detail is leaked."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from forge.platform.observability.context import get_request_id

logger = logging.getLogger(__name__)
PROBLEM_JSON = "application/problem+json"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}


def response_headers() -> dict[str, str]:
    """Headers set on every response, including 500s raised outside the middleware."""
    headers = dict(SECURITY_HEADERS)
    request_id = get_request_id()
    if request_id:
        headers["X-Request-ID"] = request_id
    return headers


_TITLES = {
    400: "Richiesta non valida",
    401: "Autenticazione richiesta",
    403: "Operazione non consentita",
    404: "Risorsa non trovata",
    409: "Conflitto",
    413: "Contenuto troppo grande",
    415: "Tipo di contenuto non supportato",
    422: "Dati non validi",
    500: "Errore interno",
    503: "Servizio non disponibile",
}


def problem(status: int, detail: str | None = None, **extra: Any) -> JSONResponse:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": _TITLES.get(status, "Errore"),
        "status": status,
        "trace_id": get_request_id(),
    }
    if detail:
        body["detail"] = detail
    body.update(extra)
    headers = response_headers()
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else None
        return problem(exc.status_code, detail)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Only field locations and error types: never the submitted values.
        errors = [
            {"loc": [str(p) for p in err.get("loc", ())], "type": err.get("type")}
            for err in exc.errors()
        ]
        return problem(422, "Uno o più campi non sono validi", errors=errors)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled error", exc_info=exc)
        return problem(500)
