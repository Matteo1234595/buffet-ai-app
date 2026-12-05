"""Application factory."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from forge.api.errors import install_error_handlers
from forge.api.routes import audit, entities, health, me, tenants
from forge.config import ConfigError, Settings
from forge.platform.db import make_engine
from forge.platform.identity.tokens import (
    JwksTokenVerifier,
    StaticKeyTokenVerifier,
    TokenVerifier,
)
from forge.platform.observability.context import new_request_id, set_request_id
from forge.platform.observability.logging import configure_logging

access_log = logging.getLogger("forge.access")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def build_verifier(settings: Settings) -> TokenVerifier:
    if settings.oidc_jwks_url:
        return JwksTokenVerifier(
            settings.oidc_jwks_url,
            settings.oidc_issuer,
            settings.oidc_audience,
            settings.oidc_algorithms,
        )
    if settings.oidc_static_public_key_file is None:  # pragma: no cover - Settings guarantees it
        raise ConfigError("No OIDC key source configured")
    return StaticKeyTokenVerifier.from_file(
        settings.oidc_static_public_key_file,
        settings.oidc_issuer,
        settings.oidc_audience,
        settings.oidc_algorithms,
    )


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    verifier: TokenVerifier | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Forge OS API", version="0.1.0", docs_url="/api/docs", redoc_url=None)
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.verifier = verifier or build_verifier(settings)

    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_allowed_origins),
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Forge-Tenant", "X-Request-ID"],
        )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = new_request_id(request.headers.get("x-request-id"))
        set_request_id(request_id)
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        access_log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response

    install_error_handlers(app)
    for router in (health.router, me.router, tenants.router, entities.router, audit.router):
        app.include_router(router)
    return app


def main() -> FastAPI:
    """Entry point for uvicorn: ``uvicorn --factory forge.api.app:main``."""
    configure_logging()
    return create_app()
