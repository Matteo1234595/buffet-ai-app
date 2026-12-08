"""Review, correction and confirmation of an extracted document (M3.4).

The extraction (``extraction_run``, ``extracted_item``) is immutable. A user under review
adds **corrections**, each with a mandatory reason: the effective value of a line is its
latest correction (a NULL value removes the line), else the extracted value. After every
correction the engine validates the effective statement again (it stays the only
validator) and the document moves between ``needs_review`` (blocking errors) and
``needs_confirmation``.

Confirmation creates the immutable snapshot from the effective statement, with the
lineage of each value (cell or concept, or the correction), and marks the document
``confirmed`` in the same transaction. Rejection is final. Every write locks the
document row first, so a correction and a confirmation never interleave.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from forge.finance.engine.chart import NODES, Schema
from forge.finance.engine.model import Statement
from forge.finance.persistence import snapshots
from forge.ingestion import documents
from forge.ingestion.documents import XBRL, Document, ExtractionRun
from forge.platform.authz.context import TenantContext
from forge.platform.ids import uuid7

UNDER_REVIEW = frozenset({"needs_review", "needs_confirmation"})
COLUMNS = ("current", "comparative")
MAX_CORRECTIONS = 2_000  # per document: a review, not a data entry channel


class UnknownLineError(Exception):
    """The column or the canonical code does not exist (HTTP 422)."""


class ReviewStateError(Exception):
    """The document is not in a state that allows the operation (HTTP 409)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Correction:
    id: UUID
    column: str
    code: str
    value: Decimal | None
    reason: str
    created_by: UUID
    created_at: datetime


@dataclass(frozen=True)
class Line:
    column: str
    code: str
    label: str
    value: Decimal
    extracted: Decimal | None  # None: the line was added by a correction
    correction_id: UUID | None  # the correction that set the value, if any
    source_ref: dict[str, str] | None  # cell or concept of the extracted value


@dataclass(frozen=True)
class Review:
    run: ExtractionRun
    lines: list[Line]
    removed: list[tuple[str, str]]  # extracted lines removed by a correction
    corrections: list[Correction]
    validation: list[dict[str, Any]]
    blocking: bool
    token: str  # digest of what the reviewer sees; confirmation must present it


def _token(run: ExtractionRun, lines: list[Line], corrections: list[Correction]) -> str:
    """SHA-256 of the effective statement and of the corrections that produced it: a
    confirmation is bound to the review the user saw (review M3.4 F-01)."""
    content = {
        "run": str(run.id),
        "lines": [[ln.column, ln.code, str(ln.value)] for ln in lines],
        "corrections": [str(c.id) for c in corrections],
    }
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def list_corrections(conn: Connection, document_id: UUID) -> list[Correction]:
    rows = conn.execute(
        text(
            "SELECT id, column_kind, canonical_code, value, reason, created_by, created_at "
            "FROM document_correction WHERE document_id = :d ORDER BY seq"
        ),
        {"d": document_id},
    ).mappings()
    return [
        Correction(
            id=UUID(str(r["id"])),
            column=str(r["column_kind"]),
            code=str(r["canonical_code"]),
            value=None if r["value"] is None else Decimal(r["value"]),
            reason=str(r["reason"]),
            created_by=UUID(str(r["created_by"])),
            created_at=r["created_at"],
        )
        for r in rows
    ]


def _lines(
    conn: Connection, run: ExtractionRun, corrections: list[Correction]
) -> tuple[list[Line], list[tuple[str, str]]]:
    extracted = {(i.column_kind, i.canonical_code): i for i in documents.run_items(conn, run.id)}
    latest = {(c.column, c.code): c for c in corrections}  # in order: the last one wins
    lines: list[Line] = []
    removed: list[tuple[str, str]] = []
    # Statement order (the chart order: components, then their total), current year first.
    order = {code: n for n, code in enumerate(NODES)}
    for key in sorted(
        set(extracted) | set(latest), key=lambda k: (COLUMNS.index(k[0]), order[k[1]])
    ):
        item = extracted.get(key)
        correction = latest.get(key)
        if correction is not None and correction.value is None:
            if item is not None:
                removed.append(key)
            continue
        if correction is not None and correction.value is not None:
            value = correction.value
        elif item is not None:
            value = item.value
        else:  # pragma: no cover - every key comes from an item or a correction
            continue
        lines.append(
            Line(
                column=key[0],
                code=key[1],
                label=NODES[key[1]].label,
                value=value,
                extracted=None if item is None else item.value,
                correction_id=None if correction is None else correction.id,
                source_ref=None if item is None else item.source_ref,
            )
        )
    return lines, removed


def _statement(document: Document, run: ExtractionRun, lines: list[Line]) -> Statement:
    if run.period_start is None or run.period_end is None or run.schema is None:
        raise ReviewStateError("not_reviewable")  # pragma: no cover - DB check on success
    values = {ln.code: ln.value for ln in lines if ln.column == "current"}
    comparative = {ln.code: ln.value for ln in lines if ln.column == "comparative"}
    return snapshots.build_statement(
        document.entity_id,
        period_start=run.period_start,
        period_end=run.period_end,
        schema=Schema(run.schema),
        complete=bool(run.complete),
        source_kind="xbrl" if document.kind == XBRL else "excel",
        values=values,
        comparative=comparative or None,
    )


def _succeeded_run(conn: Connection, document: Document) -> ExtractionRun | None:
    run = documents.latest_run(conn, document.id)
    return run if run is not None and run.outcome == "succeeded" else None


