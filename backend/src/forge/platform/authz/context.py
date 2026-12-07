"""Authenticated principal and tenant context passed to services."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from forge.platform.authz.roles import Permission, Role, has_permission


class PermissionDeniedError(Exception):
    def __init__(self, permission: str) -> None:
        super().__init__(permission)
        self.permission = permission


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    issuer: str
    subject: str
    # Multi-factor authentication asserted by the token, per the IdP claim mapping.
    mfa: bool


@dataclass(frozen=True)
class TenantContext:
    tenant_id: UUID
    user_id: UUID
    role: Role

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)

    def require(self, permission: Permission) -> None:
        if not self.can(permission):
            raise PermissionDeniedError(permission.value)
