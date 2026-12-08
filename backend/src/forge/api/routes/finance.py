"""Confirmed statements and engine analyses (M3.1).

Access follows the entity: reading needs read access to the entity, creating needs write
access. Unknown or invisible resources are 404, as everywhere else (ADR-013).
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import Connection, Engine

from forge.api.deps import EngineDep, TenantDep, deny
from forge.api.errors import problem
from forge.api.schemas import (
    AnalysisCreate,
    AnalysisOut,
    AnalysisSummaryOut,
    InputOut,
    ManualStatementCreate,
    MetricOut,
    ReasonOut,
    SnapshotDetailOut,
    SnapshotOut,
    ValidationOut,
)
from forge.finance.engine import FORMULA_SET
from forge.finance.engine.chart import Schema
from forge.finance.engine.model import AnalysisParameters
from forge.finance.engine.registry import REGISTRY
from forge.finance.persistence import analyses, snapshots
from forge.finance.persistence.codec import amount_text, parameters_from_json
from forge.platform.audit.service import record_event
from forge.platform.authz.context import TenantContext
from forge.platform.db import tenant_transaction
from forge.platform.entities import service as entities

router = APIRouter(prefix="/api/v1", tags=["finance"])
# Registered only in development and test (api.app): structured input that bypasses
# document ingestion must never be reachable in staging or production.
manual_router = APIRouter(prefix="/api/v1", tags=["finance-dev"])
security_log = logging.getLogger("forge.security")
INTEGRITY_PROBLEM = "urn:forge:problem:snapshot-integrity"


def _audit(
    conn: Connection,
    ctx: TenantContext,
    *,
    action: str,
    target_type: str,
    target_id: UUID,
    payload: dict[str, Any],
) -> None:
    record_event(
        conn,
        tenant_id=ctx.tenant_id,
        actor_type="user",
        actor_id=str(ctx.user_id),
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        payload=payload,
    )


def _snapshot_out(s: snapshots.Snapshot) -> SnapshotOut:
    return SnapshotOut(
        id=s.id,
        entity_id=s.entity_id,
        period_start=s.period_start,
        period_end=s.period_end,
        version=s.version,
        schema_=s.schema,
        complete=s.complete,
        source_kind=s.source_kind,
        content_hash=s.content_hash,
        confirmed_by=s.confirmed_by,
        confirmed_at=s.confirmed_at,
    )


def _summary(run: analyses.AnalysisRun) -> AnalysisSummaryOut:
    return AnalysisSummaryOut(
        id=run.id,
        entity_id=run.entity_id,
        current_snapshot_id=run.current_snapshot_id,
        prior_snapshot_id=run.prior_snapshot_id,
        formula_set=run.formula_set,
        formula_set_digest=run.formula_set_digest,
        engine_sources_sha256=run.engine_sources_sha256,
        parameters_hash=run.parameters_hash,
        blocked=run.blocked,
        created_by=run.created_by,
        created_at=run.created_at,
    )


def _unprocessable(detail: str, **extra: Any) -> JSONResponse:
    return problem(422, detail, **extra)


@manual_router.post("/entities/{entity_id}/snapshots", status_code=201, response_model=None)
def create_manual_snapshot(
    entity_id: UUID, body: ManualStatementCreate, engine: EngineDep, ctx: TenantDep
) -> SnapshotOut | JSONResponse:
    try:
        statement = snapshots.build_statement(
            entity_id,
            period_start=body.period_start,
            period_end=body.period_end,
            schema=Schema(body.schema_),
            complete=body.complete,
            source_kind="manual",
            values={k: Decimal(v) for k, v in body.values.items()},
            comparative=None
            if body.comparative is None
            else {k: Decimal(v) for k, v in body.comparative.items()},
        )
    except (TypeError, ValueError):
        # Unknown canonical code or inverted period. The message names no value (C4).
        return _unprocessable("Prospetto non valido: codici o periodo non ammessi")
    created = None
    try:
        # Errors raised inside the transaction roll it back: no partial effect.
        with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
            level = entities.access_level(conn, ctx, entity_id)
            entity = entities.get_entity(conn, entity_id) if level else None
            if entity is None:
                raise HTTPException(status_code=404)
            if level == "write":
                created = snapshots.create_snapshot(
                    conn,
                    ctx,
                    entity_id=entity_id,
                    statement=statement,
                )
                _audit(
                    conn,
                    ctx,
                    action="snapshot.create",
                    target_type="statement_snapshot",
                    target_id=created.id,
                    payload={
                        "entity_id": str(entity_id),
                        "period_end": created.period_end.isoformat(),
                        "version": created.version,
                        "source_kind": created.source_kind,
                        "content_hash": created.content_hash,
                    },
                )
    except snapshots.PeriodConflictError:
        return _unprocessable(
            "Il periodo si sovrappone a un altro esercizio già registrato per l'azienda"
        )
    except snapshots.SnapshotRejectedError as exc:
        return _unprocessable(
            "Il prospetto ha errori di validazione bloccanti",
            validation=[
                {
                    "code": i.code,
                    "severity": i.severity,
                    "statement": i.statement,
                    "message": i.message,
                    "refs": list(i.refs),
                }
                for i in exc.items
            ],
        )
    if created is None:
        deny(engine, ctx, "entity.write", str(entity_id))
    return _snapshot_out(created)


@router.get("/entities/{entity_id}/snapshots")
def list_snapshots(
    entity_id: UUID,
    engine: EngineDep,
    ctx: TenantDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[SnapshotOut]:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        if entities.access_level(conn, ctx, entity_id) is None:
            raise HTTPException(status_code=404)
        return [_snapshot_out(s) for s in snapshots.list_snapshots(conn, entity_id, limit)]


@router.get("/snapshots/{snapshot_id}")
def get_snapshot(snapshot_id: UUID, engine: EngineDep, ctx: TenantDep) -> SnapshotDetailOut:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        snap = snapshots.get_snapshot(conn, snapshot_id)
        if snap is None or entities.access_level(conn, ctx, snap.entity_id) is None:
            raise HTTPException(status_code=404)
        values = snapshots.snapshot_values(conn, snapshot_id)
        sources = snapshots.snapshot_sources(conn, snapshot_id)
    base = _snapshot_out(snap).model_dump()
    return SnapshotDetailOut(
        **base,
        values={k: amount_text(v) for k, v in values["current"].items()},
        comparative={k: amount_text(v) for k, v in values["comparative"].items()} or None,
        sources={k: {n: str(x) for n, x in v.items()} for k, v in sources.items()},
    )


@router.post("/entities/{entity_id}/analyses", status_code=201, response_model=None)
def create_analysis(
    entity_id: UUID, body: AnalysisCreate, engine: EngineDep, ctx: TenantDep
) -> AnalysisOut | JSONResponse:
    if body.prior_snapshot_id == body.current_snapshot_id:
        return _unprocessable("Esercizio corrente e precedente devono essere snapshot diversi")
    try:
        params = parameters_from_json(body.parameters.model_dump())
    except (TypeError, ValueError):
        return _unprocessable("Parametri di analisi fuori dai limiti ammessi")
    out: AnalysisOut | None = None
    try:
        out = _create_analysis(engine, ctx, entity_id, body, params)
    except snapshots.SnapshotIntegrityError:
        # Stored values no longer match the hash recorded at confirmation: a numeric
        # integrity incident (SECURITY §7). Nothing is computed; no value is reported.
        security_log.error(
            "snapshot integrity check failed",
            extra={
                "event": "security.snapshot_integrity",
                "tenant_id": str(ctx.tenant_id),
                "entity_id": str(entity_id),
            },
        )
        return problem(
            500,
            "Integrità dei dati dello snapshot non verificata: analisi non eseguita",
            type=INTEGRITY_PROBLEM,
        )
    if out is None:
        deny(engine, ctx, "entity.write", str(entity_id))
    return out


def _create_analysis(
    engine: Engine,
    ctx: TenantContext,
    entity_id: UUID,
    body: AnalysisCreate,
    params: AnalysisParameters,
) -> AnalysisOut | None:
    """The run and its audit event in one transaction; None without write access."""
    out: AnalysisOut | None = None
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        level = entities.access_level(conn, ctx, entity_id)
        if level is None:
            raise HTTPException(status_code=404)
        if level == "write":
            try:
                run = analyses.run_analysis(
                    conn,
                    ctx,
                    entity_id=entity_id,
                    current_snapshot_id=body.current_snapshot_id,
                    prior_snapshot_id=body.prior_snapshot_id,
                    params=params,
                )
            except analyses.SnapshotNotFoundError as exc:
                raise HTTPException(status_code=404) from exc
            _audit(
                conn,
                ctx,
                action="analysis.create",
                target_type="analysis_run",
                target_id=run.id,
                payload={
                    "entity_id": str(entity_id),
                    "current_snapshot_id": str(run.current_snapshot_id),
                    "prior_snapshot_id": None
                    if run.prior_snapshot_id is None
                    else str(run.prior_snapshot_id),
                    "formula_set": run.formula_set,
                    "parameters_hash": run.parameters_hash,
                    "blocked": run.blocked,
                },
            )
            out = _analysis_out(conn, run)
    return out


@router.get("/entities/{entity_id}/analyses")
def list_analyses(
    entity_id: UUID,
    engine: EngineDep,
    ctx: TenantDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AnalysisSummaryOut]:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        if entities.access_level(conn, ctx, entity_id) is None:
            raise HTTPException(status_code=404)
        return [_summary(r) for r in analyses.list_runs(conn, entity_id, limit)]


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: UUID, engine: EngineDep, ctx: TenantDep) -> AnalysisOut:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        run = analyses.get_run(conn, analysis_id)
        if run is None or entities.access_level(conn, ctx, run.entity_id) is None:
            raise HTTPException(status_code=404)
        return _analysis_out(conn, run)


def _analysis_out(conn: Connection, run: analyses.AnalysisRun) -> AnalysisOut:
    results = []
    # Names and formulas come from the registry of the run's formula set only.
    registry = REGISTRY if run.formula_set == FORMULA_SET else {}
    for m in analyses.run_metrics(conn, run.id):
        definition = registry.get(m.metric_id)
        results.append(
            MetricOut(
                metric_id=m.metric_id,
                name=definition.name_it if definition else m.metric_id,
                formula=definition.formula if definition else "",
                status=m.status,
                value=m.value_exact,
                unit=m.unit,
                variants=m.variants,
                reasons=[ReasonOut(**r) for r in m.reasons],
                inputs=[InputOut(**i) for i in m.inputs],
            )
        )
    return AnalysisOut(
        **_summary(run).model_dump(),
        parameters=run.parameters,
        validation=[ValidationOut(**v.__dict__) for v in analyses.run_validation(conn, run.id)],
        results=results,
    )
