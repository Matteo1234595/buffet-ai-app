"""Confirmed statement snapshots (immutable, versioned per fiscal period).

A snapshot is written only if the engine finds no blocking validation error in it
(V-01…V-05, V-07, V-08a on the single statement): the engine is the only validator.
Correcting a statement means creating a new version, never updating a row.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from forge.finance.engine.analysis import analyze
from forge.finance.engine.chart import Schema
from forge.finance.engine.model import AnalysisParameters, SourceKind, Statement, ValidationItem
from forge.finance.persistence.codec import canonical_hash, statement_content
from forge.platform.authz.context import TenantContext
from forge.platform.ids import uuid7


class SnapshotRejectedError(Exception):
    """The statement has blocking validation errors and cannot be confirmed."""

    def __init__(self, items: tuple[ValidationItem, ...]) -> None:
        super().__init__("blocking validation errors")
        self.items = items


class PeriodConflictError(ValueError):
    """The period overlaps a different period already registered for the entity."""


class SnapshotIntegrityError(RuntimeError):
    """Stored values no longer match the content hash recorded at confirmation."""


@dataclass(frozen=True)
class Snapshot:
    id: UUID
    entity_id: UUID
    fiscal_period_id: UUID
    period_start: date
    period_end: date
    version: int
    schema: str
    complete: bool
    source_kind: str
    content_hash: str
    confirmed_by: UUID
    confirmed_at: datetime


_SELECT = """
    SELECT s.id, s.entity_id, s.fiscal_period_id, p.start_date, p.end_date, s.version,
           s.schema, s.complete, s.source_kind, s.content_hash, s.confirmed_by,
           s.confirmed_at
      FROM statement_snapshot s
      JOIN fiscal_period p ON p.id = s.fiscal_period_id AND p.tenant_id = s.tenant_id
