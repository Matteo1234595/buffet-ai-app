"""Health checks, Problem Details, request correlation, security headers."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_security_headers_and_request_id(client: TestClient) -> None:
    resp = client.get("/healthz", headers={"X-Request-ID": "abc12345-req"})
    # Review F-19: the server id is authoritative; the client id is echoed separately.
    assert resp.headers["x-request-id"] != "abc12345-req"
    assert len(resp.headers["x-request-id"]) == 32
    assert resp.headers["x-client-request-id"] == "abc12345-req"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert "max-age" in resp.headers["strict-transport-security"]
    unsafe = client.get("/healthz", headers={"X-Request-ID": "bad id\nInjected: 1"})
    assert "x-client-request-id" not in unsafe.headers


def test_docs_disabled_outside_development(client: TestClient) -> None:
    # Review F-15: the test app runs with FORGE_ENV=test.
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/docs").status_code == 404


def test_unhandled_error_is_generic_with_security_headers(client: TestClient) -> None:
    """Review F-07/F-08: a 500 leaks nothing and still carries the security headers."""
    secret_value = "FORGE-TEST-IT01234567890"

    @client.app.get("/__boom")  # type: ignore[attr-defined]
    def boom() -> None:
        raise RuntimeError(f"Failing row contains ({secret_value})")

    resp = client.get("/__boom")
    assert resp.status_code == 500
    assert secret_value not in resp.text
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers.get("x-request-id")


def test_validation_errors_do_not_echo_values(new_actor: Any) -> None:
    owner = new_actor()
    owner.create_tenant()
    secret_value = "FORGE-TEST-SENSITIVE-" + "9" * 400
    resp = owner.request(
        "POST", "/api/v1/entities", json={"legal_name": secret_value, "fiscal_year_end": "12-31"}
    )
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
