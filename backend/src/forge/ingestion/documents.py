"""Uploaded documents: registration at upload and extraction in a job.

Two kinds of document: the Forge Excel template (``excel_template``) and XBRL instances
of the Italian GAAP taxonomy (``xbrl``).

Upload (API, synchronous): the file is checked (``check_upload``) before any
database transaction is opened and before anything is stored; a refused file leaves
nothing behind but the refusal and, for refusals that suggest an attack, a security
event. An accepted file is written to the store, registered as ``uploaded`` and an
extraction job is enqueued in one transaction.

Extraction (worker, ``document.extract``): the file is read back from the store with
its SHA-256 checked, parsed, and either rejected with its issues or turned into
extracted items plus the engine validation report of the provisional statement. The
engine remains the only validator (M3_PROPOSAL §4.1). Nothing is confirmed here:
confirmation, with corrections, is M3.4.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from forge.finance.engine.analysis import analyze
from forge.finance.engine.model import AnalysisParameters, Statement
from forge.finance.persistence import snapshots
from forge.ingestion import excel_template, xbrl
from forge.ingestion.parsed import DocumentRejectedError, ParsedStatement
from forge.ingestion.storage import DocumentStore, StorageIntegrityError, sha256_hex
from forge.ingestion.xlsx import XlsxPackage
from forge.platform.audit.service import record_event
from forge.platform.authz.context import TenantContext
from forge.platform.ids import uuid7
from forge.platform.jobs.queue import ClaimedJob, enqueue

security_log = logging.getLogger("forge.security")

EXTRACT_JOB = "document.extract"
EXCEL = "excel_template"
XBRL = "xbrl"
PARSER_VERSIONS = {EXCEL: "excel-template-1", XBRL: xbrl.PARSER_VERSION}
EXTENSIONS = {EXCEL: (".xlsx",), XBRL: (".xbrl", ".xml")}
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_NAME = 200
# Refusal codes that suggest a crafted file rather than a mistake (review M3.2 F-04).
SECURITY_CODES = frozenset(
    {
        "active_content",
        "archive_too_large",
        "bad_entry_name",
        "bad_shared_string",
        "compression_ratio",
        "corrupt_archive",
        "duplicate_entry",
        "encrypted",
        "external_link",
        "fact_nested",
        "parse_timeout",
        "part_too_large",
        "too_many_contexts",
        "too_many_entries",
        "too_many_facts",
        "too_many_units",
        "unit_invalid",
        "unsupported_part",
        "xml_dtd",
        "xml_limits",
        "xml_malformed",
    }
)
# Codes that are ordinary mistakes for a kind (review M3.3 F-07): any file sent as XML,
# an .xlsx included, is malformed XML without being an attack; inside an .xlsx, it is not.
ORDINARY_CODES = {EXCEL: frozenset[str](), XBRL: frozenset({"xml_malformed"})}
MAX_PENDING_DOCUMENTS = 20  # per tenant, uploaded or extracting (review M3.3 F-06)


class TooManyPendingError(RuntimeError):
    """The tenant already has ``MAX_PENDING_DOCUMENTS`` documents waiting for the job."""


def log_refusal(
    code: str,
    kind: str,
    *,
    tenant_id: UUID,
    entity_id: UUID,
    user_id: UUID | None = None,
    job_id: UUID | None = None,
) -> None:
    """Security event for a refused file. Codes and identifiers only, never content."""
    if code not in SECURITY_CODES or code in ORDINARY_CODES.get(kind, frozenset()):
        return
    extra = {
        "event": "security.upload_refused",
        "error_code": code,
        "tenant_id": str(tenant_id),
        "entity_id": str(entity_id),
    }
    if user_id is not None:
        extra["user_id"] = str(user_id)
    if job_id is not None:
        extra["job_id"] = str(job_id)
    security_log.warning("document refused", extra=extra)


def kind_for(media_type: str) -> str | None:
    """The document kind for a request ``Content-Type`` (without parameters)."""
    if media_type == XLSX_MEDIA_TYPE:
        return EXCEL
    return XBRL if media_type in xbrl.MEDIA_TYPES else None


@dataclass(frozen=True)
class CheckedUpload:
    """Bytes that passed the upload check of their kind. Build it with ``check_upload``."""

    data: bytes
    kind: str


def check_upload(data: bytes, kind: str) -> CheckedUpload:
    """Raises ``DocumentRejectedError``. CPU-bound: call it outside any DB transaction."""
    if kind == EXCEL:
        XlsxPackage.open(data)
    elif kind == XBRL:
        xbrl.check_upload(data)
    else:  # pragma: no cover - kinds come from kind_for
        raise ValueError("unknown document kind")
    return CheckedUpload(data, kind)


@dataclass(frozen=True)
class Document:
    id: UUID
    entity_id: UUID
    kind: str
    original_name: str
    sha256: str
    size_bytes: int
    status: str
    malware_scan_status: str
    uploaded_by: UUID
    uploaded_at: datetime
    updated_at: datetime
    storage_key: str


@dataclass(frozen=True)
class ExtractionRun:
    id: UUID
    document_id: UUID
    method: str
    parser_version: str
    outcome: str
    error_code: str | None
    issues: list[dict[str, str]]
    validation: list[dict[str, Any]]
    period_start: date | None
    period_end: date | None
    schema: str | None
    complete: bool | None
    started_at: datetime
    finished_at: datetime


@dataclass(frozen=True)
class ExtractedItem:
    column_kind: str
    canonical_code: str
    value: Decimal
    source_ref: dict[str, str]
    raw_label: str | None


def normalize_filename(raw: str, extensions: tuple[str, ...] = EXTENSIONS[EXCEL]) -> str:
    """Display name only (never a path): last path segment, NFC, no control or format
    characters, collapsed spaces, at most 200 characters, one of ``extensions`` required
    (``.xlsx`` by default)."""
    name = excel_template.display_text(raw.replace("\\", "/").rsplit("/", 1)[-1])
    extension = next((e for e in extensions if name.lower().endswith(e)), None)
    if extension is None or len(name) <= len(extension):
        raise ValueError(f"file name must end with {' or '.join(extensions)}")
    if len(name) > MAX_NAME:
        name = name[: MAX_NAME - len(extension)].rstrip() + name[-len(extension) :]
    return name


def check_pending(conn: Connection) -> None:
    """Raises ``TooManyPendingError`` when the tenant (RLS) has too many documents
    waiting for extraction: an upload costs a stored file and a job."""
    pending = conn.execute(
        text("SELECT count(*) FROM source_document WHERE status IN ('uploaded', 'extracting')")
    ).scalar_one()
    if pending >= MAX_PENDING_DOCUMENTS:
        raise TooManyPendingError


def create_document(
    conn: Connection,
    ctx: TenantContext,
    *,
    entity_id: UUID,
    original_name: str,
    upload: CheckedUpload,
    store: DocumentStore,
) -> Document:
    """The file is written before the transaction commits; if the commit fails the
    object stays orphaned in the store, unreferenced (cleanup: TD-11)."""
    data = upload.data
    document_id = uuid7()
    key = store.put(ctx.tenant_id, document_id, data)
    conn.execute(
        text(
            "INSERT INTO source_document (id, tenant_id, entity_id, kind, original_name, "
            "storage_key, sha256, size_bytes, uploaded_by) VALUES (:id, :t, :e, "
            ":kind, :name, :key, :sha, :size, :by)"
        ),
        {
            "id": document_id,
            "t": ctx.tenant_id,
            "e": entity_id,
            "kind": upload.kind,
            "name": original_name,
            "key": key,
            "sha": sha256_hex(data),
            "size": len(data),
            "by": ctx.user_id,
        },
    )
    enqueue(
        conn,
        tenant_id=ctx.tenant_id,
        kind=EXTRACT_JOB,
        payload={"document_id": str(document_id)},
        idempotency_key=f"{EXTRACT_JOB}:{document_id}",
        max_attempts=3,
    )
    document = get_document(conn, document_id)
    if document is None:  # pragma: no cover - inserted in this transaction
        raise RuntimeError("document not readable after insert")
    return document


_DOC_COLUMNS = (
    "id, entity_id, kind, original_name, sha256, size_bytes, status, malware_scan_status, "
    "uploaded_by, uploaded_at, updated_at, storage_key"
)


def _to_document(row: Any) -> Document:
    return Document(
        id=UUID(str(row["id"])),
        entity_id=UUID(str(row["entity_id"])),
        kind=str(row["kind"]),
        original_name=str(row["original_name"]),
        sha256=str(row["sha256"]),
        size_bytes=int(row["size_bytes"]),
        status=str(row["status"]),
        malware_scan_status=str(row["malware_scan_status"]),
        uploaded_by=UUID(str(row["uploaded_by"])),
        uploaded_at=row["uploaded_at"],
        updated_at=row["updated_at"],
        storage_key=str(row["storage_key"]),
    )


def get_document(conn: Connection, document_id: UUID, *, lock: bool = False) -> Document | None:
    suffix = " FOR UPDATE" if lock else ""
    row = (
        conn.execute(
            text(f"SELECT {_DOC_COLUMNS} FROM source_document WHERE id = :id{suffix}"),  # noqa: S608  # nosec B608
            {"id": document_id},
        )
        .mappings()
        .first()
    )
    return _to_document(row) if row else None


def list_documents(conn: Connection, entity_id: UUID, limit: int) -> list[Document]:
    rows = conn.execute(
        text(
            f"SELECT {_DOC_COLUMNS} FROM source_document WHERE entity_id = :e "  # noqa: S608  # nosec B608
            "ORDER BY uploaded_at DESC, id DESC LIMIT :limit"
        ),
        {"e": entity_id, "limit": limit},
    ).mappings()
    return [_to_document(r) for r in rows]


def latest_run(conn: Connection, document_id: UUID) -> ExtractionRun | None:
    row = (
        conn.execute(
            text(
                "SELECT id, document_id, method, parser_version, outcome, error_code, issues, "
                "validation, period_start, period_end, schema, complete, started_at, "
                "finished_at FROM extraction_run WHERE document_id = :d "
                "ORDER BY finished_at DESC, id DESC LIMIT 1"
            ),
            {"d": document_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return ExtractionRun(
        id=UUID(str(row["id"])),
        document_id=UUID(str(row["document_id"])),
        method=str(row["method"]),
        parser_version=str(row["parser_version"]),
        outcome=str(row["outcome"]),
        error_code=row["error_code"],
        issues=list(row["issues"]),
        validation=list(row["validation"]),
        period_start=row["period_start"],
        period_end=row["period_end"],
        schema=row["schema"],
        complete=row["complete"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def run_items(conn: Connection, run_id: UUID) -> list[ExtractedItem]:
    rows = conn.execute(
        text(
            "SELECT column_kind, canonical_code, value, source_ref, raw_label "
            "FROM extracted_item WHERE extraction_run_id = :r "
            "ORDER BY column_kind DESC, canonical_code"
        ),
        {"r": run_id},
    ).mappings()
    return [
        ExtractedItem(
            column_kind=str(r["column_kind"]),
            canonical_code=str(r["canonical_code"]),
            value=Decimal(r["value"]),
            source_ref=dict(r["source_ref"]),
            raw_label=r["raw_label"],
        )
        for r in rows
    ]


# --- extraction job -----------------------------------------------------------------------


def _insert_run(
    conn: Connection,
    document: Document,
    tenant_id: UUID,
    started_at: datetime,
    *,
    outcome: str,
    error_code: str | None = None,
    issues: list[dict[str, str]] | None = None,
    validation: list[dict[str, Any]] | None = None,
    parsed: ParsedStatement | None = None,
) -> UUID:
    run_id = uuid7()
    declared = parsed if outcome == "succeeded" else None
    conn.execute(
        text(
            "INSERT INTO extraction_run (id, tenant_id, entity_id, document_id, method, "
            "parser_version, outcome, error_code, issues, validation, period_start, period_end, "
            "schema, complete, started_at) VALUES (:id, :t, :e, :d, :method, :pv, "
            ":outcome, :error, CAST(:issues AS jsonb), CAST(:validation AS jsonb), :start, "
            ":end, :schema, :complete, :started)"
        ),
        {
            "id": run_id,
            "t": tenant_id,
            "e": document.entity_id,
            "d": document.id,
            "method": document.kind,
            "pv": PARSER_VERSIONS[document.kind],
            "outcome": outcome,
            "error": error_code,
            "issues": json.dumps(issues or []),
            "validation": json.dumps(validation or []),
            "start": declared.period_start if declared else None,
            "end": declared.period_end if declared else None,
            "schema": declared.schema.value if declared and declared.schema else None,
            "complete": declared.complete if declared else None,
            "started": started_at,
        },
    )
    return run_id


def set_status(conn: Connection, document_id: UUID, status: str) -> None:
    conn.execute(
        text("UPDATE source_document SET status = :s, updated_at = now() WHERE id = :id"),
        {"s": status, "id": document_id},
    )


def _parse(
    data: bytes, kind: str, where: Mapping[str, str]
) -> tuple[ParsedStatement | None, str | None]:
    """The parsed content, or the refusal code. A defect of the parser on a crafted file
    must still end in a final state (review M3.2 F-02), so nothing escapes as such.
    ``where`` (tenant, entity, job) makes the security event attributable (M3 F-05)."""
    try:
        if kind == XBRL:
            return xbrl.read_instance(data), None
        return excel_template.read_statement(data), None
    except DocumentRejectedError as exc:
        return None, exc.code
    except Exception as exc:
        security_log.error(
            "document parser failure: %s",
            type(exc).__name__,
            extra={"event": "security.parser_failure", **where},
        )
        return None, "internal_error"


def validation_report(statement: Statement) -> tuple[list[dict[str, Any]], bool]:
    report = analyze(statement, None, AnalysisParameters()).validation
    items = [
        {
            "code": i.code,
            "severity": i.severity,
            "statement": i.statement,
            "message": i.message,
            "refs": list(i.refs),
        }
        for i in report.items
    ]
    return items, bool(report.blocking)


def _checked_validation(
    statement: Statement, where: Mapping[str, str]
) -> tuple[list[dict[str, Any]], bool] | None:
    """The validation report, or None if the engine fails on what the parser accepted:
    the document must still reach a final state (review M3.3 F-08)."""
    try:
        return validation_report(statement)
    except Exception as exc:
        security_log.error(
            "document validation failure: %s",
            type(exc).__name__,
            extra={"event": "security.parser_failure", **where},
        )
        return None


def _insert_items(
    conn: Connection,
    job: ClaimedJob,
    document: Document,
    run_id: UUID,
    parsed: ParsedStatement,
) -> None:
    rows = [
        {
            "column": column,
            "code": code,
            "value": value,
            "ref": json.dumps(parsed.sources[(column, code)]),
            "label": parsed.labels.get(code) or None,
        }
        for column, mapping in (("current", parsed.values), ("comparative", parsed.comparative))
        for code, value in mapping.items()
    ]
    conn.execute(
        text(
            "INSERT INTO extracted_item (tenant_id, entity_id, document_id, "
            "extraction_run_id, column_kind, canonical_code, value, source_ref, raw_label) "
            "VALUES (:t, :e, :d, :r, :column, :code, :value, CAST(:ref AS jsonb), :label)"
        ),
        [
            {"t": job.tenant_id, "e": document.entity_id, "d": document.id, "r": run_id, **row}
            for row in rows
        ],
    )


def _build_statement(document: Document, parsed: ParsedStatement) -> Statement | None:
    """The provisional statement, or None if the engine refuses what the parser accepted
    (a defect, reported as ``statement_invalid``)."""
    if (
        parsed.period_start is None
        or parsed.period_end is None
        or parsed.schema is None
        or parsed.complete is None
    ):
        return None
    try:
        return snapshots.build_statement(
            document.entity_id,
            period_start=parsed.period_start,
            period_end=parsed.period_end,
            schema=parsed.schema,
            complete=parsed.complete,
            source_kind="xbrl" if document.kind == XBRL else "excel",
            values=parsed.values,
            comparative=parsed.comparative or None,
        )
    except (TypeError, ValueError):
        return None


def extract_document(conn: Connection, job: ClaimedJob, store: DocumentStore) -> None:
    """Job handler for ``document.extract``. Idempotent: only an ``uploaded`` document
    is processed; a retry after a crash finds the transaction rolled back.

    ``StorageUnavailableError`` and database errors propagate: the job is retried
    (``max_attempts``); after the last attempt the document stays ``uploaded`` (TD-12)."""
    document_id = UUID(str(job.payload["document_id"]))
    document = get_document(conn, document_id, lock=True)
    if document is None or document.status != "uploaded":
        return
    started_at = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    outcome, status = "failed", "rejected"
    error_code: str | None = None
    issues: list[dict[str, str]] = []
    validation: list[dict[str, Any]] = []
    parsed: ParsedStatement | None = None
    where = {
        "tenant_id": str(job.tenant_id),
        "entity_id": str(document.entity_id),
        "job_id": str(job.id),
    }
    try:
        data = store.get(job.tenant_id, document.storage_key, document.sha256)
    except StorageIntegrityError:
        # The stored object is missing or no longer matches its hash: an integrity
        # incident, not a user error. The document is rejected; nothing is extracted.
        error_code = "storage_integrity"
        security_log.error(
            "document storage integrity check failed",
            extra={"event": "security.document_integrity", **where},
        )
    else:
        parsed, error_code = _parse(data, document.kind, where)
    if parsed is not None:
        issues = [i.as_dict() for i in parsed.issues]
        if parsed.has_errors:
            error_code = "content_errors"
        else:
            statement = _build_statement(document, parsed)
            if statement is None:
                # The parser already checks the header, codes, amounts and the period.
                error_code = "statement_invalid"
            else:
                checked = _checked_validation(statement, where)
                if checked is None:
                    error_code = "internal_error"
                else:
                    validation, blocking = checked
                    outcome = "succeeded"
                    status = "needs_review" if blocking else "needs_confirmation"
    if error_code is not None:
        log_refusal(
            error_code,
            document.kind,
            tenant_id=job.tenant_id,
            entity_id=document.entity_id,
            job_id=job.id,
        )
    run_id = _insert_run(
        conn,
        document,
        job.tenant_id,
        started_at,
        outcome=outcome,
        error_code=error_code if outcome == "failed" else None,
        issues=issues,
        validation=validation,
        parsed=parsed,
    )
    if outcome == "succeeded" and parsed is not None:
        _insert_items(conn, job, document, run_id, parsed)
    set_status(conn, document.id, status)
    record_event(
        conn,
        tenant_id=job.tenant_id,
        actor_type="system",
        actor_id=f"job:{job.id}",
        action="document.extract",
        target_type="source_document",
        target_id=str(document.id),
        payload={
            "extraction_run_id": str(run_id),
            "outcome": outcome,
            "status": status,
            "error_code": error_code if outcome == "failed" else None,
            "issues": len(issues),
            "validation_items": len(validation),
        },
    )
