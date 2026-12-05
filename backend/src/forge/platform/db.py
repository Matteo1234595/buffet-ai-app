"""Database access with mandatory tenant context.

Every query on tenant data runs inside ``tenant_transaction``, which sets the
``app.tenant_id`` (and ``app.user_id``) GUCs with ``SET LOCAL`` semantics. Row-Level
Security policies filter on those values; without them, tenant queries fail.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, create_engine, text


def make_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True, future=True)


def _set_local(conn: Connection, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:name, :value, true)"), {"name": name, "value": value})


@contextmanager
def tenant_transaction(
    engine: Engine, tenant_id: UUID, user_id: UUID | None = None
) -> Iterator[Connection]:
    """Open a transaction bound to one tenant. Commits on success, rolls back on error."""
    with engine.begin() as conn:
        _set_local(conn, "app.tenant_id", str(tenant_id))
        if user_id is not None:
            _set_local(conn, "app.user_id", str(user_id))
        yield conn


@contextmanager
def user_transaction(engine: Engine, user_id: UUID) -> Iterator[Connection]:
    """Transaction bound to an authenticated user but no tenant yet (membership lookup)."""
    with engine.begin() as conn:
        _set_local(conn, "app.user_id", str(user_id))
        yield conn


@contextmanager
def system_transaction(engine: Engine) -> Iterator[Connection]:
    """Transaction without tenant context: only SECURITY DEFINER functions are usable."""
    with engine.begin() as conn:
        yield conn
