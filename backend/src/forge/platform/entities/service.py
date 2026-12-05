"""Entity persistence. Every function runs inside a tenant transaction (RLS applies).

Scoping rule (ARCHITECTURE.md §7): roles with ENTITY_READ_ALL see every entity of the
tenant; the others only the entities they are assigned to through entity_membership.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, text

from forge.platform.authz.context import TenantContext
from forge.platform.authz.roles import ENTITY_ACCESS_CEILING, Permission, Role
from forge.platform.ids import uuid7

AccessLevel = Literal["read", "write"]
_COLUMNS = (
    "id, legal_name, tax_code, legal_form, ateco_code, fiscal_year_end, created_at, updated_at"
)
# SQL below is built only from these module constants; user values are always bound.
_EDITABLE = ("legal_name", "tax_code", "legal_form", "ateco_code", "fiscal_year_end")


@dataclass(frozen=True)
class Entity:
    id: UUID
    legal_name: str
    tax_code: str | None
    legal_form: str | None
    ateco_code: str | None
    fiscal_year_end: str
    created_at: datetime
    updated_at: datetime


def _to_entity(row: Any) -> Entity:
    return Entity(
        id=UUID(str(row["id"])),
        legal_name=row["legal_name"],
        tax_code=row["tax_code"],
        legal_form=row["legal_form"],
        ateco_code=row["ateco_code"],
        fiscal_year_end=row["fiscal_year_end"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_entity(conn: Connection, ctx: TenantContext, fields: dict[str, Any]) -> Entity:
    entity_id = uuid7()
    row = (
        conn.execute(
            text(
                f"""
                INSERT INTO entity (id, tenant_id, legal_name, tax_code, legal_form, ateco_code,
                                    fiscal_year_end, created_by)
                VALUES (:id, :tenant_id, :legal_name, :tax_code, :legal_form, :ateco_code,
                        :fiscal_year_end, :created_by)
                RETURNING {_COLUMNS}
                """  # noqa: S608  # nosec B608
            ),
            {
                "id": entity_id,
                "tenant_id": ctx.tenant_id,
                "created_by": ctx.user_id,
                **{k: fields.get(k) for k in _EDITABLE if k != "fiscal_year_end"},
                # KeyError if absent: the API schema requires it and no default exists.
                "fiscal_year_end": fields["fiscal_year_end"],
            },
        )
        .mappings()
        .one()
    )
    if not ctx.can(Permission.ENTITY_WRITE_ALL):
        set_access(conn, ctx, entity_id, ctx.user_id, "write")
    return _to_entity(row)


def access_level(conn: Connection, ctx: TenantContext, entity_id: UUID) -> AccessLevel | None:
    """Effective access of the current user to an entity, or None if invisible."""
    exists = conn.execute(
        text("SELECT 1 FROM entity WHERE id = :id"), {"id": entity_id}
    ).scalar_one_or_none()
    if exists is None:
        return None
    if ctx.can(Permission.ENTITY_WRITE_ALL):
        return "write"
    level = conn.execute(
        text("SELECT access_level FROM entity_membership WHERE entity_id = :e AND user_id = :u"),
        {"e": entity_id, "u": ctx.user_id},
    ).scalar_one_or_none()
    if level in ("read", "write"):
        return cap_level(ctx.role, "write" if level == "write" else "read")
    if ctx.can(Permission.ENTITY_READ_ALL):
        return "read"
    return None


def list_entities(
    conn: Connection, ctx: TenantContext, limit: int, after: UUID | None
) -> list[Entity]:
    params: dict[str, Any] = {"limit": limit, "after": after, "uid": ctx.user_id}
    if ctx.can(Permission.ENTITY_READ_ALL):
        scope = "TRUE"
    else:
        scope = (
            "EXISTS (SELECT 1 FROM entity_membership m "
            "WHERE m.entity_id = e.id AND m.user_id = :uid)"
        )
    rows = conn.execute(
        text(
            f"""
            SELECT {_COLUMNS} FROM entity e
             WHERE {scope} AND (CAST(:after AS uuid) IS NULL OR e.id > CAST(:after AS uuid))
             ORDER BY e.id LIMIT :limit
            """  # noqa: S608  # nosec B608
        ),
        params,
    ).mappings()
    return [_to_entity(r) for r in rows]


def get_entity(conn: Connection, entity_id: UUID) -> Entity | None:
    row = (
        conn.execute(
            text(f"SELECT {_COLUMNS} FROM entity WHERE id = :id"),  # noqa: S608  # nosec B608
            {"id": entity_id},
        )
        .mappings()
        .first()
    )
    return _to_entity(row) if row else None


def update_entity(conn: Connection, entity_id: UUID, changes: dict[str, Any]) -> Entity:
    allowed = {k: v for k, v in changes.items() if k in _EDITABLE}
    if not allowed:
        raise ValueError("no editable fields in update")
    assignments = ", ".join(f"{k} = :{k}" for k in allowed)
    row = (
        conn.execute(
            text(
                f"UPDATE entity SET {assignments}, updated_at = now() "  # noqa: S608  # nosec B608
                f"WHERE id = :id RETURNING {_COLUMNS}"
            ),
            {"id": entity_id, **allowed},
        )
        .mappings()
        .one()
    )
    return _to_entity(row)


def cap_level(role: Role, level: AccessLevel) -> AccessLevel:
    """Apply the role ceiling to a granted level (review F-01)."""
    return "read" if ENTITY_ACCESS_CEILING[role] == "read" else level


def member_role(conn: Connection, user_id: UUID) -> Role | None:
    """Role of an active, non-expired member of the current tenant (review F-10)."""
    role = conn.execute(
        text(
            "SELECT role FROM app_user_membership WHERE user_id = :u AND status = 'active' "
            "AND (expires_at IS NULL OR expires_at > now())"
        ),
        {"u": user_id},
    ).scalar_one_or_none()
    return Role(role) if role is not None else None


def set_access(
    conn: Connection, ctx: TenantContext, entity_id: UUID, user_id: UUID, level: AccessLevel
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO entity_membership (tenant_id, entity_id, user_id, access_level)
            VALUES (:t, :e, :u, :level)
            ON CONFLICT (tenant_id, entity_id, user_id)
            DO UPDATE SET access_level = EXCLUDED.access_level
            """
        ),
        {"t": ctx.tenant_id, "e": entity_id, "u": user_id, "level": level},
    )


def remove_access(conn: Connection, entity_id: UUID, user_id: UUID) -> bool:
    result = conn.execute(
        text("DELETE FROM entity_membership WHERE entity_id = :e AND user_id = :u"),
        {"e": entity_id, "u": user_id},
    )
    return bool(result.rowcount)
