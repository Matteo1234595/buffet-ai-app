"""Audit log: hash chain, immutability, tamper detection."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from forge.platform.audit.service import record_event, verify_chain
from forge.platform.db import tenant_transaction


def _tenant(admin: Any) -> uuid.UUID:
    tid = uuid.uuid4()
    admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'FORGE-TEST audit')", (tid,))
    return tid


def _write(engine: Engine, tid: uuid.UUID, n: int) -> None:
    for i in range(n):
        with tenant_transaction(engine, tid) as conn:
            record_event(
                conn,
                tenant_id=tid,
                actor_type="system",
                actor_id="test",
                action="test.event",
                payload={"i": i, "nested": {"ok": True, "items": ["à", None]}},
            )


def test_chain_valid_and_sequential(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    _write(engine, tid, 5)
    with tenant_transaction(engine, tid) as conn:
        result = verify_chain(conn, tid, batch_size=2)
        seqs = list(conn.execute(text("SELECT seq FROM audit_event ORDER BY seq")).scalars())
    assert result.valid and result.events_checked == 5
    assert seqs == [1, 2, 3, 4, 5]


def test_chains_are_independent_per_tenant(admin: Any, engine: Engine) -> None:
    a, b = _tenant(admin), _tenant(admin)
    _write(engine, a, 2)
    _write(engine, b, 3)
    with tenant_transaction(engine, b) as conn:
        assert verify_chain(conn, b).events_checked == 3


def test_app_role_cannot_update_or_delete(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    _write(engine, tid, 1)
    for stmt in ("UPDATE audit_event SET actor_id = 'x'", "DELETE FROM audit_event"):
        with (
            pytest.raises(DBAPIError, match="permission denied"),
            tenant_transaction(engine, tid) as conn,
        ):
            conn.execute(text(stmt))


def test_trigger_blocks_mutation_even_for_privileged_roles(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    _write(engine, tid, 1)
    for stmt in (
        "UPDATE audit_event SET actor_id = 'x' WHERE tenant_id = %s",
        "DELETE FROM audit_event WHERE tenant_id = %s",
    ):
        with pytest.raises(Exception, match="append-only"):
            admin.execute(stmt, (tid,))
    with pytest.raises(Exception, match="append-only"):
        admin.execute("TRUNCATE audit_event")


def test_tampering_is_detected(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    _write(engine, tid, 4)
    admin.execute("ALTER TABLE audit_event DISABLE TRIGGER audit_event_no_update_delete")
    try:
        admin.execute(
            "UPDATE audit_event SET payload = '{\"i\": 99}' WHERE tenant_id = %s AND seq = 3",
            (tid,),
        )
    finally:
        admin.execute("ALTER TABLE audit_event ENABLE TRIGGER audit_event_no_update_delete")
    with tenant_transaction(engine, tid) as conn:
        result = verify_chain(conn, tid)
    assert not result.valid
    assert result.first_invalid_seq == 3
    assert result.events_checked == 2


def test_deleted_event_is_detected(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    _write(engine, tid, 3)
    admin.execute("ALTER TABLE audit_event DISABLE TRIGGER audit_event_no_update_delete")
    try:
        admin.execute("DELETE FROM audit_event WHERE tenant_id = %s AND seq = 2", (tid,))
    finally:
        admin.execute("ALTER TABLE audit_event ENABLE TRIGGER audit_event_no_update_delete")
    with tenant_transaction(engine, tid) as conn:
        result = verify_chain(conn, tid)
    assert not result.valid and result.first_invalid_seq == 3


def test_verify_endpoint(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    owner.create_entity()
    resp = owner.request("GET", "/api/v1/audit-events/verify")
    assert resp.status_code == 200
    assert resp.json() == {"valid": True, "events_checked": 2, "first_invalid_seq": None}


def test_audit_pagination(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    for i in range(3):
        owner.create_entity(f"FORGE-TEST {i}")
    page = owner.request("GET", "/api/v1/audit-events", params={"limit": 2}).json()
    assert [e["seq"] for e in page["items"]] == [1, 2]
    rest = owner.request(
        "GET", "/api/v1/audit-events", params={"limit": 2, "cursor": page["next_cursor"]}
    ).json()
    assert [e["seq"] for e in rest["items"]] == [3, 4]
    assert rest["items"][0]["request_id"]