"""


def _to_snapshot(row: Any) -> Snapshot:
    return Snapshot(
        id=UUID(str(row["id"])),
        entity_id=UUID(str(row["entity_id"])),
        fiscal_period_id=UUID(str(row["fiscal_period_id"])),
        period_start=row["start_date"],
        period_end=row["end_date"],
        version=int(row["version"]),
        schema=str(row["schema"]),
        complete=bool(row["complete"]),
        source_kind=str(row["source_kind"]),
        content_hash=str(row["content_hash"]),
        confirmed_by=UUID(str(row["confirmed_by"])),
        confirmed_at=row["confirmed_at"],
    )


def build_statement(
    entity_id: UUID,
    *,
    period_start: date,
    period_end: date,
    schema: Schema,
    complete: bool,
    source_kind: SourceKind,
    values: dict[str, Decimal],
    comparative: dict[str, Decimal] | None,
) -> Statement:
    """Raises ``TypeError``/``ValueError`` for unknown codes, out-of-contract amounts or a
    period of 24 months or more (the limit of ``fiscal_period``)."""
    if period_too_long(period_start, period_end):
        raise ValueError("fiscal period too long")
    return Statement(
        entity_ref=str(entity_id),
        period_start=period_start,
        period_end=period_end,
        schema=schema,
        source_kind=source_kind,
        complete=complete,
        values=_canonical_zeros(values),
        # An empty comparative column is no comparative column: one canonical form.
        comparative=_canonical_zeros(comparative) if comparative else None,
    )


MAX_PERIOD_MONTHS = 24


def period_too_long(period_start: date, period_end: date) -> bool:
    """True for a period of ``MAX_PERIOD_MONTHS`` or more (the limit of ``fiscal_period``)."""
    return period_end >= _add_months(period_start, MAX_PERIOD_MONTHS)


def _add_months(start: date, months: int) -> date:
    """Same arithmetic as PostgreSQL ``date + interval 'n months'`` (day clamped)."""
    total = start.month - 1 + months
    year, month = start.year + total // 12, total % 12 + 1
    day = start.day
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def _canonical_zeros(values: dict[str, Decimal]) -> dict[str, Decimal]:
    """``-0`` becomes ``0``: the database stores no negative zero (review M3.1 F-01)."""
    return {k: v.copy_abs() if v.is_zero() else v for k, v in values.items()}


def create_snapshot(
    conn: Connection,
    ctx: TenantContext,
    *,
    entity_id: UUID,
    statement: Statement,
    source_document_id: UUID | None = None,
    sources: dict[tuple[str, str], dict[str, str]] | None = None,
) -> Snapshot:
    """Periods are not tied to the entity's current fiscal year end: a short year is
    exactly what a change of year end produces (V-07 warns about it). What is refused is
    a period that overlaps a different, already registered period of the same entity.

    ``sources`` maps (column, code) to the lineage of each value (document, extracted
    item or correction), stored in ``line_item_value.source_ref``."""
    report = analyze(statement, None, AnalysisParameters()).validation
    if report.blocking:
        raise SnapshotRejectedError(report.items)
    # Serialise period and version allocation per entity (also concurrent confirmations).
    # NO KEY UPDATE: does not block foreign-key checks of other transactions.
    conn.execute(
        text("SELECT 1 FROM entity WHERE id = :e FOR NO KEY UPDATE"), {"e": entity_id}
    ).scalar_one()
    overlapping = conn.execute(
        text(
            "SELECT count(*) FROM fiscal_period WHERE entity_id = :e "
            "AND start_date <= :end AND end_date >= :start "
            "AND NOT (start_date = :start AND end_date = :end)"
        ),
        {"e": entity_id, "start": statement.period_start, "end": statement.period_end},
    ).scalar_one()
    if overlapping:
        raise PeriodConflictError("the period overlaps another period of the entity")

    conn.execute(
        text(
            "INSERT INTO fiscal_period (id, tenant_id, entity_id, start_date, end_date) "
            "VALUES (:id, :t, :e, :start, :end) "
            "ON CONFLICT (tenant_id, entity_id, end_date) DO NOTHING"
        ),
        {
            "id": uuid7(),
            "t": ctx.tenant_id,
            "e": entity_id,
            "start": statement.period_start,
            "end": statement.period_end,
        },
    )
    period = (
        conn.execute(
            text(
                "SELECT id, start_date FROM fiscal_period WHERE entity_id = :e AND end_date = :end"
            ),
            {"e": entity_id, "end": statement.period_end},
        )
        .mappings()
        .one()
    )
    if period["start_date"] != statement.period_start:
        raise PeriodConflictError("a period with the same end and a different start exists")
    version = conn.execute(
        text(
            "SELECT coalesce(max(version), 0) + 1 FROM statement_snapshot "
            "WHERE fiscal_period_id = :p"
        ),
        {"p": period["id"]},
    ).scalar_one()

    snapshot_id = uuid7()
    content_hash = canonical_hash(statement_content(statement, str(entity_id)))
    conn.execute(
        text(
            "INSERT INTO statement_snapshot (id, tenant_id, entity_id, fiscal_period_id, "
            "version, schema, complete, source_kind, source_document_id, content_hash, "
            "confirmed_by) VALUES (:id, :t, :e, :p, :v, :schema, :complete, :kind, :doc, "
            ":hash, :by)"
        ),
        {
            "id": snapshot_id,
            "t": ctx.tenant_id,
            "e": entity_id,
            "p": period["id"],
            "v": version,
            "schema": statement.schema.value,
            "complete": statement.complete,
            "kind": statement.source_kind,
            "doc": source_document_id,
            "hash": content_hash,
            "by": ctx.user_id,
        },
    )
    rows = [
        {
            "column": column,
            "code": code,
            "value": value,
            "ref": None
            if sources is None or (column, code) not in sources
            else json.dumps(sources[(column, code)], sort_keys=True),
        }
        for column, mapping in (
            ("current", statement.values),
            ("comparative", statement.comparative or {}),
        )
        for code, value in mapping.items()
    ]
    if rows:
        conn.execute(
            text(
                "INSERT INTO line_item_value (tenant_id, entity_id, snapshot_id, column_kind, "
                "canonical_code, value, source_ref) VALUES (:t, :e, :s, :column, :code, "
                ":value, CAST(:ref AS jsonb))"
            ),
            [{"t": ctx.tenant_id, "e": entity_id, "s": snapshot_id, **row} for row in rows],
        )
    snapshot = get_snapshot(conn, snapshot_id)
    if snapshot is None:  # pragma: no cover - inserted in this transaction
        raise RuntimeError("snapshot not readable after insert")
    return snapshot


def get_snapshot(conn: Connection, snapshot_id: UUID) -> Snapshot | None:
    row = conn.execute(text(_SELECT + " WHERE s.id = :id"), {"id": snapshot_id}).mappings().first()
    return _to_snapshot(row) if row else None


def list_snapshots(conn: Connection, entity_id: UUID, limit: int = 50) -> list[Snapshot]:
    rows = conn.execute(
        text(
            _SELECT + " WHERE s.entity_id = :e ORDER BY p.end_date DESC, s.version DESC, s.id "
            "LIMIT :limit"
        ),
        {"e": entity_id, "limit": limit},
    ).mappings()
    return [_to_snapshot(r) for r in rows]


def snapshot_values(conn: Connection, snapshot_id: UUID) -> dict[str, dict[str, Decimal]]:
    rows = conn.execute(
        text(
            "SELECT column_kind, canonical_code, value FROM line_item_value "
            "WHERE snapshot_id = :s ORDER BY column_kind, canonical_code"
        ),
        {"s": snapshot_id},
    ).mappings()
    out: dict[str, dict[str, Decimal]] = {"current": {}, "comparative": {}}
    for row in rows:
        out[str(row["column_kind"])][str(row["canonical_code"])] = Decimal(row["value"])
    return out


def snapshot_sources(conn: Connection, snapshot_id: UUID) -> dict[str, dict[str, Any]]:
    """Lineage of each confirmed value, keyed ``"<column>:<code>"`` (rows without one are
    left out: manual development input has none)."""
    rows = conn.execute(
        text(
            "SELECT column_kind, canonical_code, source_ref FROM line_item_value "
            "WHERE snapshot_id = :s AND source_ref IS NOT NULL"
        ),
        {"s": snapshot_id},
    ).mappings()
    return {f"{r['column_kind']}:{r['canonical_code']}": dict(r["source_ref"]) for r in rows}


def load_statement(conn: Connection, snapshot: Snapshot) -> Statement:
    """Rebuild the engine statement and check it against the recorded content hash."""
    values = snapshot_values(conn, snapshot.id)
    statement = build_statement(
        snapshot.entity_id,
        period_start=snapshot.period_start,
        period_end=snapshot.period_end,
        schema=Schema(snapshot.schema),
        complete=snapshot.complete,
        source_kind=snapshot.source_kind,  # type: ignore[arg-type]
        values=values["current"],
        comparative=values["comparative"] or None,
    )
    if canonical_hash(statement_content(statement, str(snapshot.entity_id))) != (
        snapshot.content_hash
    ):
        raise SnapshotIntegrityError("snapshot content does not match its hash")
    return statement


__all__ = [
    "PeriodConflictError",
    "Snapshot",
    "SnapshotIntegrityError",
    "SnapshotRejectedError",
    "build_statement",
    "create_snapshot",
    "get_snapshot",
    "list_snapshots",
    "load_statement",
    "snapshot_sources",
    "snapshot_values",
]
