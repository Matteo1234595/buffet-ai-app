"""Document upload and extraction results (M3.2, XBRL since M3.3).

Upload: ``POST /api/v1/entities/{id}/documents`` with the raw file as body and the
display name in ``X-Forge-Filename`` (percent-encoded UTF-8). The ``Content-Type`` picks
the kind: the .xlsx media type for the Forge Excel template; ``application/xml``,
``text/xml`` or ``application/xbrl+xml`` for an XBRL instance (.xbrl or .xml). No
multipart, so no extra dependency. Access is checked before the body is read; the container is
checked before any database transaction and before anything is stored, with at most
``UPLOAD_CHECK_SLOTS`` checks at a time per process (review M3.2 F-01); extraction runs
in the worker (202).
"""

from __future__ import annotations

import threading
from functools import partial
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Connection, Engine
from starlette.concurrency import run_in_threadpool

from forge.api.deps import EngineDep, TenantDep, deny
from forge.api.errors import problem
from forge.api.schemas import (
    DocumentDetailOut,
    DocumentOut,
    ExtractedItemOut,
    ExtractionIssueOut,
    ExtractionOut,
    ValidationOut,
)
from forge.finance.persistence.codec import amount_text
from forge.ingestion import documents
from forge.ingestion.parsed import DocumentRejectedError
from forge.ingestion.storage import DocumentStore
from forge.ingestion.xlsx import MAX_UPLOAD_BYTES
from forge.platform.audit.service import record_event
from forge.platform.authz.context import TenantContext
from forge.platform.db import tenant_transaction
from forge.platform.entities import service as entities

router = APIRouter(prefix="/api/v1", tags=["documents"])
UPLOAD_PATH = r"/api/v1/entities/[^/]+/documents"
UPLOAD_CHECK_SLOTS = 4
UPLOAD_CHECK_WAIT_SECONDS = 10.0
_check_slots = threading.BoundedSemaphore(UPLOAD_CHECK_SLOTS)


class UploadBusyError(RuntimeError):
    """No container check slot became free in time."""


def _check(data: bytes, kind: str) -> documents.CheckedUpload:
    """The CPU-bound container check, bounded so concurrent uploads cannot exhaust
    memory or the threadpool; it holds no database connection."""
    if not _check_slots.acquire(timeout=UPLOAD_CHECK_WAIT_SECONDS):
        raise UploadBusyError
    try:
        return documents.check_upload(data, kind)
    finally:
        _check_slots.release()


def _document_out(d: documents.Document) -> DocumentOut:
    return DocumentOut(
        id=d.id,
        entity_id=d.entity_id,
        kind=d.kind,
        original_name=d.original_name,
        sha256=d.sha256,
        size_bytes=d.size_bytes,
        status=d.status,
        malware_scan_status=d.malware_scan_status,
        uploaded_by=d.uploaded_by,
        uploaded_at=d.uploaded_at,
        updated_at=d.updated_at,
    )


