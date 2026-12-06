"""Authentication: OIDC token validation and MFA enforcement for privileged roles."""

from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from forge.platform.identity.tokens import StaticKeyTokenVerifier
from tests.conftest import AUDIENCE, ISSUER, SigningKey, add_member, make_token


def _get(client: TestClient, token: str | None) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get("/api/v1/me", headers=headers)


def test_missing_token_is_401_problem(client: TestClient) -> None:
    resp = _get(client, None)
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"expires_in": -120},
        {"audience": "another-api"},
        {"issuer": "https://evil.invalid/"},
    ],
)
def test_invalid_claims_rejected(client: TestClient, signing_key: SigningKey, kwargs: Any) -> None:
    token = make_token(signing_key, "FORGE-TEST-claims", **kwargs)
    assert _get(client, token).status_code == 401


def test_token_signed_by_other_key_rejected(client: TestClient) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = other.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    now = int(time.time())
    token = jwt.encode(
        {"sub": "FORGE-TEST-x", "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 60},
        pem,
        algorithm="RS256",
    )
    assert _get(client, token).status_code == 401


def test_symmetric_and_none_algorithms_rejected(
    client: TestClient, signing_key: SigningKey
) -> None:
    now = int(time.time())
    claims = {"sub": "FORGE-TEST-x", "iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 60}
    # HS256 signed with the *public* key: classic algorithm-confusion attack.
    hs = jwt.encode(claims, "x" * 64, algorithm="HS256")
    assert _get(client, hs).status_code == 401
    unsigned = jwt.encode(claims, None, algorithm="none")
    assert _get(client, unsigned).status_code == 401
    assert _get(client, "not-a-jwt").status_code == 401


def test_verifier_refuses_symmetric_configuration(signing_key: SigningKey) -> None:
    with pytest.raises(ValueError, match="asymmetric"):
        StaticKeyTokenVerifier(signing_key.public_pem, ISSUER, AUDIENCE, ("HS256",))


def test_user_provisioned_once_per_subject(new_actor: Any) -> None:
    actor = new_actor()
    first, second = actor.user_id(), actor.user_id()
    assert first == second


def test_owner_without_mfa_is_refused(new_actor: Any) -> None:
    owner = new_actor()
    tenant = owner.create_tenant()
    no_mfa = new_actor(subject=owner.subject, amr=["pwd"], tenant_id=tenant)
    resp = no_mfa.request("GET", "/api/v1/tenant")
    assert resp.status_code == 403
    assert "più fattori" in resp.json()["detail"]
    assert owner.request("GET", "/api/v1/tenant").status_code == 200


def test_viewer_without_mfa_is_allowed(admin: Any, new_actor: Any) -> None:
    owner, viewer = new_actor(), new_actor(amr=["pwd"])
    tenant = owner.create_tenant()
    add_member(admin, tenant, viewer.user_id(), "viewer")
    assert viewer.request("GET", "/api/v1/tenant", tenant=tenant).status_code == 200


def test_expired_membership_is_ignored(admin: Any, new_actor: Any) -> None:
    owner, auditor = new_actor(), new_actor()
    tenant = owner.create_tenant()
    uid = auditor.user_id()
    admin.execute(
        "INSERT INTO app_user_membership (tenant_id, user_id, role, expires_at) "
        "VALUES (%s, %s, 'external_auditor', now() - interval '1 day')",
        (tenant, uid),
    )
    assert auditor.request("GET", "/api/v1/tenant", tenant=tenant).status_code == 404
    assert auditor.request("GET", "/api/v1/me").json()["memberships"] == []


def test_token_issued_in_the_future_is_rejected(
    client: TestClient, signing_key: SigningKey
) -> None:
    # Review R-15: PyJWT rejects iat beyond the leeway (ImmatureSignatureError); pin it.
    now = int(time.time())
    claims = {
        "sub": "FORGE-TEST-future",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now + 600,
        "exp": now + 900,
        "amr": ["pwd", "mfa"],
    }
    token = jwt.encode(claims, signing_key.private_pem, algorithm="RS256")
    assert _get(client, token).status_code == 401
