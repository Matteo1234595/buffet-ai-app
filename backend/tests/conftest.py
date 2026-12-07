"""Shared fixtures: a throw-away PostgreSQL database, a signing key and API actors.

Only synthetic data is used (CLAUDE.md §2.8). The admin connection URL comes from
FORGE_TEST_ADMIN_DATABASE_URL (default: local socket as the current OS user).
"""

from __future__ import annotations

import os
import secrets
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from forge.api.app import create_app
from forge.config import Environment, Settings
from forge.devtools.db_bootstrap import bootstrap, drop_database
from forge.ingestion.storage import LocalDocumentStore
from forge.platform.db import make_engine
from forge.platform.identity.tokens import StaticKeyTokenVerifier

BACKEND_DIR = Path(__file__).resolve().parents[1]
ISSUER = "https://idp.forge-test.invalid/"
AUDIENCE = "forge-api-test"


@dataclass(frozen=True)
class DbInfo:
    name: str
    admin_url: str
    owner_url: str
    app_url: str
    worker_url: str


@pytest.fixture(scope="session")
def test_db() -> Iterator[DbInfo]:
    admin_base = os.environ.get("FORGE_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
    host = os.environ.get("FORGE_TEST_DB_HOST", "localhost")
    port = os.environ.get("FORGE_TEST_DB_PORT", "5432")
    name = f"forge_test_{secrets.token_hex(4)}"
    owner_pw, app_pw, worker_pw = (secrets.token_urlsafe(24) for _ in range(3))
    bootstrap(admin_base, name, owner_pw, app_pw, worker_pw)
    db = DbInfo(
        name=name,
        admin_url=psycopg.conninfo.make_conninfo(admin_base, dbname=name),
        owner_url=f"postgresql+psycopg://forge_owner:{owner_pw}@{host}:{port}/{name}",
        app_url=f"postgresql+psycopg://forge_app:{app_pw}@{host}:{port}/{name}",
        worker_url=f"postgresql+psycopg://forge_worker:{worker_pw}@{host}:{port}/{name}",
    )
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["database_url"] = db.owner_url
    command.upgrade(cfg, "head")
    try:
        yield db
    finally:
        drop_database(admin_base, name)


@pytest.fixture(scope="session")
def engine(test_db: DbInfo) -> Iterator[Engine]:
    eng = make_engine(test_db.app_url)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def worker_engine(test_db: DbInfo) -> Iterator[Engine]:
    eng = make_engine(test_db.worker_url)
    yield eng
    eng.dispose()


@pytest.fixture
def admin(test_db: DbInfo) -> Iterator[psycopg.Connection[Any]]:
    """Superuser connection to the test database (bypasses RLS): fixtures only."""
    with psycopg.connect(test_db.admin_url, autocommit=True) as conn:
        yield conn


@dataclass(frozen=True)
class SigningKey:
    private_pem: bytes
    public_pem: str
    public_key_file: Path


@pytest.fixture(scope="session")
def signing_key(tmp_path_factory: pytest.TempPathFactory) -> SigningKey:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    path = tmp_path_factory.mktemp("keys") / "public.pem"
    path.write_text(public_pem)
    return SigningKey(private_pem, public_pem, path)


def make_token(
    key: SigningKey,
    subject: str,
    *,
    amr: list[str] | None = None,
    audience: str = AUDIENCE,
    issuer: str = ISSUER,
    expires_in: int = 300,
    email: str | None = None,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": subject,
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + expires_in,
        "amr": amr if amr is not None else ["pwd", "mfa"],
    }
    if email:
        claims["email"] = email
    return jwt.encode(claims, key.private_pem, algorithm="RS256")


@pytest.fixture(scope="session")
def settings(test_db: DbInfo, signing_key: SigningKey) -> Settings:
    return Settings(
        environment=Environment.TEST,
        database_url=test_db.app_url,
        oidc_issuer=ISSUER,
        oidc_audience=AUDIENCE,
        oidc_jwks_url=None,
        oidc_static_public_key_file=str(signing_key.public_key_file),
        oidc_algorithms=("RS256",),
    )


@pytest.fixture(scope="session")
def document_store(tmp_path_factory: pytest.TempPathFactory) -> LocalDocumentStore:
    return LocalDocumentStore(tmp_path_factory.mktemp("documents"))


@pytest.fixture(scope="session")
def client(
    settings: Settings,
    engine: Engine,
    signing_key: SigningKey,
    document_store: LocalDocumentStore,
) -> TestClient:
    verifier = StaticKeyTokenVerifier(
        signing_key.public_pem, ISSUER, AUDIENCE, settings.oidc_algorithms
    )
    app = create_app(settings, engine=engine, verifier=verifier, document_store=document_store)
    return TestClient(app, raise_server_exceptions=False)


@dataclass
class Actor:
    """A synthetic user calling the API."""

    client: TestClient
    key: SigningKey
    subject: str = field(default_factory=lambda: f"FORGE-TEST-{uuid.uuid4().hex[:12]}")
    amr: list[str] = field(default_factory=lambda: ["pwd", "mfa"])
    tenant_id: str | None = None

    def headers(self, tenant: str | None = None) -> dict[str, str]:
        h = {"Authorization": f"Bearer {make_token(self.key, self.subject, amr=self.amr)}"}
        if tenant or self.tenant_id:
            h["X-Forge-Tenant"] = str(tenant or self.tenant_id)
        return h

    def request(self, method: str, url: str, tenant: str | None = None, **kw: Any) -> Any:
        return self.client.request(method, url, headers=self.headers(tenant), **kw)

    def user_id(self) -> str:
        return str(self.request("GET", "/api/v1/me").json()["user_id"])

    def create_tenant(self, name: str = "FORGE-TEST Studio") -> str:
        resp = self.request("POST", "/api/v1/tenants", json={"name": name})
        assert resp.status_code == 201, resp.text
        self.tenant_id = str(resp.json()["id"])
        return self.tenant_id

    def create_entity(
        self, legal_name: str = "FORGE-TEST Alfa S.r.l.", fiscal_year_end: str = "12-31"
    ) -> str:
        resp = self.request(
            "POST",
            "/api/v1/entities",
            json={"legal_name": legal_name, "fiscal_year_end": fiscal_year_end},
        )
        assert resp.status_code == 201, resp.text
        return str(resp.json()["id"])


@pytest.fixture
def new_actor(client: TestClient, signing_key: SigningKey) -> Any:
    def factory(**kw: Any) -> Actor:
        return Actor(client=client, key=signing_key, **kw)

    return factory


def add_member(admin: psycopg.Connection[Any], tenant_id: str, user_id: str, role: str) -> None:
    admin.execute(
        "INSERT INTO app_user_membership (tenant_id, user_id, role) VALUES (%s, %s, %s)",
        (tenant_id, user_id, role),
    )
