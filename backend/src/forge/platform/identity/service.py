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


def upsert_user(conn: Connection, claims: VerifiedClaims) -> UUID:
    user_id = conn.execute(
        text("SELECT forge_upsert_user(:id, :sub, :email, :name)"),
        {"id": uuid7(), "sub": claims.subject, "email": claims.email, "name": claims.name},
    ).scalar_one()
    return UUID(str(user_id))


def list_memberships(conn: Connection, user_id: UUID) -> list[Membership]:
    rows = conn.execute(
        text("SELECT tenant_id, tenant_name, role FROM forge_user_memberships(:uid)"),
        {"uid": user_id},
    ).mappings()
    return [
        Membership(
            tenant_id=UUID(str(r["tenant_id"])),
            tenant_name=str(r["tenant_name"]),
            role=Role(r["role"]),
        )
        for r in rows
    ]


def resolve_membership(conn: Connection, user_id: UUID, tenant_id: UUID) -> Membership | None:
    for membership in list_memberships(conn, user_id):
        if membership.tenant_id == tenant_id:
            return membership
    return None
