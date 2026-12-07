"""Migrations are reversible: upgrade -> downgrade -> upgrade on a scratch database."""

from __future__ import annotations

import os
import secrets
import uuid

import psycopg
import pytest
from alembic import command
from alembic.config import Config

from forge.devtools.db_bootstrap import bootstrap, drop_database
from tests.conftest import BACKEND_DIR


def test_upgrade_downgrade_upgrade() -> None:
    admin = os.environ.get("FORGE_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
    host = os.environ.get("FORGE_TEST_DB_HOST", "localhost")
    port = os.environ.get("FORGE_TEST_DB_PORT", "5432")
    name = f"forge_mig_{secrets.token_hex(4)}"
    owner_pw = secrets.token_urlsafe(24)
    bootstrap(admin, name, owner_pw, secrets.token_urlsafe(24), secrets.token_urlsafe(24))
    try:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        cfg.attributes["database_url"] = (
            f"postgresql+psycopg://forge_owner:{owner_pw}@{host}:{port}/{name}"
        )
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        with psycopg.connect(psycopg.conninfo.make_conninfo(admin, dbname=name)) as conn:
            remaining = conn.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            ).fetchone()
        assert remaining == (0,)
        command.upgrade(cfg, "head")
    finally:
        drop_database(admin, name)


def test_0005_backfills_identities_and_downgrades(monkeypatch: pytest.MonkeyPatch) -> None:
    """Existing users get (issuer, subject); the issuer is never guessed (ADR-015 §6.3)."""
    monkeypatch.delenv("FORGE_MIGRATION_BACKFILL_ISSUER", raising=False)
    # The runtime issuer is never used for the backfill (review I-01).
    monkeypatch.setenv("FORGE_OIDC_ISSUER", "https://new-idp.forge-test.invalid/")
    admin = os.environ.get("FORGE_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
    host = os.environ.get("FORGE_TEST_DB_HOST", "localhost")
    port = os.environ.get("FORGE_TEST_DB_PORT", "5432")
    name = f"forge_mig_{secrets.token_hex(4)}"
    owner_pw = secrets.token_urlsafe(24)
    bootstrap(admin, name, owner_pw, secrets.token_urlsafe(24), secrets.token_urlsafe(24))
    issuer = "https://idp.forge-test.invalid/"
    try:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        cfg.attributes["database_url"] = (
            f"postgresql+psycopg://forge_owner:{owner_pw}@{host}:{port}/{name}"
        )
        command.upgrade(cfg, "0004")
        conninfo = psycopg.conninfo.make_conninfo(admin, dbname=name)
        old_user = uuid.uuid4()
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO app_user (id, idp_subject, email) VALUES (%s, %s, %s)",
                (old_user, "FORGE-TEST-legacy", "legacy@example.invalid"),
            )
        with pytest.raises(RuntimeError, match="FORGE_MIGRATION_BACKFILL_ISSUER"):
            command.upgrade(cfg, "0005")
        for bad in ("http://idp.forge-test.invalid/", issuer + " ", "https://a b/"):
            monkeypatch.setenv("FORGE_MIGRATION_BACKFILL_ISSUER", bad)
            with pytest.raises(RuntimeError, match="https://"):
                command.upgrade(cfg, "0005")
        monkeypatch.setenv("FORGE_MIGRATION_BACKFILL_ISSUER", issuer)
        command.upgrade(cfg, "head")
        with psycopg.connect(conninfo, autocommit=True) as conn:
            rows = conn.execute("SELECT issuer, subject, user_id FROM app_user_identity").fetchall()
            assert rows == [(issuer, "FORGE-TEST-legacy", old_user)]
            # The legacy user logs in again: same user, no duplicate.
            again = conn.execute(
                "SELECT forge_upsert_user(%s, %s, %s, NULL, NULL)",
                (uuid.uuid4(), issuer, "FORGE-TEST-legacy"),
            ).fetchone()
            assert again == (old_user,)
            new_user = conn.execute(
                "SELECT forge_upsert_user(%s, %s, %s, NULL, NULL)",
                (uuid.uuid4(), issuer, "FORGE-TEST-new"),
            ).fetchone()
            assert new_user is not None
            # Same subject from another issuer: a distinct user that the old schema
            # cannot represent, so the downgrade must refuse instead of merging.
            clash = conn.execute(
                "SELECT forge_upsert_user(%s, %s, %s, NULL, NULL)",
                (uuid.uuid4(), "https://other.forge-test.invalid/", "FORGE-TEST-new"),
            ).fetchone()
            assert clash is not None and clash != new_user
        # Review I-02: subjects of several issuers cannot go back into idp_subject.
        with pytest.raises(RuntimeError, match="several issuers"):
            command.downgrade(cfg, "0004")
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute("DELETE FROM app_user_identity WHERE user_id = %s", (clash[0],))
            conn.execute("DELETE FROM app_user WHERE id = %s", (clash[0],))
        command.downgrade(cfg, "0004")
        with psycopg.connect(conninfo, autocommit=True) as conn:
            subjects = dict(conn.execute("SELECT idp_subject, id FROM app_user").fetchall())
            assert subjects == {"FORGE-TEST-legacy": old_user, "FORGE-TEST-new": new_user[0]}
            forced = conn.execute(
                "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'app_user'"
            ).fetchone()
            assert forced == (True,)
    finally:
        drop_database(admin, name)
