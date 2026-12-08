"""Entity management and the role permission matrix."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest

from forge.api.routes.tenants import MAX_OWNED_TENANTS
from tests.conftest import add_member


def _audit_actions(actor: Any) -> list[str]:
    items = actor.request("GET", "/api/v1/audit-events").json()["items"]
    return [e["action"] for e in items]


def test_owner_creates_lists_reads_updates(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    resp = owner.request(
        "POST",
        "/api/v1/entities",
        json={
            "legal_name": "FORGE-TEST Beta S.p.A.",
            "tax_code": "FORGE-TEST-0001",
            "legal_form": "spa",
            "ateco_code": "25.62",
            "fiscal_year_end": "06-30",
        },
    )
    assert resp.status_code == 201
    entity = resp.json()
    assert entity["fiscal_year_end"] == "06-30"
    assert entity["access_level"] == "write"

    listed = owner.request("GET", "/api/v1/entities").json()
    assert [e["id"] for e in listed["items"]] == [entity["id"]]
    assert listed["next_cursor"] is None

    patched = owner.request(
        "PATCH", f"/api/v1/entities/{entity['id']}", json={"legal_name": "FORGE-TEST Beta Due"}
    )
    assert patched.status_code == 200
    assert patched.json()["legal_name"] == "FORGE-TEST Beta Due"
    assert owner.request("GET", f"/api/v1/entities/{entity['id']}").json()["legal_name"] == (
        "FORGE-TEST Beta Due"
    )
    assert _audit_actions(owner) == ["tenant.create", "entity.create", "entity.update"]


def test_pagination(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    created = [owner.create_entity(f"FORGE-TEST {i}") for i in range(3)]
    page1 = owner.request("GET", "/api/v1/entities", params={"limit": 2}).json()
    assert len(page1["items"]) == 2
    page2 = owner.request(
        "GET", "/api/v1/entities", params={"limit": 2, "cursor": page1["next_cursor"]}
    ).json()
    assert page2["next_cursor"] is None
    assert [e["id"] for e in page1["items"] + page2["items"]] == sorted(created)


def test_update_validation(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    eid = owner.create_entity()
    assert owner.request("PATCH", f"/api/v1/entities/{eid}", json={}).status_code == 400
    assert (
        owner.request("PATCH", f"/api/v1/entities/{eid}", json={"legal_name": None}).status_code
        == 400
    )
    assert (
        owner.request(
            "PATCH", f"/api/v1/entities/{eid}", json={"fiscal_year_end": None}
        ).status_code
        == 400
    )
    assert (
        owner.request(
            "PATCH", f"/api/v1/entities/{eid}", json={"fiscal_year_end": "13-01"}
        ).status_code
        == 422
    )
    assert (
        owner.request("PATCH", f"/api/v1/entities/{eid}", json={"unknown": "x"}).status_code == 422
    )
    resp = owner.request("PATCH", f"/api/v1/entities/{eid}", json={"tax_code": None})
    assert resp.status_code == 200
    assert resp.json()["tax_code"] is None


def test_viewer_cannot_create_and_denial_is_audited(admin: Any, new_actor: Any) -> None:
    owner, viewer = new_actor(), new_actor()
    tenant = owner.create_tenant()
    add_member(admin, tenant, viewer.user_id(), "viewer")
    resp = viewer.request(
        "POST",
        "/api/v1/entities",
        tenant=tenant,
        json={"legal_name": "FORGE-TEST no", "fiscal_year_end": "12-31"},
    )
    assert resp.status_code == 403
    assert viewer.request("GET", "/api/v1/audit-events", tenant=tenant).status_code == 403
    actions = _audit_actions(owner)
    assert actions.count("authz.denied") == 2


def test_analyst_creator_gets_write_access(admin: Any, new_actor: Any) -> None:
    owner, analyst = new_actor(), new_actor()
    tenant = owner.create_tenant()
    add_member(admin, tenant, analyst.user_id(), "analyst")
    analyst.tenant_id = tenant
    eid = analyst.create_entity("FORGE-TEST dell'analista")
    assert analyst.request("GET", f"/api/v1/entities/{eid}").json()["access_level"] == "write"
    resp = analyst.request("PATCH", f"/api/v1/entities/{eid}", json={"legal_form": "srl"})
    assert resp.status_code == 200
    # Analysts cannot manage access.
    resp = analyst.request(
        "PUT", f"/api/v1/entities/{eid}/access/{owner.user_id()}", json={"access_level": "read"}
    )
    assert resp.status_code == 403


def test_external_auditor_reads_all_but_cannot_write(admin: Any, new_actor: Any) -> None:
    owner, auditor = new_actor(), new_actor()
    tenant = owner.create_tenant()
    eid = owner.create_entity()
    add_member(admin, tenant, auditor.user_id(), "external_auditor")
    auditor.tenant_id = tenant
    assert [e["id"] for e in auditor.request("GET", "/api/v1/entities").json()["items"]] == [eid]
    assert auditor.request("GET", f"/api/v1/entities/{eid}").json()["access_level"] == "read"
    assert (
        auditor.request("PATCH", f"/api/v1/entities/{eid}", json={"legal_form": "srl"}).status_code
        == 403
    )
    assert auditor.request("GET", "/api/v1/audit-events").status_code == 200


def test_access_management(admin: Any, new_actor: Any) -> None:
    owner, analyst, outsider = new_actor(), new_actor(), new_actor()
    tenant = owner.create_tenant()
    eid = owner.create_entity()
    analyst_id = analyst.user_id()
    add_member(admin, tenant, analyst_id, "analyst")
    url = f"/api/v1/entities/{eid}/access/{analyst_id}"
    assert owner.request("PUT", url, json={"access_level": "write"}).status_code == 204
    assert owner.request("PUT", url, json={"access_level": "read"}).status_code == 204
    assert (
        analyst.request("GET", f"/api/v1/entities/{eid}", tenant=tenant).json()["access_level"]
        == "read"
    )
    # Users who are not members of the tenant cannot be granted access.
    resp = owner.request(
        "PUT", f"/api/v1/entities/{eid}/access/{outsider.user_id()}", json={"access_level": "read"}
    )
    assert resp.status_code == 404
    assert owner.request("DELETE", url).status_code == 204
    assert owner.request("DELETE", url).status_code == 404
    assert analyst.request("GET", f"/api/v1/entities/{eid}", tenant=tenant).status_code == 404


def test_me_lists_memberships(new_actor: Any) -> None:
    actor = new_actor()
    tenant = actor.create_tenant("FORGE-TEST Mio Studio")
    me = actor.request("GET", "/api/v1/me").json()
    assert me["memberships"] == [
        {"tenant_id": tenant, "tenant_name": "FORGE-TEST Mio Studio", "role": "owner"}
    ]
    info = actor.request("GET", "/api/v1/tenant").json()
    assert info["id"] == tenant
    assert info["data_region"] == "eu"


def test_fiscal_year_end_is_mandatory_without_default(new_actor: Any, admin: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    resp = owner.request("POST", "/api/v1/entities", json={"legal_name": "FORGE-TEST senza FY"})
    assert resp.status_code == 422
    assert ["body", "fiscal_year_end"] in [e["loc"] for e in resp.json()["errors"]]
    # No silent default left in the database either.
    default = admin.execute(
        "SELECT column_default FROM information_schema.columns "
        "WHERE table_name = 'entity' AND column_name = 'fiscal_year_end'"
    ).fetchone()
    assert default == (None,)


def test_fiscal_year_end_must_be_a_real_date(new_actor: Any, admin: Any) -> None:
    owner = new_actor()
    tenant = owner.create_tenant()
    for bad in ("02-31", "02-29", "04-31", "13-01", "00-10", "12-32"):
        resp = owner.request(
            "POST", "/api/v1/entities", json={"legal_name": "FORGE-TEST", "fiscal_year_end": bad}
        )
        assert resp.status_code == 422, bad
    for good in ("12-31", "02-28", "06-30", "09-30"):
        owner.create_entity(f"FORGE-TEST {good}", fiscal_year_end=good)
    # The database enforces the same rule (migration 0004), even for privileged inserts.
    with pytest.raises(psycopg.errors.CheckViolation):
        admin.execute(
            "INSERT INTO entity (id, tenant_id, legal_name, fiscal_year_end, created_by) "
            "SELECT gen_random_uuid(), %s, 'FORGE-TEST', '02-31', user_id "
            "FROM app_user_membership WHERE tenant_id = %s LIMIT 1",
            (tenant, tenant),
        )


def test_owned_organisations_are_capped(new_actor: Any) -> None:
    """Review M3 closing F-01: per-tenant limits cannot be bypassed by creating tenants
    at will; the cap is per user and does not affect other users."""
    actor = new_actor()
    for n in range(MAX_OWNED_TENANTS):
        actor.create_tenant(f"FORGE-TEST Studio {n}")
    resp = actor.request("POST", "/api/v1/tenants", json={"name": "FORGE-TEST in eccesso"})
    assert (resp.status_code, resp.json()["code"]) == (409, "tenant_limit")
    assert resp.headers["content-type"].startswith("application/problem+json")
    names = [m["tenant_name"] for m in actor.request("GET", "/api/v1/me").json()["memberships"]]
    assert "FORGE-TEST in eccesso" not in names and len(names) == MAX_OWNED_TENANTS
    new_actor().create_tenant("FORGE-TEST altro utente")
