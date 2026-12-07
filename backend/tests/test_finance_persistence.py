"""Confirmed statements and persisted analyses (M3.1, docs/M3_PROPOSAL.md §9.2).

The golden parity test sends every golden dataset through the API and the database and
compares the stored results with the expected values computed by the independent
reference implementation: persistence must not change a single result.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import uuid
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from forge.api.app import create_app
from forge.config import Environment, Settings
from forge.finance.engine import chart
from forge.finance.engine.chart import Schema
from forge.finance.persistence import snapshots
from forge.finance.persistence.codec import column_value, exact_text
from forge.platform.db import tenant_transaction
from tests.conftest import Actor, add_member

DATASETS = Path(__file__).parent / "finance" / "golden" / "datasets"
TOLERANCE = Decimal("1e-9")  # FORMULAS §12


def _dataset(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((DATASETS / f"{name}.json").read_text(encoding="utf-8"))
    return data


def _body(statement: dict[str, Any]) -> dict[str, Any]:
    body = {
        "period_start": statement["period_start"],
        "period_end": statement["period_end"],
        "schema": statement["schema"],
        "complete": statement["complete"],
        "values": statement["values"],
    }
    if statement.get("comparative") is not None:
        body["comparative"] = statement["comparative"]
    return body


def _owner_with_entity(new_actor: Any) -> tuple[Actor, str]:
    owner = new_actor()
    owner.create_tenant()
    return owner, owner.create_entity(fiscal_year_end="12-31")


def _snapshot(actor: Actor, entity: str, statement: dict[str, Any]) -> Any:
    return actor.request("POST", f"/api/v1/entities/{entity}/snapshots", json=_body(statement))


def _analysis(actor: Actor, entity: str, body: dict[str, Any]) -> Any:
    return actor.request("POST", f"/api/v1/entities/{entity}/analyses", json=body)


# --- golden parity ----------------------------------------------------------------------


@pytest.mark.parametrize("name", [f"GD-{n:02d}" for n in range(1, 17)])
def test_golden_parity_through_api_and_database(new_actor: Any, name: str) -> None:
    data = _dataset(name)
    owner, entity = _owner_with_entity(new_actor)
    ids: dict[str, str] = {}
    for role in ("prior", "current"):
        statement = data.get(role)
        if statement is None:
            continue
        resp = _snapshot(owner, entity, statement)
        if resp.status_code == 422:
            # Only a statement with a blocking error of its own may be refused.
            expected = data["parameter_sets"][0]["expected"]["validation"]
            assert any(v["severity"] == "error" and v["statement"] == role for v in expected)
            assert resp.json()["validation"]
            return
        assert resp.status_code == 201, resp.text
        ids[role] = resp.json()["id"]
    for parameter_set in data["parameter_sets"]:
        resp = _analysis(
            owner,
            entity,
            {
                "current_snapshot_id": ids["current"],
                "prior_snapshot_id": ids.get("prior"),
                "parameters": parameter_set["parameters"],
            },
        )
        assert resp.status_code == 201, (parameter_set["name"], resp.text)
        stored = owner.request("GET", f"/api/v1/analyses/{resp.json()['id']}").json()
        expected = parameter_set["expected"]
        results = {r["metric_id"]: r for r in stored["results"]}
        assert set(results) == set(expected["results"])
        for metric_id, exp in expected["results"].items():
            got = results[metric_id]
            assert got["status"] == exp["status"], (name, parameter_set["name"], metric_id)
            if exp.get("value") is None:
                assert got["value"] is None, metric_id
            else:
                diff = abs(Decimal(got["value"]) - Decimal(exp["value"]))
                assert diff <= TOLERANCE, (name, parameter_set["name"], metric_id)
        expected_items = Counter(
            (v["code"], v["severity"], v["statement"]) for v in expected["validation"]
        )
        stored_items = Counter(
            (v["code"], v["severity"], v["statement"]) for v in stored["validation"]
        )
        assert stored_items == expected_items, (name, parameter_set["name"])


# --- snapshots --------------------------------------------------------------------------


def test_snapshot_versions_and_overlaps(new_actor: Any, admin: psycopg.Connection[Any]) -> None:
    owner, entity = _owner_with_entity(new_actor)
    current = _dataset("GD-03")["current"]
    first = _snapshot(owner, entity, current).json()
    second = _snapshot(owner, entity, current).json()
    assert (first["version"], second["version"]) == (1, 2)
    assert first["content_hash"] == second["content_hash"]
    assert first["source_kind"] == "manual"
    overlapping = dict(current, period_start="2024-07-01", period_end="2025-06-30")
    resp = _snapshot(owner, entity, overlapping)
    assert resp.status_code == 422
    assert "sovrappone" in resp.json()["detail"]
    listed = owner.request("GET", f"/api/v1/entities/{entity}/snapshots").json()
    assert [s["version"] for s in listed] == [2, 1]
    detail = owner.request("GET", f"/api/v1/snapshots/{first['id']}").json()
    assert detail["values"] == {k: f"{Decimal(v):.2f}" for k, v in current["values"].items()}
    assert detail["schema"] == current["schema"]


def test_blocked_statement_is_not_stored(new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    statement = copy.deepcopy(_dataset("GD-03")["current"])
    leaf = next(code for code in sorted(statement["values"]) if code.startswith("SP.C."))
    statement["values"][leaf] = str(Decimal(statement["values"][leaf]) + 1)
    resp = _snapshot(owner, entity, statement)
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert any(v["severity"] == "error" for v in resp.json()["validation"])
    assert owner.request("GET", f"/api/v1/entities/{entity}/snapshots").json() == []


@pytest.mark.parametrize(
    "mutation",
    [
        {"values": {"SP.C.IV": 1000.5}},  # JSON number: would go through float
        {"values": {"SP.C.IV": "10.005"}},  # more than two decimals
        {"values": {"XX.UNKNOWN": "1.00"}},
        {"values": {"SP.NOT_A_NODE": "1.00"}},
        {"period_end": "2023-12-31"},  # before the start
        {"period_end": "2026-01-01"},  # 24 months: beyond the fiscal_period limit
        {"unexpected": True},
    ],
)
def test_invalid_statement_input_refused(new_actor: Any, mutation: dict[str, Any]) -> None:
    owner, entity = _owner_with_entity(new_actor)
    body = _body(_dataset("GD-03")["current"])
    body.update(mutation)
    resp = owner.request("POST", f"/api/v1/entities/{entity}/snapshots", json=body)
    assert resp.status_code == 422
    assert "1000.5" not in resp.text and "10.005" not in resp.text


def test_manual_input_is_not_routed_outside_dev_and_test(
    settings: Settings, engine: Engine
) -> None:
    for environment in (Environment.STAGING, Environment.PRODUCTION):
        staged = dataclasses.replace(
            settings,
            environment=environment,
            oidc_static_public_key_file=None,
            oidc_jwks_url="https://idp.forge-test.invalid/jwks",
        )
        app = create_app(staged, engine=engine)
        url = f"/api/v1/entities/{uuid.uuid4()}/snapshots"
        with TestClient(app) as http:
            # Routing runs before authentication: the listing exists (401 without a
            # token), the structured input does not exist at all (405).
            assert http.get(url).status_code == 401
            assert http.post(url, json={}).status_code == 405


def test_content_hash_detects_altered_values(engine: Engine, new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    snap_id = _snapshot(owner, entity, _dataset("GD-03")["current"]).json()["id"]
    tenant = owner.tenant_id
    assert tenant is not None
    with tenant_transaction(engine, tenant_id=_uuid(tenant)) as conn:
        snap = snapshots.get_snapshot(conn, _uuid(snap_id))
        assert snap is not None
        snapshots.load_statement(conn, snap)  # intact
        tampered = dataclasses.replace(snap, content_hash="0" * 64)
        with pytest.raises(snapshots.SnapshotIntegrityError):
            snapshots.load_statement(conn, tampered)


def test_negative_zero_is_stored_and_verified_as_zero(new_actor: Any) -> None:
    """Review M3.1 F-01: ``-0.00`` must not turn into a permanent integrity alarm."""
    owner, entity = _owner_with_entity(new_actor)
    statement = copy.deepcopy(_dataset("GD-03")["current"])
    absent = sorted(chart.SCHEMA_LINES[Schema.ORDINARIO] - set(statement["values"]))[0]
    statement["values"][absent] = "-0.00"
    resp = _snapshot(owner, entity, statement)
    assert resp.status_code == 201, resp.text
    stored = owner.request("GET", f"/api/v1/snapshots/{resp.json()['id']}").json()
    assert stored["values"][absent] == "0.00"
    run = _analysis(owner, entity, {"current_snapshot_id": resp.json()["id"]})
    assert run.status_code == 201, run.text


def test_integrity_incident_is_reported_without_values(
    new_actor: Any, admin: psycopg.Connection[Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Review M3.1 F-02: altered stored values stop the analysis with a dedicated problem
    and a security event, never with a bare 500 or a value in the response."""
    owner, entity = _owner_with_entity(new_actor)
    snap = _snapshot(owner, entity, _dataset("GD-03")["current"]).json()["id"]
    # Only a superuser bypassing the triggers can do this: it simulates tampering.
    admin.execute("SET session_replication_role = replica")
    try:
        admin.execute(
            "UPDATE line_item_value SET value = value + 1 WHERE snapshot_id = %s "
            "AND canonical_code = (SELECT min(canonical_code) FROM line_item_value "
            "WHERE snapshot_id = %s)",
            (snap, snap),
        )
    finally:
        admin.execute("SET session_replication_role = origin")
    with caplog.at_level("ERROR", logger="forge.security"):
        resp = _analysis(owner, entity, {"current_snapshot_id": snap})
    assert resp.status_code == 500
    assert resp.json()["type"] == "urn:forge:problem:snapshot-integrity"
    events = [getattr(r, "event", None) for r in caplog.records]
    assert "security.snapshot_integrity" in events
    runs = owner.request("GET", f"/api/v1/entities/{entity}/analyses").json()
    assert runs == []