def review(conn: Connection, document: Document) -> Review | None:
    """The document under review (or as it was when confirmed or rejected), or None if
    no extraction succeeded."""
    run = _succeeded_run(conn, document)
    if run is None:
        return None
    corrections = list_corrections(conn, document.id)
    lines, removed = _lines(conn, run, corrections)
    validation, blocking = documents.validation_report(_statement(document, run, lines))
    token = _token(run, lines, corrections)
    return Review(run, lines, removed, corrections, validation, blocking, token)


def _locked_under_review(conn: Connection, document_id: UUID) -> tuple[Document, ExtractionRun]:
    document = documents.get_document(conn, document_id, lock=True)
    if document is None:  # pragma: no cover - the caller checked access in this transaction
        raise ReviewStateError("not_found")
    if document.status not in UNDER_REVIEW:
        raise ReviewStateError("not_under_review")
    run = _succeeded_run(conn, document)
    if run is None:  # pragma: no cover - under review implies a successful extraction
        raise ReviewStateError("not_under_review")
    return document, run


def add_correction(
    conn: Connection,
    ctx: TenantContext,
    document_id: UUID,
    *,
    column: str,
    code: str,
    value: Decimal | None,
    reason: str,
) -> tuple[Correction, Decimal | None, Review]:
    """Record a correction and move the document to the status its effective statement
    deserves. Returns the correction, the previous effective value and the new review.
    Raises ``UnknownLineError`` (422) and ``ReviewStateError`` (409)."""
    if column not in COLUMNS or code not in NODES:
        raise UnknownLineError(code)
    document, run = _locked_under_review(conn, document_id)
    corrections = list_corrections(conn, document.id)
    if len(corrections) >= MAX_CORRECTIONS:
        raise ReviewStateError("too_many_corrections")
    before = {(ln.column, ln.code): ln.value for ln in _lines(conn, run, corrections)[0]}
    previous = before.get((column, code))
    if previous == value:
        raise ReviewStateError("no_change")
    if value is not None and value.is_zero():
        value = value.copy_abs()  # no negative zero in the database (review M3.1 F-01)
    correction_id = uuid7()
    # The order of the corrections is a per-document sequence assigned under the
    # document lock, not the clock (review M3.4 F-02).
    conn.execute(
        text(
            "INSERT INTO document_correction (id, tenant_id, entity_id, document_id, seq, "
            "column_kind, canonical_code, value, reason, created_by) VALUES (:id, :t, :e, "
            ":d, :seq, :column, :code, :value, :reason, :by)"
        ),
        {
            "id": correction_id,
            "seq": len(corrections) + 1,
            "t": ctx.tenant_id,
            "e": document.entity_id,
            "d": document.id,
            "column": column,
            "code": code,
            "value": value,
            "reason": reason,
            "by": ctx.user_id,
        },
    )
    after = review(conn, document)
    if after is None:  # pragma: no cover - the run exists
        raise ReviewStateError("not_under_review")
    status = "needs_review" if after.blocking else "needs_confirmation"
    if status != document.status:
        documents.set_status(conn, document.id, status)
    inserted = next(c for c in after.corrections if c.id == correction_id)
    return inserted, previous, after


def confirm(
    conn: Connection, ctx: TenantContext, document_id: UUID, *, token: str
) -> tuple[snapshots.Snapshot | None, Review]:
    """Create the snapshot of the effective statement and mark the document confirmed.

    ``token`` is the review token the user saw: if the statement changed since, nothing
    is confirmed (``ReviewStateError("review_changed")``). If the engine now finds
    blocking errors (e.g. a validation that changed after the extraction), the document
    goes back to ``needs_review`` and the snapshot is None: the caller commits that and
    answers 409 (review M3.4 F-04). Raises ``ReviewStateError`` (not in
    ``needs_confirmation``) and ``PeriodConflictError``."""
    document, _ = _locked_under_review(conn, document_id)
    if document.status != "needs_confirmation":
        raise ReviewStateError("not_confirmable")
    current = review(conn, document)
    if current is None:  # pragma: no cover - the run exists
        raise ReviewStateError("not_confirmable")
    if current.token != token:
        raise ReviewStateError("review_changed")
    if current.blocking:
        documents.set_status(conn, document.id, "needs_review")
        return None, current
    sources: dict[tuple[str, str], dict[str, str]] = {}
    for ln in current.lines:
        ref: dict[str, str] = {}
        if ln.correction_id is not None:
            ref["correction_id"] = str(ln.correction_id)
        elif ln.source_ref is not None:
            ref.update(ln.source_ref)
        # Server keys last: a parser's source_ref can never replace them (review S-07).
        ref["document_id"] = str(document.id)
        ref["extraction_run_id"] = str(current.run.id)
        sources[(ln.column, ln.code)] = ref
    try:
        snapshot = snapshots.create_snapshot(
            conn,
            ctx,
            entity_id=document.entity_id,
            statement=_statement(document, current.run, current.lines),
            source_document_id=document.id,
            sources=sources,
        )
    except snapshots.SnapshotRejectedError:  # pragma: no cover - same engine as the review
        documents.set_status(conn, document.id, "needs_review")
        return None, current
    documents.set_status(conn, document.id, "confirmed")
    return snapshot, current


def reject(conn: Connection, document_id: UUID) -> Document:
    """Final rejection of a document under review."""
    document, _ = _locked_under_review(conn, document_id)
    documents.set_status(conn, document.id, "rejected")
    updated = documents.get_document(conn, document.id)
    if updated is None:  # pragma: no cover - locked in this transaction
        raise ReviewStateError("not_found")
    return updated


__all__ = [
    "COLUMNS",
    "Correction",
    "Line",
    "Review",
    "ReviewStateError",
    "UnknownLineError",
    "add_correction",
    "confirm",
    "list_corrections",
    "reject",
    "review",
]
