"""Regression tests for the independent M1 security review (findings F-01 ... F-14)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import DBAPIError

from forge.platform.audit.chain import GENESIS_HASH
from forge.platform.db import system_transaction, tenant_transaction, user_transaction
from forge.platform.identity.tokens import StaticKeyTokenVerifier
from forge.platform.observability.logging import JsonFormatter, configure_logging
from tests.conftest import add_member, make_token

pytestmark = pytest.mark.isolation


# --- F-01: role ceiling on per-entity access ------------------------------------------


def test_f01_read_only_roles_cannot_be_granted_write(admin: Any, new_actor: Any) -> None:
    owner, viewer, auditor = new_actor(), new_actor(), new_actor(amr=["pwd"])
    tenant = owner.create_tenant()
    eid = owner.create_entity()
    for actor, role in ((viewer, "viewer"), (auditor, "external_auditor")):
        uid = actor.user_id()
        add_member(admin, tenant, uid, role)
        url = f"/api/v1/entities/{eid}/access/{uid}"
        assert owner.request("PUT", url, json={"access_level": "write"}).status_code == 400
        assert owner.request("PUT", url, json={"access_level": "read"}).status_code == 204


def test_f01_stale_write_grant_is_capped_after_demotion(admin: Any, new_actor: Any) -> None:
    owner, analyst = new_actor(), new_actor()
    tenant = owner.create_tenant()
    analyst_id = analyst.user_id()
    add_member(admin, tenant, analyst_id, "analyst")
    analyst.tenant_id = tenant
    eid = analyst.create_entity()  # creator receives a "write" grant
    admin.execute(
        "UPDATE app_user_membership SET role = 'viewer' WHERE tenant_id = %s AND user_id = %s",
        (tenant, analyst_id),
    )
    entity = analyst.request("GET", f"/api/v1/entities/{eid}").json()
    assert entity["access_level"] == "read"
    resp = analyst.request(
        "PATCH", f"/api/v1/entities/{eid}", json={"legal_name": "FORGE-TEST Hijack"}
    )
    assert resp.status_code == 403


# --- F-10: expired members cannot receive grants --------------------------------------


def test_f10_expired_member_cannot_be_granted(admin: Any, new_actor: Any) -> None:
    owner, analyst = new_actor(), new_actor()
    tenant = owner.create_tenant()
    eid = owner.create_entity()
    uid = analyst.user_id()
    admin.execute(
        "INSERT INTO app_user_membership (tenant_id, user_id, role, expires_at) "
        "VALUES (%s, %s, 'analyst', now() - interval '1 day')",
        (tenant, uid),
    )
    url = f"/api/v1/entities/{eid}/access/{uid}"
    assert owner.request("PUT", url, json={"access_level": "read"}).status_code == 404


# --- F-03: the database enforces audit chain linkage ----------------------------------


def _tenant(admin: Any) -> uuid.UUID:
    tid = uuid.uuid4()
    admin.execute("INSERT INTO tenant (id, name) VALUES (%s, 'FORGE-TEST audit')", (tid,))
    return tid


def _raw_insert(conn: Any, tid: uuid.UUID, seq: int, prev: bytes, actor: str = "system") -> None:
    conn.execute(
        text(
            "INSERT INTO audit_event (tenant_id, seq, occurred_at, actor_type, actor_id, action, "
            "payload, prev_hash, hash) VALUES (:t, :seq, :at, :atype, 'x', 'test.forged', "
            "CAST(:p AS jsonb), :prev, :h)"
        ),
        {
            "t": tid,
            "seq": seq,
            "at": datetime.now(UTC),
            "atype": actor,
            "p": json.dumps({}),
            "prev": prev,
            "h": b"\x01" * 32,
        },
    )


def test_f03_out_of_sequence_insert_is_rejected(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    with pytest.raises(DBAPIError, match="chain"), tenant_transaction(engine, tid) as conn:
        _raw_insert(conn, tid, 999_999, GENESIS_HASH)
    with pytest.raises(DBAPIError, match="chain"), tenant_transaction(engine, tid) as conn:
        _raw_insert(conn, tid, 1, b"\x02" * 32)


def test_f03_user_actor_must_be_authenticated_user(admin: Any, engine: Engine) -> None:
    tid = _tenant(admin)
    with pytest.raises(DBAPIError, match="actor"), tenant_transaction(engine, tid) as conn:
        _raw_insert(conn, tid, 1, GENESIS_HASH, actor="user")


# --- F-04: definer functions are bound to the authenticated user / worker -------------


def test_f04_memberships_only_for_bound_user(admin: Any, engine: Engine, new_actor: Any) -> None:
    victim = new_actor()
    victim.create_tenant("FORGE-TEST Segreto")
    victim_id = victim.user_id()
    with system_transaction(engine) as conn:
        rows = conn.execute(text("SELECT * FROM forge_current_user_memberships()")).all()
    assert rows == []
    with user_transaction(engine, uuid.UUID(victim_id)) as conn:
        rows = conn.execute(text("SELECT tenant_name FROM forge_current_user_memberships()")).all()
    assert [r[0] for r in rows] == ["FORGE-TEST Segreto"]
    with pytest.raises(DBAPIError), system_transaction(engine) as conn:
        conn.execute(text("SELECT * FROM forge_user_memberships(:u)"), {"u": victim_id})


# --- F-07: uvicorn loggers go through the redacting formatter -------------------------


def test_f07_uvicorn_error_logger_is_redacted() -> None:
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        configure_logging()
        uv = logging.getLogger("uvicorn.error")
        assert uv.handlers == [] and uv.propagate
        assert isinstance(root.handlers[0].formatter, JsonFormatter)
        assert logging.getLogger("uvicorn.access").disabled
    finally:
        root.handlers[:], root.level = saved[0], saved[1]


# --- F-14: cross-tenant probes and MFA refusals are logged ----------------------------


def test_f14_security_events_logged(new_actor: Any, caplog: pytest.LogCaptureFixture) -> None:
    owner, prober = new_actor(), new_actor()
    tenant = owner.create_tenant()
    prober.create_tenant()
    with caplog.at_level(logging.WARNING, logger="forge.security"):
        assert prober.request("GET", "/api/v1/tenant", tenant=tenant).status_code == 404
    events = [getattr(r, "event", None) for r in caplog.records]
    assert "security.tenant_not_member" in events


# --- F-17: long-lived access tokens are refused -----------------------------------------


def test_f17_token_lifetime_above_maximum_is_rejected(
    client: Any, signing_key: Any, new_actor: Any
) -> None:
    ok = make_token(signing_key, "FORGE-TEST-f17-ok", expires_in=3600)
    too_long = make_token(signing_key, "FORGE-TEST-f17-long", expires_in=3601)
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {ok}"}).status_code == 200
    resp = client.get("/api/v1/me", headers={"Authorization": f"Bearer {too_long}"})
    assert resp.status_code == 401


def test_f17_max_lifetime_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        StaticKeyTokenVerifier("unused", "https://i/", "a", ("RS256",), max_lifetime_seconds=0)


# --- F-18: a denied update holds a single pooled connection ------------------------------


def test_f18_denied_update_does_not_hold_two_connections(
    admin: Any, new_actor: Any, engine: Any
) -> None:
    owner, analyst = new_actor(), new_actor()
    tenant = owner.create_tenant()
    eid = owner.create_entity()
    add_member(admin, tenant, analyst.user_id(), "analyst")
    owner.request(
        "PUT", f"/api/v1/entities/{eid}/access/{analyst.user_id()}", json={"access_level": "read"}
    )
    peak = 0

    def on_checkout(*_: Any) -> None:
        nonlocal peak
        peak = max(peak, engine.pool.checkedout())

    event.listen(engine, "checkout", on_checkout)
    try:
        resp = analyst.request(
            "PATCH", f"/api/v1/entities/{eid}", tenant=tenant, json={"legal_name": "FORGE-TEST no"}
        )
    finally:
        event.remove(engine, "checkout", on_checkout)
    assert resp.status_code == 403
    assert peak == 1
    actions = [e["action"] for e in owner.request("GET", "/api/v1/audit-events").json()["items"]]
    assert "authz.denied" in actions