def test_parameters_hash_ignores_trailing_zeros(new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    snap = _snapshot(owner, entity, _dataset("GD-03")["current"]).json()["id"]
    hashes = {
        _analysis(
            owner, entity, {"current_snapshot_id": snap, "parameters": {"vat_rate": rate}}
        ).json()["parameters_hash"]
        for rate in ("0.22", "0.220", "0.2200")
    }
    assert len(hashes) == 1


# --- analyses ---------------------------------------------------------------------------


def _gd01_analysis(owner: Actor, entity: str) -> tuple[dict[str, Any], dict[str, Any]]:
    data = _dataset("GD-01")
    prior = _snapshot(owner, entity, data["prior"]).json()["id"]
    current = _snapshot(owner, entity, data["current"]).json()["id"]
    body = {
        "current_snapshot_id": current,
        "prior_snapshot_id": prior,
        "parameters": data["parameter_sets"][0]["parameters"],
    }
    return body, _analysis(owner, entity, body).json()


def test_rerun_is_reproducible_and_runs_are_recorded(new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    body, first = _gd01_analysis(owner, entity)
    second = _analysis(owner, entity, body).json()
    assert first["id"] != second["id"]
    for key in ("parameters_hash", "formula_set", "formula_set_digest", "engine_sources_sha256"):
        assert first[key] == second[key]
    assert first["results"] == second["results"]
    assert first["parameters"]["pfn_variant"] == "pfn_bank_practice"  # defaults stored
    assert first["blocked"] is False
    listed = owner.request("GET", f"/api/v1/entities/{entity}/analyses").json()
    assert [a["id"] for a in listed] == [second["id"], first["id"]]
    pfn = next(r for r in first["results"] if r["metric_id"] == "PFN")
    assert pfn["name"] and pfn["formula"]
    assert {i["ref"] for i in pfn["inputs"]} >= {"FIN_DEBT", "CASH"}


def test_blocked_analysis_is_recorded_as_such(new_actor: Any) -> None:
    """Two valid statements that are not contiguous: V-09 blocks every result."""
    owner, entity = _owner_with_entity(new_actor)
    data = _dataset("GD-01")
    prior = dict(data["prior"], period_start="2023-01-01", period_end="2023-12-31")
    prior_id = _snapshot(owner, entity, prior).json()["id"]
    current_id = _snapshot(owner, entity, data["current"]).json()["id"]
    run = _analysis(
        owner, entity, {"current_snapshot_id": current_id, "prior_snapshot_id": prior_id}
    ).json()
    assert run["blocked"] is True
    assert {r["status"] for r in run["results"]} == {"not_computable"}
    assert any(v["code"] == "V-09" and v["severity"] == "error" for v in run["validation"])


def test_snapshot_of_another_entity_is_not_found(new_actor: Any) -> None:
    owner, entity_a = _owner_with_entity(new_actor)
    entity_b = owner.create_entity("FORGE-TEST Beta S.r.l.", fiscal_year_end="12-31")
    snap = _snapshot(owner, entity_a, _dataset("GD-03")["current"]).json()["id"]
    resp = _analysis(owner, entity_b, {"current_snapshot_id": snap})
    assert resp.status_code == 404


def test_same_snapshot_as_current_and_prior_refused(new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    snap = _snapshot(owner, entity, _dataset("GD-03")["current"]).json()["id"]
    resp = _analysis(owner, entity, {"current_snapshot_id": snap, "prior_snapshot_id": snap})
    assert resp.status_code == 422


def test_invalid_parameters_refused(new_actor: Any) -> None:
    owner, entity = _owner_with_entity(new_actor)
    snap = _snapshot(owner, entity, _dataset("GD-03")["current"]).json()["id"]
    adjustment = {"label": "FORGE-TEST\u0000", "amount": "1.00", "note": "nota"}
    for parameters in (
        {"vat_rate": 0.22},
        {"vat_rate": "11"},
        {"unknown": "1"},
        {"ebitda_adjustments": [adjustment]},  # NUL cannot be stored in jsonb
    ):
        resp = _analysis(owner, entity, {"current_snapshot_id": snap, "parameters": parameters})
        assert resp.status_code == 422, parameters


def test_read_only_member_reads_but_cannot_create(
    admin: psycopg.Connection[Any], new_actor: Any
) -> None:
    owner, entity = _owner_with_entity(new_actor)
    body, run = _gd01_analysis(owner, entity)
    viewer = new_actor(amr=["pwd"])
    add_member(admin, str(owner.tenant_id), viewer.user_id(), "viewer")
    viewer.tenant_id = owner.tenant_id
    assert viewer.request("GET", f"/api/v1/analyses/{run['id']}").status_code == 404
    snap_url = f"/api/v1/snapshots/{body['current_snapshot_id']}"
    assert viewer.request("GET", snap_url).status_code == 404
    owner.request(
        "PUT", f"/api/v1/entities/{entity}/access/{viewer.user_id()}", json={"access_level": "read"}
    )
    assert viewer.request("GET", f"/api/v1/analyses/{run['id']}").status_code == 200
    assert _analysis(viewer, entity, body).status_code == 403
    statement = _dataset("GD-03")["current"]
    assert _snapshot(viewer, entity, statement).status_code == 403
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    actions = [e["action"] for e in events]
    assert "snapshot.create" in actions and "analysis.create" in actions
    assert actions.count("authz.denied") >= 2


def test_stored_records_are_immutable(
    new_actor: Any, admin: psycopg.Connection[Any], engine: Engine
) -> None:
    owner, entity = _owner_with_entity(new_actor)
    _gd01_analysis(owner, entity)
    # A blocked run guarantees rows in validation_item (row triggers need rows).
    other = owner.create_entity("FORGE-TEST Gamma S.r.l.", fiscal_year_end="12-31")
    data = _dataset("GD-01")
    old = dict(data["prior"], period_start="2023-01-01", period_end="2023-12-31")
    prior_id = _snapshot(owner, other, old).json()["id"]
    current_id = _snapshot(owner, other, data["current"]).json()["id"]
    _analysis(owner, other, {"current_snapshot_id": current_id, "prior_snapshot_id": prior_id})
    for table in (
        "statement_snapshot",
        "line_item_value",
        "analysis_run",
        "metric_value",
        "validation_item",
    ):
        for stmt in (
            f"UPDATE {table} SET tenant_id = tenant_id",
            f"DELETE FROM {table}",
            f"TRUNCATE {table} CASCADE",
        ):
            # Even the superuser (RLS bypassed) hits the trigger.
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                admin.execute(stmt)
        with (
            pytest.raises((ProgrammingError, DBAPIError)),
            tenant_transaction(engine, _uuid(str(owner.tenant_id))) as conn,
        ):
            conn.execute(text(f"DELETE FROM {table}"))


# --- codec ------------------------------------------------------------------------------


def test_numeric_column_form_and_exact_text() -> None:
    assert column_value(Decimal("0.12345678901234")) == Decimal("0.1234567890")
    assert column_value(Decimal("-0.00000000005")) == Decimal("0E-10")
    assert column_value(Decimal("1E+18")) is None
    assert column_value(Decimal("999999999999999999.99")) is not None
    assert exact_text(Decimal("1E+20")) == "100000000000000000000"
    assert exact_text(Decimal("1.50")) == "1.50"


def _uuid(value: str) -> uuid.UUID:
    return uuid.UUID(value)


@pytest.mark.parametrize(
    ("start", "expected"),
    [("2024-02-29", "2026-02-28"), ("2024-01-31", "2026-01-31"), ("2023-03-15", "2025-03-15")],
)
def test_period_limit_matches_postgres_interval(
    admin: psycopg.Connection[Any], start: str, expected: str
) -> None:
    """The API refuses exactly what the fiscal_period CHECK would refuse."""
    limit = snapshots._add_months(date.fromisoformat(start), snapshots.MAX_PERIOD_MONTHS)
    row = admin.execute("SELECT (%s::date + interval '24 months')::date", (start,)).fetchone()
    assert row is not None
    assert limit == row[0] == date.fromisoformat(expected)
