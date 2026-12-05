"""Tenant roles and the permission matrix (ARCHITECTURE.md §7)."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"
    EXTERNAL_AUDITOR = "external_auditor"


class Permission(StrEnum):
    TENANT_READ = "tenant.read"
    MEMBERS_READ = "members.read"
    ENTITY_CREATE = "entity.create"
    ENTITY_READ_ALL = "entity.read_all"
    ENTITY_WRITE_ALL = "entity.write_all"
    ENTITY_MANAGE_ACCESS = "entity.manage_access"
    AUDIT_READ = "audit.read"


_MATRIX: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ADMIN: frozenset(Permission),
    Role.ANALYST: frozenset({Permission.TENANT_READ, Permission.ENTITY_CREATE}),
    Role.VIEWER: frozenset({Permission.TENANT_READ}),
    Role.EXTERNAL_AUDITOR: frozenset(
        {Permission.TENANT_READ, Permission.ENTITY_READ_ALL, Permission.AUDIT_READ}
    ),
}

ROLES_REQUIRING_MFA = frozenset({Role.OWNER, Role.ADMIN})


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in _MATRIX.get(role, frozenset())
