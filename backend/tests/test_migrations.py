"""Migrations are reversible: upgrade -> downgrade -> upgrade on a scratch database."""

from __future__ import annotations

import os
import secrets

import psycopg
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
