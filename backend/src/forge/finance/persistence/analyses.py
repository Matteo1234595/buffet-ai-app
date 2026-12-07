"""Engine runs on confirmed snapshots, stored with everything needed to reproduce them.

Each run records the snapshots, the full parameters (canonical JSON and hash), the
formula set, its registry digest and the SHA-256 of the engine sources for that formula
set (FINGERPRINTS.json, FE-13). Results keep the exact engine value; the numeric(28,10)
column is only a query aid.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from functools import cache
from importlib import resources
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from forge.finance.engine.analysis import analyze
from forge.finance.engine.model import Analysis, AnalysisParameters
from forge.finance.persistence import snapshots
from forge.finance.persistence.codec import (
    canonical_hash,
    column_value,
    exact_text,
    parameters_to_json,
)
from forge.platform.authz.context import TenantContext
from forge.platform.ids import uuid7


class SnapshotNotFoundError(LookupError):
    """A snapshot does not exist in this tenant or belongs to another entity."""


@dataclass(frozen=True)
class AnalysisRun:
    id: UUID
    entity_id: UUID
    current_snapshot_id: UUID
    prior_snapshot_id: UUID | None
    parameters: dict[str, Any]
    parameters_hash: str
    formula_set: str
    formula_set_digest: str
    engine_sources_sha256: str
    blocked: bool
    created_by: UUID
    created_at: datetime


@dataclass(frozen=True)
class StoredMetric:
    metric_id: str
    status: str
    value_exact: str | None
    unit: str
    variants: dict[str, str]
    reasons: list[dict[str, str]]
    inputs: list[dict[str, Any]]


@dataclass(frozen=True)
class StoredValidation:
    code: str
    severity: str
    statement: str
    message: str
    refs: list[str]


@cache
def engine_sources_sha256(formula_set: str) -> str:
    """Fingerprint of the engine sources for a formula set (data file of the engine)."""
    raw = resources.files("forge.finance.engine").joinpath("FINGERPRINTS.json").read_text()
    entry = json.loads(raw).get(formula_set)
    if not isinstance(entry, dict) or not isinstance(entry.get("sources_sha256"), str):
        raise RuntimeError(f"No engine fingerprint for {formula_set}")
    return str(entry["sources_sha256"])


def _metric_rows(analysis: Analysis) -> list[dict[str, Any]]:
    rows = []
    for metric_id, result in sorted(analysis.results.items()):
        value = result.value
        rows.append(
            {
                "metric_id": metric_id,
                "status": result.status.value,
                "value_exact": None if value is None else exact_text(value),
                "value": None if value is None else column_value(value),
                "unit": result.unit.value,
                "variants": json.dumps(dict(sorted(result.variants.items()))),
                "reasons": json.dumps(
                    [{"code": r.code, "message": r.message} for r in result.reasons]
                ),
                "inputs": json.dumps(
                    [
                        {
                            "ref": i.ref,
                            "period": i.period,
                            "value": None if i.value is None else exact_text(i.value),
                        }
                        for i in result.inputs
                    ]
                ),
            }
        )
    return rows


def _load_for_entity(
    conn: Connection, entity_id: UUID, snapshot_id: UUID
) -> tuple[snapshots.Snapshot, Any]:
    snapshot = snapshots.get_snapshot(conn, snapshot_id)
    if snapshot is None or snapshot.entity_id != entity_id:
        raise SnapshotNotFoundError(str(snapshot_id))
    return snapshot, snapshots.load_statement(conn, snapshot)


def run_analysis(
    conn: Connection,
    ctx: TenantContext,
    *,
    entity_id: UUID,
    current_snapshot_id: UUID,
    prior_snapshot_id: UUID | None,
    params: AnalysisParameters,
) -> AnalysisRun:
    """Run the engine and store the run. Blocking validation errors are stored too:
    the run is a record of what the engine said, including that nothing is computable."""
    _, current = _load_for_entity(conn, entity_id, current_snapshot_id)
    prior = None
    if prior_snapshot_id is not None:
        _, prior = _load_for_entity(conn, entity_id, prior_snapshot_id)
    analysis = analyze(current, prior, params)
    parameters = parameters_to_json(params)
    run_id = uuid7()
    conn.execute(
        text(
            "INSERT INTO analysis_run (id, tenant_id, entity_id, current_snapshot_id, "
            "prior_snapshot_id, parameters, parameters_hash, formula_set, formula_set_digest, "
            "engine_sources_sha256, blocked, created_by) VALUES (:id, :t, :e, :cur, :prior, "
            "CAST(:params AS jsonb), :phash, :fs, :digest, :src, :blocked, :by)"
        ),
        {
            "id": run_id,
            "t": ctx.tenant_id,
            "e": entity_id,
            "cur": current_snapshot_id,
            "prior": prior_snapshot_id,
            "params": json.dumps(parameters, sort_keys=True),
            "phash": canonical_hash(parameters),
            "fs": analysis.formula_set,
            "digest": analysis.formula_set_digest,
            "src": engine_sources_sha256(analysis.formula_set),
            "blocked": analysis.validation.blocking,
            "by": ctx.user_id,
        },
    )
    conn.execute(
        text(
            "INSERT INTO metric_value (tenant_id, analysis_id, metric_id, status, value_exact, "
            "value, unit, variants, reasons, inputs) VALUES (:t, :a, :metric_id, :status, "
            ":value_exact, :value, :unit, CAST(:variants AS jsonb), CAST(:reasons AS jsonb), "
            "CAST(:inputs AS jsonb))"
        ),
        [{"t": ctx.tenant_id, "a": run_id, **row} for row in _metric_rows(analysis)],
    )
    items = analysis.validation.items
    if items:
        conn.execute(
            text(
                "INSERT INTO validation_item (tenant_id, analysis_id, ordinal, code, severity, "
                "statement, message, refs) VALUES (:t, :a, :n, :code, :severity, :statement, "
                ":message, CAST(:refs AS jsonb))"
            ),
            [
                {
                    "t": ctx.tenant_id,
                    "a": run_id,
                    "n": n,
                    "code": item.code,
                    "severity": item.severity,
                    "statement": item.statement,
                    "message": item.message,
                    "refs": json.dumps(list(item.refs)),
                }
                for n, item in enumerate(items)
            ],
        )
    run = get_run(conn, run_id)
    if run is None:  # pragma: no cover - inserted in this transaction
        raise RuntimeError("analysis not readable after insert")
    return run


_RUN_COLUMNS = (
    "id, entity_id, current_snapshot_id, prior_snapshot_id, parameters, parameters_hash, "
    "formula_set, formula_set_digest, engine_sources_sha256, blocked, created_by, created_at"
)


def _to_run(row: Any) -> AnalysisRun:
    prior = row["prior_snapshot_id"]
    return AnalysisRun(
        id=UUID(str(row["id"])),
        entity_id=UUID(str(row["entity_id"])),
        current_snapshot_id=UUID(str(row["current_snapshot_id"])),
        prior_snapshot_id=None if prior is None else UUID(str(prior)),
        parameters=dict(row["parameters"]),
        parameters_hash=str(row["parameters_hash"]),
        formula_set=str(row["formula_set"]),
        formula_set_digest=str(row["formula_set_digest"]),
        engine_sources_sha256=str(row["engine_sources_sha256"]),
        blocked=bool(row["blocked"]),
        created_by=UUID(str(row["created_by"])),
        created_at=row["created_at"],
    )


def get_run(conn: Connection, run_id: UUID) -> AnalysisRun | None:
    row = (
        conn.execute(
            text(f"SELECT {_RUN_COLUMNS} FROM analysis_run WHERE id = :id"),  # noqa: S608  # nosec B608
            {"id": run_id},
        )
        .mappings()
        .first()
    )
    return _to_run(row) if row else None


def list_runs(conn: Connection, entity_id: UUID, limit: int) -> list[AnalysisRun]:
    rows = conn.execute(
        text(
            f"SELECT {_RUN_COLUMNS} FROM analysis_run WHERE entity_id = :e "  # noqa: S608  # nosec B608
            "ORDER BY created_at DESC, id DESC LIMIT :limit"
        ),
        {"e": entity_id, "limit": limit},
    ).mappings()
    return [_to_run(r) for r in rows]


def run_metrics(conn: Connection, run_id: UUID) -> list[StoredMetric]:
    rows = conn.execute(
        text(
            "SELECT metric_id, status, value_exact, unit, variants, reasons, inputs "
            "FROM metric_value WHERE analysis_id = :a ORDER BY metric_id"
        ),
        {"a": run_id},
    ).mappings()
    return [
        StoredMetric(
            metric_id=str(r["metric_id"]),
            status=str(r["status"]),
            value_exact=r["value_exact"],
            unit=str(r["unit"]),
            variants=dict(r["variants"]),
            reasons=list(r["reasons"]),
            inputs=list(r["inputs"]),
        )
        for r in rows
    ]


def run_validation(conn: Connection, run_id: UUID) -> list[StoredValidation]:
    rows = conn.execute(
        text(
            "SELECT code, severity, statement, message, refs FROM validation_item "
            "WHERE analysis_id = :a ORDER BY ordinal"
        ),
        {"a": run_id},
    ).mappings()
    return [
        StoredValidation(
            code=str(r["code"]),
            severity=str(r["severity"]),
            statement=str(r["statement"]),
            message=str(r["message"]),
            refs=list(r["refs"]),
        )
        for r in rows
    ]


def exact_decimal(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)
