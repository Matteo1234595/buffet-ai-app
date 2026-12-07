"""User provisioning and tenant membership lookups.

These run before a tenant context exists, so they go through narrowly scoped
SECURITY DEFINER functions defined in migration 0001.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, text

from forge.platform.authz.roles import Role
from forge.platform.identity.tokens import VerifiedClaims
from forge.platform.ids import uuid7


@dataclass(frozen=True)
class Membership:
    tenant_id: UUID
    tenant_name: str
    role: Role


@dataclass(frozen=True)
class ProvisionedUser:
    user_id: UUID
    created: bool


def upsert_user(conn: Connection, claims: VerifiedClaims) -> ProvisionedUser:
    """Return the user bound to the identity (issuer, subject), creating it on first login.

    The identity is never linked to an existing user by email or by subject alone
    (ADR-015 §6.3 and §6.5): a new (issuer, subject) pair always gets a new user.
    ``created`` is true when the database used the fresh id, i.e. on the first login.
    """
    new_id = uuid7()
    user_id = conn.execute(
        text("SELECT forge_upsert_user(:id, :iss, :sub, :email, :name)"),
        {
            "id": new_id,
            "iss": claims.issuer,
            "sub": claims.subject,
            "email": claims.email,
            "name": claims.name,
        },
    ).scalar_one()
    resolved = UUID(str(user_id))
    return ProvisionedUser(user_id=resolved, created=resolved == new_id)


def list_memberships(conn: Connection) -> list[Membership]:
    """Memberships of the user bound to the transaction (``app.user_id``, see
    ``db.user_transaction``). The database function ignores any other user."""
    rows = conn.execute(
        text("SELECT tenant_id, tenant_name, role FROM forge_current_user_memberships()")
    ).mappings()
    return [
        Membership(
            tenant_id=UUID(str(r["tenant_id"])),
            tenant_name=str(r["tenant_name"]),
            role=Role(r["role"]),
        )
        for r in rows
    ]


def resolve_membership(conn: Connection, tenant_id: UUID) -> Membership | None:
    for membership in list_memberships(conn):
        if membership.tenant_id == tenant_id:
            return membership
    return None
