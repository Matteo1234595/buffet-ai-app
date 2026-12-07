"""Application factory."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from forge.api.errors import install_error_handlers, response_headers
from forge.api.limits import BodyLimitMiddleware
from forge.api.routes import audit, documents, entities, finance, health, me, tenants
from forge.config import ConfigError, Environment, Settings
from forge.ingestion.storage import DocumentStore, LocalDocumentStore
from forge.ingestion.xlsx import MAX_UPLOAD_BYTES
from forge.platform.db import make_engine
from forge.platform.identity.tokens import (
    ClaimMapping,
    JwksTokenVerifier,
    StaticKeyTokenVerifier,
    TokenVerifier,
)
from forge.platform.observability.context import (
    new_request_id,
    safe_client_request_id,
    set_request_id,
)
from forge.platform.observability.logging import configure_logging

access_log = logging.getLogger("forge.access")


def build_claim_mapping(settings: Settings) -> ClaimMapping:
    try:
        return ClaimMapping(
            mfa_claim=settings.oidc_mfa_claim,
            mfa_values=settings.mfa_amr_values,
            acr_values=settings.oidc_acr_values,
            email_claim=settings.oidc_email_claim,
            name_claim=settings.oidc_name_claim,
        )
    except ValueError as exc:
        raise ConfigError(f"Invalid OIDC claim mapping: {exc}") from exc


def build_verifier(settings: Settings) -> TokenVerifier:
    mapping = build_claim_mapping(settings)
    if settings.oidc_jwks_url:
        return JwksTokenVerifier(
            settings.oidc_jwks_url,
            settings.oidc_issuer,
            settings.oidc_audience,
            settings.oidc_algorithms,
            max_lifetime_seconds=settings.oidc_max_token_lifetime_seconds,
            claim_mapping=mapping,
        )
    if settings.oidc_static_public_key_file is None:  # pragma: no cover - Settings guarantees it
        raise ConfigError("No OIDC key source configured")
    return StaticKeyTokenVerifier.from_file(
        settings.oidc_static_public_key_file,
        settings.oidc_issuer,
        settings.oidc_audience,
        settings.oidc_algorithms,
        max_lifetime_seconds=settings.oidc_max_token_lifetime_seconds,
        claim_mapping=mapping,
    )


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    verifier: TokenVerifier | None = None,
    document_store: DocumentStore | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    # Interactive docs and the OpenAPI document only in development (review F-15).
    dev = settings.environment is Environment.DEVELOPMENT
    app = FastAPI(
        title="Forge OS API",
        version="0.1.0",
        docs_url="/api/docs" if dev else None,
        openapi_url="/openapi.json" if dev else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.verifier = verifier or build_verifier(settings)
    if document_store is None and settings.document_storage_dir:
        document_store = LocalDocumentStore(settings.document_storage_dir)
    app.state.document_store = document_store

    # Added first, so innermost: refuses oversized bodies before a handler reads them (F-08).
    # Below BaseHTTPMiddleware, whose task group would wrap the 413 raised from receive.
    app.add_middleware(
        BodyLimitMiddleware,
        overrides=((documents.UPLOAD_PATH, MAX_UPLOAD_BYTES + 64 * 1024),),
    )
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
        set_request_id(new_request_id())
        client_request_id = safe_client_request_id(request.headers.get("x-request-id"))
        started = time.perf_counter()
        response = await call_next(request)
        for name, value in response_headers().items():
            response.headers.setdefault(name, value)
        if client_request_id:
            response.headers["X-Client-Request-ID"] = client_request_id
        access_log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "client_request_id": client_request_id,
            },
        )
        return response

    install_error_handlers(app)
    for router in (
        health.router,
        me.router,
        tenants.router,
        entities.router,
        audit.router,
        finance.router,
        documents.router,
    ):
        app.include_router(router)
    if settings.environment in {Environment.DEVELOPMENT, Environment.TEST}:
        # Structured statement input bypasses document ingestion (M3_PROPOSAL §11).
        app.include_router(finance.manual_router)
    return app


def main() -> FastAPI:
    """Entry point for uvicorn: ``uvicorn --factory forge.api.app:main``."""
    configure_logging()
    return create_app()
