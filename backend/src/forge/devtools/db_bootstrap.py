"""Create the Forge database and roles on a PostgreSQL cluster (local dev, CI, tests).

Passwords are taken from environment variables and never written to disk. In
staging/production the same roles are provisioned through infrastructure-as-code.

Usage:
    FORGE_ADMIN_DATABASE_URL=postgresql://postgres@localhost/postgres \
    FORGE_OWNER_PASSWORD=... FORGE_APP_PASSWORD=... FORGE_WORKER_PASSWORD=... \
    python -m forge.devtools.db_bootstrap forge_dev

Roles:
- forge_owner  LOGIN, owns tables, runs migrations. Member of forge_definer only so that
               migrations can hand functions over to it: never give it to the runtime.
- forge_app    LOGIN, API runtime: DML only.
- forge_worker LOGIN, job worker: inherits forge_app and is the only role allowed to
               claim jobs across tenants (SECURITY.md, review F-04).
- forge_definer NOLOGIN BYPASSRLS, owns the SECURITY DEFINER functions.
"""

from __future__ import annotations

import os
import re
import sys

import psycopg
from psycopg import sql

_DB_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def bootstrap(
    admin_url: str,
    db_name: str,
    owner_password: str,
    app_password: str,
    worker_password: str,
) -> None:
    if not _DB_NAME.match(db_name):
        raise ValueError("Invalid database name")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        for role, attrs, password in (
            ("forge_owner", "LOGIN NOBYPASSRLS NOSUPERUSER NOCREATEROLE", owner_password),
            ("forge_app", "LOGIN NOBYPASSRLS NOSUPERUSER NOCREATEROLE", app_password),
            ("forge_worker", "LOGIN NOBYPASSRLS NOSUPERUSER NOCREATEROLE", worker_password),
            ("forge_definer", "NOLOGIN BYPASSRLS NOSUPERUSER NOCREATEROLE", None),
        ):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            stmt = sql.SQL("{} ROLE {} " + attrs).format(sql.SQL(verb), sql.Identifier(role))
            if password is not None:
                stmt = stmt + sql.SQL(" PASSWORD {}").format(sql.Literal(password))
            conn.execute(stmt)
        conn.execute("GRANT forge_definer TO forge_owner")
        conn.execute("GRANT forge_app TO forge_worker")
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)).fetchone():
            conn.execute(
                sql.SQL("CREATE DATABASE {} OWNER forge_owner").format(sql.Identifier(db_name))
            )
        conn.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(db_name))
        )
        for role in ("forge_app", "forge_worker"):
            conn.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(db_name), sql.Identifier(role)
                )
            )


def drop_database(admin_url: str, db_name: str) -> None:
    if not _DB_NAME.match(db_name):
        raise ValueError("Invalid database name")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db_name))
        )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        admin_url = os.environ["FORGE_ADMIN_DATABASE_URL"]
        owner_pw = os.environ["FORGE_OWNER_PASSWORD"]
        app_pw = os.environ["FORGE_APP_PASSWORD"]
        worker_pw = os.environ["FORGE_WORKER_PASSWORD"]
    except KeyError as exc:
        print(f"Missing environment variable: {exc.args[0]}")
        return 2
    bootstrap(admin_url, sys.argv[1], owner_pw, app_pw, worker_pw)
    print(f"Database {sys.argv[1]} and roles ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