async def _read_body(request: Request) -> bytes | None:
    """The body, or None beyond the upload limit (the middleware also enforces it)."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD_BYTES:
            return None
    return bytes(data)


def _access(engine: Engine, ctx: TenantContext, entity_id: UUID) -> str | None:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        return entities.access_level(conn, ctx, entity_id)


def _register(
    engine: Engine,
    ctx: TenantContext,
    entity_id: UUID,
    *,
    name: str,
    upload: documents.CheckedUpload,
    store: DocumentStore,
) -> documents.Document | None:
    """Store and register the document with its audit event; None if write access was
    lost since the first check (nothing is stored then)."""
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        if entities.access_level(conn, ctx, entity_id) != "write":
            return None
        documents.check_pending(conn)
        document = documents.create_document(
            conn, ctx, entity_id=entity_id, original_name=name, upload=upload, store=store
        )
        record_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=str(ctx.user_id),
            action="document.upload",
            target_type="source_document",
            target_id=str(document.id),
            payload={
                "entity_id": str(entity_id),
                "kind": document.kind,
                "sha256": document.sha256,
                "size_bytes": document.size_bytes,
            },
        )
    return document


def _precheck(request: Request) -> tuple[str, str] | JSONResponse:
    """The document kind and normalised display name, or the problem response for the
    request headers."""
    media_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    kind = documents.kind_for(media_type)
    if kind is None:
        return problem(
            415, "Sono accettati solo file .xlsx del modello Forge o istanze XBRL (.xbrl, .xml)"
        )
    extensions = documents.EXTENSIONS[kind]
    try:
        name = documents.normalize_filename(
            unquote(request.headers.get("x-forge-filename", "")), extensions
        )
    except ValueError:
        return problem(
            422,
            f"Nome del file mancante o senza estensione {' o '.join(extensions)}",
            code="bad_filename",
        )
    return kind, name


async def _checked_upload(
    request: Request, ctx: TenantContext, entity_id: UUID, kind: str
) -> documents.CheckedUpload | JSONResponse:
    """The body with its container checked, or the problem response."""
    data = await _read_body(request)
    if data is None:
        return problem(413, "Il file supera il limite di 20 MB")
    if not data:
        return problem(422, "File vuoto", code="empty_file")
    try:
        return await run_in_threadpool(_check, data, kind)
    except UploadBusyError:
        return problem(503, "Troppi caricamenti in corso: riprovare tra poco", code="busy")
    except DocumentRejectedError as exc:
        documents.log_refusal(
            exc.code, kind, tenant_id=ctx.tenant_id, entity_id=entity_id, user_id=ctx.user_id
        )
        # The code names the reason (e.g. active_content, compression_ratio), never content.
        return problem(422, "File non accettato", code=exc.code)


@router.post("/entities/{entity_id}/documents", status_code=202, response_model=None)
async def upload_document(
    entity_id: UUID, request: Request, engine: EngineDep, ctx: TenantDep
) -> DocumentOut | JSONResponse:
    store: DocumentStore | None = request.app.state.document_store
    if store is None:
        return problem(503, "Archiviazione dei documenti non configurata")
    # Database work runs in the threadpool: the route is async only to stream the body.
    level = await run_in_threadpool(_access, engine, ctx, entity_id)
    if level is None:
        raise HTTPException(status_code=404)
    if level != "write":
        await run_in_threadpool(deny, engine, ctx, "entity.write", str(entity_id))
    checked = _precheck(request)
    if isinstance(checked, JSONResponse):
        return checked
    kind, name = checked
    upload = await _checked_upload(request, ctx, entity_id, kind)
    if isinstance(upload, JSONResponse):
        return upload
    try:
        document = await run_in_threadpool(
            partial(_register, engine, ctx, entity_id, name=name, upload=upload, store=store)
        )
    except documents.TooManyPendingError:
        return problem(
            429,
            "Troppi documenti in attesa di elaborazione: riprovare più tardi",
            code="too_many_pending",
        )
    if document is None:
        await run_in_threadpool(deny, engine, ctx, "entity.write", str(entity_id))
        raise HTTPException(status_code=403)  # pragma: no cover - deny raises
    return _document_out(document)


@router.get("/entities/{entity_id}/documents")
def list_documents(
    entity_id: UUID,
    engine: EngineDep,
    ctx: TenantDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[DocumentOut]:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        if entities.access_level(conn, ctx, entity_id) is None:
            raise HTTPException(status_code=404)
        return [_document_out(d) for d in documents.list_documents(conn, entity_id, limit)]


def _extraction_out(conn: Connection, document_id: UUID) -> ExtractionOut | None:
    run = documents.latest_run(conn, document_id)
    if run is None:
        return None
    return ExtractionOut(
        id=run.id,
        method=run.method,
        parser_version=run.parser_version,
        outcome=run.outcome,
        error_code=run.error_code,
        issues=[ExtractionIssueOut(**i) for i in run.issues],
        validation=[ValidationOut(**v) for v in run.validation],
        period_start=run.period_start,
        period_end=run.period_end,
        schema_=run.schema,
        complete=run.complete,
        started_at=run.started_at,
        finished_at=run.finished_at,
        items=[
            ExtractedItemOut(
                column=i.column_kind,
                code=i.canonical_code,
                value=amount_text(i.value),
                source_ref=i.source_ref,
                label=i.raw_label,
            )
            for i in documents.run_items(conn, run.id)
        ],
    )


@router.get("/documents/{document_id}")
def get_document(document_id: UUID, engine: EngineDep, ctx: TenantDep) -> DocumentDetailOut:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        document = documents.get_document(conn, document_id)
        if document is None or entities.access_level(conn, ctx, document.entity_id) is None:
            raise HTTPException(status_code=404)
        extraction = _extraction_out(conn, document.id)
    return DocumentDetailOut(**_document_out(document).model_dump(), extraction=extraction)
