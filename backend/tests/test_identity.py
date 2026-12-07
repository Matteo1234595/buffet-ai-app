"""Identity = (issuer, subject) and configurable claim mapping (ADR-015 §6.2-6.3, TD-02).

The IdP "shapes" below reproduce how each candidate of ADR-015 emits MFA in synthetic
tokens. They pin the mapping logic; they do not prove that a real IdP is configured
correctly (that needs a contract test against the real IdP, D-08).
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from forge.api.app import create_app
from forge.config import Settings
from forge.platform.db import system_transaction
from forge.platform.identity.tokens import ClaimMapping, StaticKeyTokenVerifier
from tests.conftest import AUDIENCE, ISSUER, SigningKey

OTHER_ISSUER = "https://other-idp.forge-test.invalid/"


def _token(key: SigningKey, subject: str, issuer: str = ISSUER, **claims: Any) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": subject,
        "iss": issuer,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 300,
    }
    payload.update(claims)
    return jwt.encode(payload, key.private_pem, algorithm="RS256")


def _client(
    settings: Settings,
    engine: Engine,
    key: SigningKey,
    *,
    issuer: str = ISSUER,
    mapping: ClaimMapping | None = None,
) -> TestClient:
    verifier = StaticKeyTokenVerifier(
        key.public_pem, issuer, AUDIENCE, settings.oidc_algorithms, claim_mapping=mapping
    )
    return TestClient(create_app(settings, engine=engine, verifier=verifier))


def _get(client: TestClient, path: str, token: str, tenant: str | None = None) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant:
        headers["X-Forge-Tenant"] = tenant
    return client.get(path, headers=headers)


# --- (issuer, subject) ------------------------------------------------------------------


def test_same_subject_from_two_issuers_is_two_users(
    settings: Settings, engine: Engine, signing_key: SigningKey, admin: psycopg.Connection[Any]
) -> None:
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    first = _client(settings, engine, signing_key)
    second = _client(settings, engine, signing_key, issuer=OTHER_ISSUER)
    a = _get(first, "/api/v1/me", _token(signing_key, subject)).json()["user_id"]
    b = _get(second, "/api/v1/me", _token(signing_key, subject, OTHER_ISSUER)).json()["user_id"]
    assert a != b
    # Logging in again with each identity returns the same user as before.
    assert _get(first, "/api/v1/me", _token(signing_key, subject)).json()["user_id"] == a
    rows = admin.execute(
        "SELECT issuer, user_id::text FROM app_user_identity WHERE subject = %s ORDER BY issuer",
        (subject,),
    ).fetchall()
    assert rows == [(ISSUER, a), (OTHER_ISSUER, b)]
    # The deprecated column is no longer written.
    assert admin.execute(
        "SELECT count(*) FROM app_user WHERE id = ANY(%s::uuid[]) AND idp_subject IS NOT NULL",
        ([a, b],),
    ).fetchone() == (0,)


def test_other_issuer_cannot_reach_memberships_of_same_subject(
    settings: Settings, engine: Engine, signing_key: SigningKey
) -> None:
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    first = _client(settings, engine, signing_key)
    token = _token(signing_key, subject, amr=["pwd", "mfa"])
    created = first.post(
        "/api/v1/tenants",
        json={"name": "FORGE-TEST Studio Issuer"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert created.status_code == 201
    tenant = str(created.json()["id"])
    second = _client(settings, engine, signing_key, issuer=OTHER_ISSUER)
    other = _token(signing_key, subject, OTHER_ISSUER, amr=["pwd", "mfa"])
    assert _get(second, "/api/v1/me", other).json()["memberships"] == []
    assert _get(second, "/api/v1/tenant", other, tenant).status_code == 404


def test_upsert_refuses_to_attach_identity_to_existing_user(
    engine: Engine, admin: psycopg.Connection[Any]
) -> None:
    existing = uuid.uuid4()
    admin.execute("INSERT INTO app_user (id) VALUES (%s)", (existing,))
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    with pytest.raises(IntegrityError), system_transaction(engine) as conn:
        conn.execute(
            text("SELECT forge_upsert_user(:id, :iss, :sub, NULL, NULL)"),
            {"id": existing, "iss": ISSUER, "sub": subject},
        )
    assert admin.execute(
        "SELECT count(*) FROM app_user_identity WHERE subject = %s", (subject,)
    ).fetchone() == (0,)


def test_upsert_rejects_invalid_identity(engine: Engine) -> None:
    for issuer, subject in ((None, "FORGE-TEST-x"), ("", "FORGE-TEST-x"), (ISSUER, "")):
        with pytest.raises(IntegrityError), system_transaction(engine) as conn:
            conn.execute(
                text("SELECT forge_upsert_user(:id, :iss, :sub, NULL, NULL)"),
                {"id": uuid.uuid4(), "iss": issuer, "sub": subject},
            )


def test_runtime_roles_cannot_read_or_write_identities(
    engine: Engine, worker_engine: Engine, admin: psycopg.Connection[Any]
) -> None:
    for eng in (engine, worker_engine):
        for stmt in (
            "SELECT count(*) FROM app_user_identity",
            "INSERT INTO app_user_identity (issuer, subject, user_id) "
            "VALUES ('https://x.invalid/', 'FORGE-TEST-x', gen_random_uuid())",
        ):
            with pytest.raises((ProgrammingError, DBAPIError)), eng.begin() as conn:
                conn.execute(text(stmt))
    row = admin.execute(
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
        "WHERE relname = 'app_user_identity' AND relkind = 'r'"
    ).fetchone()
    assert row == (True, True)


def test_upsert_function_is_definer_and_not_public(admin: psycopg.Connection[Any]) -> None:
    rows = admin.execute(
        "SELECT oidvectortypes(p.proargtypes), r.rolname, p.prosecdef, "
        "has_function_privilege('public', p.oid, 'EXECUTE'), "
        "has_function_privilege('forge_app', p.oid, 'EXECUTE') "
        "FROM pg_proc p JOIN pg_roles r ON r.oid = p.proowner "
        "WHERE p.proname = 'forge_upsert_user'"
    ).fetchall()
    assert rows == [("uuid, text, text, text, text", "forge_definer", True, False, True)]


# --- claim mapping ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mapping", "claims", "expected"),
    [
        # Default (Zitadel, Keycloak with amr mapper): RFC 8176 amr.
        (ClaimMapping(), {"amr": ["pwd", "mfa"]}, True),
        (ClaimMapping(), {"amr": ["pwd", "otp"]}, False),
        # amr must be an array (RFC 8176): a bare string asserts nothing (review I-03).
        (ClaimMapping(), {"amr": "mfa"}, False),
        (ClaimMapping(), {}, False),
        (ClaimMapping(), {"amr": [1, None, {"mfa": True}]}, False),
        (ClaimMapping(), {"amr": {"mfa": True}}, False),
        # acr is ignored unless acr values are configured.
        (ClaimMapping(), {"acr": "gold"}, False),
        # Keycloak LoA through acr.
        (ClaimMapping(acr_values=("2", "3")), {"acr": "2"}, True),
        (ClaimMapping(acr_values=("2", "3")), {"acr": "1"}, False),
        (ClaimMapping(acr_values=("2",)), {"acr": ["2"]}, False),
        # Auth0: namespaced custom claim set by an Action.
        (
            ClaimMapping(mfa_claim="https://forge.example/amr", mfa_values=("mfa", "otp")),
            {"https://forge.example/amr": ["otp"]},
            True,
        ),
        (
            ClaimMapping(mfa_claim="https://forge.example/amr"),
            {"https://forge.example/amr": "mfa"},
            True,
        ),
        (
            ClaimMapping(mfa_claim="https://forge.example/amr"),
            {"amr": ["mfa"]},
            False,
        ),
    ],
)
def test_mfa_mapping(mapping: ClaimMapping, claims: dict[str, Any], expected: bool) -> None:
    assert mapping.mfa_asserted(claims) is expected


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mfa_claim": ""},
        {"mfa_claim": "sub"},
        {"email_claim": "iss"},
        {"name_claim": "aud"},
        {"mfa_claim": "acr"},
        # Review I-04: profile claims are user-editable; single factors are not MFA.
        {"mfa_claim": "preferred_username"},
        {"mfa_claim": "nickname"},
        {"mfa_claim": "upn", "email_claim": "upn"},
        {"mfa_claim": "x-mfa", "name_claim": "x-mfa"},
        {"mfa_values": ("pwd", "mfa")},
        {"mfa_values": ("kba",)},
        {"mfa_values": ()},
        {"mfa_values": ("",)},
        {"acr_values": ("",)},
    ],
)
def test_invalid_mapping_refused(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        ClaimMapping(**kwargs)


def test_owner_mfa_through_custom_claim(
    settings: Settings, engine: Engine, signing_key: SigningKey
) -> None:
    claim = "https://forge.example/amr"
    client = _client(
        settings, engine, signing_key, mapping=ClaimMapping(mfa_claim=claim, mfa_values=("otp",))
    )
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    with_mfa = _token(signing_key, subject, **{claim: ["otp"]})
    created = client.post(
        "/api/v1/tenants",
        json={"name": "FORGE-TEST Studio Mapping"},
        headers={"Authorization": f"Bearer {with_mfa}"},
    )
    assert created.status_code == 201
    tenant = str(created.json()["id"])
    assert _get(client, "/api/v1/tenant", with_mfa, tenant).status_code == 200
    # The standard claim means nothing to this mapping: same subject, refused.
    standard_only = _token(signing_key, subject, amr=["pwd", "mfa"])
    assert _get(client, "/api/v1/tenant", standard_only, tenant).status_code == 403


def test_owner_mfa_through_acr(settings: Settings, engine: Engine, signing_key: SigningKey) -> None:
    client = _client(settings, engine, signing_key, mapping=ClaimMapping(acr_values=("2",)))
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    strong = _token(signing_key, subject, acr="2")
    created = client.post(
        "/api/v1/tenants",
        json={"name": "FORGE-TEST Studio Acr"},
        headers={"Authorization": f"Bearer {strong}"},
    )
    assert created.status_code == 201
    tenant = str(created.json()["id"])
    assert _get(client, "/api/v1/tenant", strong, tenant).status_code == 200
    assert (
        _get(client, "/api/v1/tenant", _token(signing_key, subject, acr="1"), tenant).status_code
        == 403
    )


def test_profile_claims_are_mapped_and_bounded(
    settings: Settings, engine: Engine, signing_key: SigningKey, admin: psycopg.Connection[Any]
) -> None:
    client = _client(
        settings,
        engine,
        signing_key,
        mapping=ClaimMapping(email_claim="upn", name_claim="preferred_username"),
    )
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    token = _token(
        signing_key,
        subject,
        upn="forge-test@example.invalid",
        preferred_username="FORGE-TEST Utente",
        email="ignored@example.invalid",
    )
    uid = _get(client, "/api/v1/me", token).json()["user_id"]
    row = admin.execute("SELECT email, display_name FROM app_user WHERE id = %s", (uid,)).fetchone()
    assert row == ("forge-test@example.invalid", "FORGE-TEST Utente")
    too_long = _token(signing_key, subject, upn="a" * 321, preferred_username="n" * 201)
    _get(client, "/api/v1/me", too_long)
    row = admin.execute("SELECT email, display_name FROM app_user WHERE id = %s", (uid,)).fetchone()
    assert row == (None, None)


def test_verifier_refuses_unusable_issuer(signing_key: SigningKey) -> None:
    for issuer in ("", "https://x.invalid/" + "a" * 2048):
        with pytest.raises(ValueError, match="issuer"):
            StaticKeyTokenVerifier(signing_key.public_pem, issuer, AUDIENCE, ("RS256",))


# --- review I-07 / I-08 ------------------------------------------------------------------


def test_every_public_table_has_forced_rls(admin: psycopg.Connection[Any]) -> None:
    """Not only tenant tables: a migration that lifts FORCE (as 0005 does temporarily)
    must restore it, or the table owner would read without RLS (review I-07)."""
    rows = admin.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname <> 'alembic_version' "
        "AND NOT (c.relrowsecurity AND c.relforcerowsecurity)"
    ).fetchall()
    assert rows == []
    tables = {
        r[0]
        for r in admin.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename <> 'alembic_version'"
        )
    }
    assert {"app_user", "app_user_identity", "tenant"} <= tables


def test_concurrent_first_logins_create_one_user(engine: Engine) -> None:
    """Two first logins of the same identity: the second waits and gets the same user."""
    subject = f"FORGE-TEST-{uuid.uuid4().hex[:12]}"
    call = text("SELECT forge_upsert_user(:id, :iss, :sub, NULL, NULL)")
    results: list[Any] = []
    with engine.connect() as first:
        tx = first.begin()
        winner = first.execute(
            call, {"id": uuid.uuid4(), "iss": ISSUER, "sub": subject}
        ).scalar_one()

        def second_login() -> None:
            with engine.begin() as second:
                results.append(
                    second.execute(
                        call, {"id": uuid.uuid4(), "iss": ISSUER, "sub": subject}
                    ).scalar_one()
                )

        thread = threading.Thread(target=second_login)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "the second login must wait for the first transaction"
        tx.commit()
        thread.join(timeout=10)
    assert results == [winner]


def test_new_identity_is_a_security_event(new_actor: Any, caplog: pytest.LogCaptureFixture) -> None:
    actor = new_actor()
    with caplog.at_level("WARNING", logger="forge.security"):
        uid = actor.user_id()
        actor.user_id()
    created = [r for r in caplog.records if getattr(r, "event", "") == "security.identity_created"]
    assert [getattr(r, "user_id", None) for r in created] == [uid]
    assert all(actor.subject not in r.getMessage() for r in caplog.records)
