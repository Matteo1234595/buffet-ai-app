"""Tenant isolation through the HTTP API (TEST_PLAN.md §4: ISO-05, ISO-09). Blocking.

ISO-05 enumerates every route with path parameters: adding an endpoint with a new
parameter name makes this test fail until the parameter is mapped below.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from forge.ingestion import excel_template
from forge.ingestion.documents import XLSX_MEDIA_TYPE
from forge.platform.db import tenant_transaction
from tests.conftest import add_member

pytestmark = pytest.mark.isolation

GD_01 = Path(__file__).parent / "finance" / "golden" / "datasets" / "GD-01.json"


def _statement_body() -> dict[str, Any]:
    current = json.loads(GD_01.read_text(encoding="utf-8"))["current"]
    keys = ("period_start", "period_end", "schema", "complete", "values")
    return {k: current[k] for k in keys}


BODIES: dict[tuple[str, str], dict[str, Any]] = {
    ("PATCH", "/api/v1/entities/{entity_id}"): {"legal_name": "FORGE-TEST hacked"},
    ("PUT", "/api/v1/entities/{entity_id}/access/{user_id}"): {"access_level": "write"},
    ("POST", "/api/v1/entities/{entity_id}/snapshots"): _statement_body(),
    ("POST", "/api/v1/documents/{document_id}/corrections"): {
        "column": "current",
        "code": "SP.C.IV",
        "value": "1.00",
        "reason": "FORGE-TEST intrusione",
    },
    ("POST", "/api/v1/documents/{document_id}/reject"): {"reason": "FORGE-TEST intrusione"},
    ("POST", "/api/v1/documents/{document_id}/confirm"): {"review_token": "0" * 64},
}


def test_iso05_foreign_resources_are_not_found(client: TestClient, new_actor: Any) -> None:
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant("FORGE-TEST Studio A")
    entity_a = alice.create_entity("FORGE-TEST Cliente A S.r.l.")
    alice_id = alice.user_id()
    bob.create_tenant("FORGE-TEST Studio B")
    snapshot_a = alice.request(
        "POST", f"/api/v1/entities/{entity_a}/snapshots", json=_statement_body()
    ).json()["id"]
    analysis_a = alice.request(
        "POST",
        f"/api/v1/entities/{entity_a}/analyses",
        json={"current_snapshot_id": snapshot_a},
    ).json()["id"]
    BODIES[("POST", "/api/v1/entities/{entity_id}/analyses")] = {"current_snapshot_id": snapshot_a}
    document_a = alice.client.post(
        f"/api/v1/entities/{entity_a}/documents",
        content=excel_template.build_workbook(),
        headers={
            **alice.headers(),
            "Content-Type": XLSX_MEDIA_TYPE,
            "X-Forge-Filename": "FORGE-TEST.xlsx",
        },
    ).json()["id"]
    params = {
        "entity_id": entity_a,
        "user_id": alice_id,
        "snapshot_id": snapshot_a,
        "analysis_id": analysis_a,
        "document_id": document_a,
    }

    exercised = 0
    paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
    for path, operations in paths.items():
        names = set(re.findall(r"{(\w+)}", path))
        if not names:
            continue
        unknown = names - set(params)
        assert not unknown, f"Map path parameters {unknown} of {path} in this test"
        url = path.format(**params)
        for method in (m.upper() for m in operations):
            body = BODIES.get((method, path))
            # Bob in his own tenant, targeting Alice's resources.
            resp = bob.request(method, url, json=body)
            assert resp.status_code == 404, (method, path, resp.status_code, resp.text)
            # Bob pretending to act inside Alice's tenant.
            resp = bob.request(method, url, tenant=tenant_a, json=body)
            assert resp.status_code == 404, (method, path, resp.status_code, resp.text)
            exercised += 1
    assert exercised >= 4  # GET+PATCH entity, PUT+DELETE access

    # Alice's data is untouched.
    resp = alice.request("GET", f"/api/v1/entities/{entity_a}")
    assert resp.status_code == 200
    assert resp.json()["legal_name"] == "FORGE-TEST Cliente A S.r.l."
    snaps = alice.request("GET", f"/api/v1/entities/{entity_a}/snapshots").json()
    assert [s["id"] for s in snaps] == [snapshot_a]
    runs = alice.request("GET", f"/api/v1/entities/{entity_a}/analyses").json()
    assert [r["id"] for r in runs] == [analysis_a]


def test_iso05_tenant_scoped_collections_reject_foreign_tenant_header(
    client: TestClient, new_actor: Any
) -> None:
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant()
    alice.create_entity()
    bob.create_tenant()
    for method, url in (
        ("GET", "/api/v1/tenant"),
        ("GET", "/api/v1/entities"),
        ("POST", "/api/v1/entities"),
        ("GET", "/api/v1/audit-events"),
        ("GET", "/api/v1/audit-events/verify"),
    ):
        body = {"legal_name": "FORGE-TEST intrusa"} if method == "POST" else None
        resp = bob.request(method, url, tenant=tenant_a, json=body)
        assert resp.status_code == 404, (method, url, resp.text)
    assert len(alice.request("GET", "/api/v1/entities").json()["items"]) == 1


def test_iso05_malformed_or_unknown_tenant_header(new_actor: Any) -> None:
    alice = new_actor()
    alice.create_tenant()
    assert alice.request("GET", "/api/v1/entities", tenant="not-a-uuid").status_code == 404
    unknown = "00000000-0000-7000-8000-000000000000"
    assert alice.request("GET", "/api/v1/entities", tenant=unknown).status_code == 404
    no_header = alice.client.get(
        "/api/v1/entities", headers={"Authorization": alice.headers()["Authorization"]}
    )
    assert no_header.status_code == 400


def test_iso09_analyst_sees_only_assigned_entities(admin: Any, new_actor: Any) -> None:
    owner, analyst = new_actor(), new_actor()
    tenant = owner.create_tenant()
    assigned = owner.create_entity("FORGE-TEST Assegnata S.r.l.")
    hidden = owner.create_entity("FORGE-TEST Riservata S.r.l.")
    add_member(admin, tenant, analyst.user_id(), "analyst")
    analyst.tenant_id = tenant

    assert analyst.request("GET", "/api/v1/entities").json()["items"] == []
    resp = owner.request(
        "PUT",
        f"/api/v1/entities/{assigned}/access/{analyst.user_id()}",
        json={"access_level": "read"},
    )
    assert resp.status_code == 204

    ids = [e["id"] for e in analyst.request("GET", "/api/v1/entities").json()["items"]]
    assert ids == [assigned]
    assert analyst.request("GET", f"/api/v1/entities/{hidden}").status_code == 404
    assert analyst.request("GET", f"/api/v1/entities/{assigned}").json()["access_level"] == "read"
    resp = analyst.request(
        "PATCH", f"/api/v1/entities/{assigned}", json={"legal_name": "FORGE-TEST modifica"}
    )
    assert resp.status_code == 403


FINANCE_TABLES = (
    "fiscal_period",
    "statement_snapshot",
    "line_item_value",
    "analysis_run",
    "metric_value",
    "validation_item",
    "source_document",
    "extraction_run",
    "extracted_item",
    "document_correction",
)


def test_iso03_finance_rows_invisible_and_unwritable_across_tenants(
    new_actor: Any, engine: Engine
) -> None:
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant()
    entity_a = alice.create_entity()
    tenant_b = bob.create_tenant()
    snapshot_a = alice.request(
        "POST", f"/api/v1/entities/{entity_a}/snapshots", json=_statement_body()
    ).json()["id"]
    resp = alice.request(
        "POST", f"/api/v1/entities/{entity_a}/analyses", json={"current_snapshot_id": snapshot_a}
    )
    assert resp.status_code == 201, resp.text

    with tenant_transaction(engine, UUID(tenant_b)) as conn:
        for table in FINANCE_TABLES:
            count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # nosec B608
            assert count == 0, table
    with tenant_transaction(engine, UUID(tenant_a)) as conn:
        for table in FINANCE_TABLES[:4]:
            count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # nosec B608
            assert count >= 1, table


WORKER_ONLY_TABLES = ("extraction_run", "extracted_item")


@pytest.mark.parametrize("table", FINANCE_TABLES)
def test_iso04_finance_insert_with_foreign_tenant_refused(
    new_actor: Any, engine: Engine, worker_engine: Engine, table: str
) -> None:
    """RLS WITH CHECK runs before NOT NULL, CHECK and foreign keys: a row carrying another
    tenant is refused by the policy itself, on every finance table, for the role that
    holds INSERT on it."""
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant()
    tenant_b = bob.create_tenant()
    writer = worker_engine if table in WORKER_ONLY_TABLES else engine
    with (
        pytest.raises(DBAPIError, match="row-level security"),
        tenant_transaction(writer, UUID(tenant_b)) as conn,
    ):
        conn.execute(text(f"INSERT INTO {table} (tenant_id) VALUES (:t)"), {"t": tenant_a})  # nosec B608


def test_composite_keys_refuse_cross_entity_and_cross_tenant_parents(
    new_actor: Any, engine: Engine
) -> None:
    """An analysis cannot mix snapshots of two entities; a child row cannot point at a
    parent of another tenant, and the refusal does not depend on that parent existing."""
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant()
    entity_1 = alice.create_entity("FORGE-TEST Uno S.r.l.")
    entity_2 = alice.create_entity("FORGE-TEST Due S.r.l.")
    snap_1 = alice.request(
        "POST", f"/api/v1/entities/{entity_1}/snapshots", json=_statement_body()
    ).json()["id"]
    snap_2 = alice.request(
        "POST", f"/api/v1/entities/{entity_2}/snapshots", json=_statement_body()
    ).json()["id"]
    bob.create_tenant()
    bob_entity = bob.create_entity()
    bob_snap = bob.request(
        "POST", f"/api/v1/entities/{bob_entity}/snapshots", json=_statement_body()
    ).json()["id"]
    alice_id = alice.user_id()
    digest = "0" * 64
    run = {
        "t": tenant_a,
        "e": entity_1,
        "cur": snap_1,
        "by": alice_id,
        "h": digest,
    }
    insert_run = text(
        "INSERT INTO analysis_run (id, tenant_id, entity_id, current_snapshot_id, "
        "prior_snapshot_id, parameters, parameters_hash, formula_set, formula_set_digest, "
        "engine_sources_sha256, blocked, created_by) VALUES (:id, :t, :e, :cur, :prior, "
        "'{}'::jsonb, :h, 'fs-1.1.0', :h, :h, false, :by)"
    )
    for prior in (snap_2, bob_snap):  # other entity, other tenant
        with (
            pytest.raises(DBAPIError, match="foreign key"),
            tenant_transaction(engine, UUID(tenant_a)) as conn,
        ):
            conn.execute(insert_run, {**run, "id": uuid4(), "prior": prior})
    with (
        pytest.raises(DBAPIError, match="foreign key"),
        tenant_transaction(engine, UUID(tenant_a)) as conn,
    ):
        conn.execute(
            text(
                "INSERT INTO line_item_value (tenant_id, entity_id, snapshot_id, column_kind, "
                "canonical_code, value) VALUES (:t, :e, :s, 'current', 'SP.C.IV', 1)"
            ),
            {"t": tenant_a, "e": entity_1, "s": bob_snap},
        )
