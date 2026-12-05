"""Tenant isolation through the HTTP API (TEST_PLAN.md §4: ISO-05, ISO-09). Blocking.

ISO-05 enumerates every route with path parameters: adding an endpoint with a new
parameter name makes this test fail until the parameter is mapped below.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import add_member

pytestmark = pytest.mark.isolation

BODIES: dict[tuple[str, str], dict[str, Any]] = {
    ("PATCH", "/api/v1/entities/{entity_id}"): {"legal_name": "FORGE-TEST hacked"},
    ("PUT", "/api/v1/entities/{entity_id}/access/{user_id}"): {"access_level": "write"},
}


def test_iso05_foreign_resources_are_not_found(client: TestClient, new_actor: Any) -> None:
    alice, bob = new_actor(), new_actor()
    tenant_a = alice.create_tenant("FORGE-TEST Studio A")
    entity_a = alice.create_entity("FORGE-TEST Cliente A S.r.l.")
    alice_id = alice.user_id()
    bob.create_tenant("FORGE-TEST Studio B")
    params = {"entity_id": entity_a, "user_id": alice_id}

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
