"""Alembic environment. Migrations run as the forge_owner role."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine

config = context.config


def _url() -> str:
    url = config.attributes.get("database_url") or os.environ.get("FORGE_MIGRATIONS_DATABASE_URL")
    if not url:
        raise RuntimeError("Set FORGE_MIGRATIONS_DATABASE_URL (forge_owner connection)")
    return str(url)


def run_migrations_online() -> None:
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported")
run_migrations_online()
