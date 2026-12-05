"""Tenant isolation at database level (TEST_PLAN.md §4: ISO-01..04, ISO-10). Blocking."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from forge.platform.db import tenant_transaction

pytestmark = pytest.mark.isolation


def _tenant_tables(admin: psycopg.Connection[Any]) -> list[str]:
    rows = admin.execute(
        """
        SELECT c.relname FROM pg_class c
          JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind = 'r'
           AND (EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
                         AND a.attname = 'tenant_id' AND NOT a.attisdropped)
                OR c.relname = 'tenant')
         ORDER BY 1
        """
    ).fetchall()
    return [r[0] for r in rows]


def _make_tenant(admin: psycopg.Connection[Any]) -> uuid.UUID:
    tid = uuid.uuid4()
    admin.execute("INSERT INTO tenant (id, name) VALUES (%s, %s)", (tid, f"FORGE-TEST {tid}"))
    return tid


def test_iso01_every_tenant_table_has_forced_rls(admin: psycopg.Connection[Any]) -> None:
    tables = _tenant_tables(admin)
    assert {"tenant", "entity", "audit_event", "job"} <= set(tables)
    rows = admin.execute(
        "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
        "WHERE relname = ANY(%s) AND relkind = 'r'",
        (tables,),
    ).fetchall()
    missing = [name for name, enabled, forced in rows if not (enabled and forced)]
    assert missing == [], f"Tables without ENABLED+FORCED RLS: {missing}"
    policies = {
        r[0] for r in admin.execute("SELECT tablename FROM pg_policies WHERE schemaname='public'")
    }
    assert set(tables) <= policies, f"Tables without policy: {set(tables) - policies}"


def test_iso10_app_role_cannot_bypass_rls(admin: psycopg.Connection[Any]) -> None:
    row = admin.execute(
        "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'forge_app'"
    ).fetchone()
    assert row == (False, False)
    owned = admin.execute(
        "SELECT count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner "
        "WHERE r.rolname = 'forge_app'"
    ).fetchone()
    assert owned == (0,)
    owner = admin.execute(
        "SELECT rolbypassrls FROM pg_roles WHERE rolname = 'forge_owner'"
    ).fetchone()
    assert owner == (False,)


def test_iso02_queries_without_tenant_context_fail(engine: Engine) -> None:
    for table in ("entity", "audit_event", "job", "app_user_membership", "tenant"):
        with pytest.raises((ProgrammingError, DBAPIError)), engine.connect() as conn:
            conn.execute(text(f"SELECT count(*) FROM {table}"))


def test_iso02_context_does_not_leak_to_next_transaction(engine: Engine) -> None:
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(uuid.uuid4())}
            )
        with pytest.raises(DBAPIError), conn.begin():
            conn.execute(text("SELECT count(*) FROM entity"))


def test_iso03_tenant_b_cannot_read_tenant_a(
    admin: psycopg.Connection[Any], engine: Engine
) -> None:
    a, b = _make_tenant(admin), _make_tenant(admin)
    user = uuid.uuid4()
    admin.execute(
        "INSERT INTO app_user (id, idp_subject) VALUES (%s, %s)", (user, f"FORGE-TEST-{user}")
    )
    admin.execute(
        "INSERT INTO entity (id, tenant_id, legal_name, fiscal_year_end, created_by) "
        "VALUES (%s, %s, %s, '12-31', %s)",
        (uuid.uuid4(), a, "FORGE-TEST Segreta S.p.A.", user),
    )
    with tenant_transaction(engine, b) as conn:
        assert conn.execute(text("SELECT count(*) FROM entity")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM tenant")).scalar_one() == 1
        assert conn.execute(text("SELECT id FROM tenant")).scalar_one() == b
    with tenant_transaction(engine, a) as conn:
        assert conn.execute(text("SELECT count(*) FROM entity")).scalar_one() == 1


def test_iso04_tenant_b_cannot_write_rows_of_tenant_a(
    admin: psycopg.Connection[Any], engine: Engine
) -> None:
    a, b = _make_tenant(admin), _make_tenant(admin)
    user = uuid.uuid4()
    admin.execute(
        "INSERT INTO app_user (id, idp_subject) VALUES (%s, %s)", (user, f"FORGE-TEST-{user}")
    )
    with (
        pytest.raises(DBAPIError, match="row-level security"),
        tenant_transaction(engine, b) as conn,
    ):
        conn.execute(
            text(
                "INSERT INTO entity (id, tenant_id, legal_name, fiscal_year_end, created_by) "
                "VALUES (:id, :t, 'FORGE-TEST X', '12-31', :u)"
            ),
            {"id": uuid.uuid4(), "t": a, "u": user},
        )
    entity_a = uuid.uuid4()
    admin.execute(
        "INSERT INTO entity (id, tenant_id, legal_name, fiscal_year_end, created_by) "
        "VALUES (%s, %s, %s, '12-31', %s)",
        (entity_a, a, "FORGE-TEST Originale", user),
    )
    with tenant_transaction(engine, b) as conn:
        updated = conn.execute(
            text("UPDATE entity SET legal_name = 'hacked' WHERE id = :id"), {"id": entity_a}
        ).rowcount
    assert updated == 0
    name = admin.execute("SELECT legal_name FROM entity WHERE id = %s", (entity_a,)).fetchone()
    assert name == ("FORGE-TEST Originale",)


def test_app_user_visibility_limited_to_self_and_same_tenant(
    admin: psycopg.Connection[Any], engine: Engine
) -> None:
    a, b = _make_tenant(admin), _make_tenant(admin)
    ua, ub = uuid.uuid4(), uuid.uuid4()
    for uid in (ua, ub):
        admin.execute(
            "INSERT INTO app_user (id, idp_subject) VALUES (%s, %s)", (uid, f"FORGE-TEST-{uid}")
        )
    admin.execute(
        "INSERT INTO app_user_membership (tenant_id, user_id, role) VALUES (%s,%s,'owner')", (a, ua)
    )
    admin.execute(
        "INSERT INTO app_user_membership (tenant_id, user_id, role) VALUES (%s,%s,'owner')", (b, ub)
    )
    with tenant_transaction(engine, b, ub) as conn:
        visible = set(conn.execute(text("SELECT id FROM app_user")).scalars())
    assert ub in visible
    assert ua not in visible
