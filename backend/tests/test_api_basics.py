"""Health checks, Problem Details, request correlation, security headers."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_security_headers_and_request_id(client: TestClient) -> None:
    resp = client.get("/healthz", headers={"X-Request-ID": "abc12345-req"})
    assert resp.headers["x-request-id"] == "abc12345-req"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    unsafe = client.get("/healthz", headers={"X-Request-ID": "bad id\nInjected: 1"})
    assert unsafe.headers["x-request-id"] != "bad id\nInjected: 1"


def test_validation_errors_do_not_echo_values(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    secret_value = "FORGE-TEST-SENSITIVE-" + "9" * 400
    resp = owner.request("POST", "/api/v1/entities", json={"legal_name": secret_value})
    assert resp.status_code == 422
    body = resp.json()
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert body["status"] == 422 and body["trace_id"]
    assert secret_value not in resp.text
    assert body["errors"][0]["loc"] == ["body", "legal_name"]


def test_unknown_route_is_problem_404(client: TestClient) -> None:
    resp = client.get("/api/v1/nope")
    assert resp.status_code == 404
    assert resp.json()["title"] == "Risorsa non trovata"
