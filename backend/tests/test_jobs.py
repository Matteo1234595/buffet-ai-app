"""Job queue: idempotent enqueue, claim, retry, tenant isolation (ISO-06)."""

from __future__ import annotations

import uuid
from typing import Any, cast

import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from forge import worker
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


def test_interrupted_job_is_taken_back_after_its_lease(
    admin: Any, engine: Engine, worker_engine: Engine
) -> None:
    """Review M3 closing F-02: a worker killed mid-job leaves it ``running``; once the
    lease has expired another worker runs it again, counting the attempt."""
    tid, kind = _tenant(admin), _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=kind, max_attempts=3)
    assert claim(worker_engine, "w-killed", [kind]) is not None  # the worker dies here
    assert _status(admin, job_id) == ("running", 1)
    assert claim(worker_engine, "w2", [kind]) is None  # lease still valid

    admin.execute(
        "UPDATE job SET locked_at = now() - interval '6 minutes' WHERE id = %s", (job_id,)
    )
    taken = claim(worker_engine, "w2", [kind])
    assert taken is not None and taken.id == job_id and taken.attempts == 2
    row = admin.execute("SELECT locked_by FROM job WHERE id = %s", (job_id,)).fetchone()
    assert row == ("w2",)


def test_interrupted_job_without_attempts_left_fails(
    admin: Any, engine: Engine, worker_engine: Engine
) -> None:
    tid, kind = _tenant(admin), _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=kind, max_attempts=1)
    assert claim(worker_engine, "w-killed", [kind]) is not None
    admin.execute(
        "UPDATE job SET locked_at = now() - interval '6 minutes' WHERE id = %s", (job_id,)
    )
    assert claim(worker_engine, "w2", [kind]) is None
    assert _status(admin, job_id) == ("failed", 1)
    row = admin.execute("SELECT last_error, locked_by FROM job WHERE id = %s", (job_id,)).fetchone()
    assert row == ("LeaseExpired", None)


def test_expired_lease_of_another_kind_is_left_alone(
    admin: Any, engine: Engine, worker_engine: Engine
) -> None:
    """A worker only settles the kinds it serves."""
    tid, kind, other = _tenant(admin), _kind(), _kind()
    with tenant_transaction(engine, tid) as conn:
        job_id = enqueue(conn, tenant_id=tid, kind=other, max_attempts=1)
    assert claim(worker_engine, "w-killed", [other]) is not None
    admin.execute(
        "UPDATE job SET locked_at = now() - interval '6 minutes' WHERE id = %s", (job_id,)
    )
    assert claim(worker_engine, "w2", [kind]) is None
    assert _status(admin, job_id) == ("running", 1)


def test_worker_survives_database_errors_with_growing_pause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review M3 closing F-02: an error while claiming or settling does not end the worker."""
    outcomes: list[bool | Exception] = [
        OSError("FORGE-TEST db down"),
        OSError("FORGE-TEST db down"),
        True,
        False,
    ]

    def fake_run_once(*_: Any) -> bool:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(worker, "run_once", fake_run_once)
    pauses: list[float] = []
    worker.serve(cast(Engine, None), "w", {}, lambda: not outcomes, pauses.append)
    assert pauses == [2.0, 4.0, worker.IDLE_SECONDS]


def test_worker_backoff_is_bounded_however_long_the_outage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review S-01: thousands of consecutive errors keep a bounded pause, no overflow."""
    remaining = [2000]

    def failing(*_: Any) -> bool:
        remaining[0] -= 1
        raise OSError("FORGE-TEST db down")

    monkeypatch.setattr(worker, "run_once", failing)
    pauses: list[float] = []
    worker.serve(cast(Engine, None), "w", {}, lambda: remaining[0] <= 0, pauses.append)
    assert len(pauses) == 2000 and max(pauses) == worker.MAX_BACKOFF_SECONDS
