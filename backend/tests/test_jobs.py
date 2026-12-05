"""Job queue: idempotent enqueue, claim, retry, tenant isolation (ISO-06)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from forge.platform.db import tenant_transaction
from forge.platform.jobs.queue import ClaimedJob, claim, enqueue, run_once


def _tenant(admin: Any) -> uuid.UUID:
    tid = uuid.uuid4()
    admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'FORGE-TEST jobs')", (tid,))
    return tid


def _kind() -> str:
    return f"test.k{uuid.uuid4().hex[:10]}"


def _status(admin: Any, job_id: uuid.UUID) -> tuple[str, int]:
    row = admin.execute("SELECT status, attempts FROM job WHERE id = %s", (job_id,)).fetchone()
    return str(row[0]), int(row[1])


def test_enqueue_is_idempotent(admin: Any, engine: Engine, worker_engine: Engine) -> None:
    tid = _tenant(admin)
    kind = _kind()
    with tenant_transaction(engine, tid) as conn:
        first = enqueue(conn, tenant_id=tid, kind=kind, payload={"x": 1}, idempotency_key="k1")
        second = enqueue(conn, tenant_id=tid, kind=kind, payload={"x": 2}, idempotency_key="k1")
        other = enqueue(conn, tenant_id=tid, kind=kind, idempotency_key="k2")
    assert first == second != other


def test_claim_and_succeed(admin: Any, engine: Engine, worker_engine: Engine) -> None:
    tid = _tenant(admin)
    kind = _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=kind, payload={"n": 7})
    seen: list[ClaimedJob] = []

    def handler(conn: Connection, job: ClaimedJob) -> None:
        seen.append(job)

    assert run_once(worker_engine, "w1", {kind: handler}) is True
    assert seen[0].payload == {"n": 7} and seen[0].tenant_id == tid
    assert _status(admin, job_id) == ("succeeded", 1)
    assert run_once(worker_engine, "w1", {kind: handler}) is False


def test_failure_retries_then_fails(admin: Any, engine: Engine, worker_engine: Engine) -> None:
    tid = _tenant(admin)
    kind = _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=kind, max_attempts=2)

    def boom(conn: Connection, job: ClaimedJob) -> None:
        raise RuntimeError("synthetic failure with FORGE-TEST data")

    assert run_once(worker_engine, "w1", {kind: boom})
    assert _status(admin, job_id) == ("queued", 1)
    admin.execute("UPDATE job SET run_after = now() WHERE id = %s", (job_id,))
    assert run_once(worker_engine, "w1", {kind: boom})
    assert _status(admin, job_id) == ("failed", 2)
    error = admin.execute("SELECT last_error FROM job WHERE id = %s", (job_id,)).fetchone()
    assert error == ("RuntimeError",)  # exception message (possible data) is not stored


def test_job_not_ready_is_not_claimed(admin: Any, engine: Engine, worker_engine: Engine) -> None:
    tid = _tenant(admin)
    kind = _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=kind)
    admin.execute("UPDATE job SET run_after = now() + interval '1 hour' WHERE id = %s", (job_id,))
    assert claim(worker_engine, "w1", [kind]) is None


@pytest.mark.isolation
def test_iso06_job_runs_only_in_its_tenant(
    admin: Any, engine: Engine, worker_engine: Engine
) -> None:
    a, b = _tenant(admin), _tenant(admin)
    user = uuid.uuid4()
    admin.execute(
        "INSERT INTO app_user (id, idp_subject) VALUES (%s, %s)", (user, f"FORGE-TEST-{user}")
    )
    admin.execute(
        "INSERT INTO entity (id, tenant_id, legal_name, fiscal_year_end, created_by) "
        "VALUES (%s, %s, %s, '12-31', %s)",
        (uuid.uuid4(), b, "FORGE-TEST di B", user),
    )
    kind = _kind()
    with tenant_transaction(engine, a) as conn:
        enqueue(conn, tenant_id=a, kind=kind)
    observed: dict[str, Any] = {}

    def handler(conn: Connection, job: ClaimedJob) -> None:
        observed["entities"] = conn.execute(text("SELECT count(*) FROM entity")).scalar_one()
        observed["tenants"] = list(conn.execute(text("SELECT id FROM tenant")).scalars())

    assert run_once(worker_engine, "w1", {kind: handler})
    assert observed == {"entities": 0, "tenants": [a]}


def test_api_role_cannot_claim_jobs(admin: Any, engine: Engine) -> None:
    """Review F-04: only forge_worker may claim jobs across tenants."""
    tid, kind = _tenant(admin), _kind()
    with tenant_transaction(engine, tid) as conn:
        enqueue(conn, tenant_id=tid, kind=kind, payload={}, idempotency_key="k")
    with pytest.raises(DBAPIError, match="permission denied"):
        claim(engine, "api", [kind])
