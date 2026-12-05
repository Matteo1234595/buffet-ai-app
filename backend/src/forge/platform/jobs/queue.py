"""Enqueue, claim and settle jobs.

Claiming crosses tenants (a worker serves all of them) and therefore uses the
``forge_claim_job`` SECURITY DEFINER function. Processing always happens inside a
tenant transaction bound to the job's tenant.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from forge.platform.db import system_transaction, tenant_transaction
from forge.platform.ids import uuid7

logger = logging.getLogger(__name__)
_MAX_ERROR_LEN = 500


@dataclass(frozen=True)
class ClaimedJob:
    id: UUID
    tenant_id: UUID
    kind: str
    payload: dict[str, Any]
    attempts: int


JobHandler = Callable[[Connection, ClaimedJob], None]


def enqueue(
    conn: Connection,
    *,
    tenant_id: UUID,
    kind: str,
    payload: Mapping[str, Any] | None = None,
    idempotency_key: str | None = None,
    max_attempts: int = 5,
) -> UUID:
    """Insert a job in the current tenant transaction; idempotent on ``idempotency_key``."""
    inserted = conn.execute(
        text(
            """
            INSERT INTO job (id, tenant_id, kind, payload, idempotency_key, max_attempts)
            VALUES (:id, :tenant_id, :kind, CAST(:payload AS jsonb), :key, :max_attempts)
            ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
            RETURNING id
            """
        ),
        {
            "id": uuid7(),
            "tenant_id": tenant_id,
            "kind": kind,
            "payload": json.dumps(dict(payload or {})),
            "key": idempotency_key,
            "max_attempts": max_attempts,
        },
    ).scalar_one_or_none()
    if inserted is not None:
        return UUID(str(inserted))
    existing = conn.execute(
        text("SELECT id FROM job WHERE idempotency_key = :key"), {"key": idempotency_key}
    ).scalar_one()
    return UUID(str(existing))


def claim(engine: Engine, worker_id: str, kinds: list[str]) -> ClaimedJob | None:
    with system_transaction(engine) as conn:
        row = (
            conn.execute(
                text("SELECT * FROM forge_claim_job(:worker, :kinds)"),
                {"worker": worker_id, "kinds": kinds},
            )
            .mappings()
            .first()
        )
    if row is None:
        return None
    return ClaimedJob(
        id=UUID(str(row["id"])),
        tenant_id=UUID(str(row["tenant_id"])),
        kind=str(row["kind"]),
        payload=dict(row["payload"]),
        attempts=int(row["attempts"]),
    )


def run_once(engine: Engine, worker_id: str, handlers: Mapping[str, JobHandler]) -> bool:
    """Claim and process one job. Returns False when no job was available."""
    job = claim(engine, worker_id, list(handlers))
    if job is None:
        return False
    log_extra = {"job_id": str(job.id), "job_kind": job.kind, "tenant_id": str(job.tenant_id)}
    try:
        with tenant_transaction(engine, job.tenant_id) as conn:
            handlers[job.kind](conn, job)
            conn.execute(
                text(
                    "UPDATE job SET status = 'succeeded', locked_by = NULL, locked_at = NULL, "
                    "last_error = NULL, updated_at = now() WHERE id = :id"
                ),
                {"id": job.id},
            )
    except Exception as exc:
        logger.warning("job failed", extra=log_extra, exc_info=True)
        error = f"{type(exc).__name__}"[:_MAX_ERROR_LEN]
        with tenant_transaction(engine, job.tenant_id) as conn:
            conn.execute(
                text(
                    """
                    UPDATE job
                       SET status = CASE WHEN attempts >= max_attempts THEN 'failed'
                                         ELSE 'queued' END,
                           run_after = now() + make_interval(secs => least(300, 2 ^ attempts)),
                           locked_by = NULL, locked_at = NULL,
                           last_error = :error, updated_at = now()
                     WHERE id = :id
                    """
                ),
                {"id": job.id, "error": error},
            )
        return True
    logger.info("job succeeded", extra=log_extra)
    return True
