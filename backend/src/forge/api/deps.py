"""FastAPI dependencies: authentication, tenant resolution, authorization."""

from __future__ import annotations

import logging
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import Engine

from forge.config import Settings
from forge.platform.audit.service import record_event
from forge.platform.authz.context import Principal, TenantContext
from forge.platform.authz.roles import ROLES_REQUIRING_MFA, Permission
from forge.platform.db import system_transaction, tenant_transaction, user_transaction
from forge.platform.identity.service import resolve_membership, upsert_user
from forge.platform.identity.tokens import InvalidTokenError, TokenVerifier

logger = logging.getLogger(__name__)
# Security events outside the per-tenant audit chain (review F-14): probes on tenants the
# user does not belong to, MFA refusals, invalid tokens. Pseudonymous ids only.
security_log = logging.getLogger("forge.security")


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_verifier(request: Request) -> TokenVerifier:
    verifier: TokenVerifier = request.app.state.verifier
    return verifier


EngineDep = Annotated[Engine, Depends(get_engine)]


def get_principal(
    engine: EngineDep,
    verifier: Annotated[TokenVerifier, Depends(get_verifier)],
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Token mancante")
    token = authorization[7:].strip()
    try:
        claims = verifier.verify(token)
    except InvalidTokenError as exc:
        security_log.warning("token rejected", extra={"event": "security.token_rejected"})
        raise HTTPException(status_code=401, detail="Token non valido") from exc
    with system_transaction(engine) as conn:
        provisioned = upsert_user(conn, claims)
    user_id = provisioned.user_id
    if provisioned.created:
        # A burst of these after a deploy reveals an issuer mismatch (review I-08).
        security_log.warning(
            "identity created",
            extra={"event": "security.identity_created", "user_id": str(user_id)},
        )
    return Principal(user_id=user_id, issuer=claims.issuer, subject=claims.subject, mfa=claims.mfa)


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def get_tenant_context(
    engine: EngineDep,
    settings: Annotated[Settings, Depends(get_settings)],
    principal: PrincipalDep,
    x_forge_tenant: Annotated[str | None, Header()] = None,
) -> TenantContext:
    """The active tenant is chosen by the client and accepted only after a server-side
    membership check. Unknown tenant and non-member are indistinguishable (404)."""
    if not x_forge_tenant:
        raise HTTPException(status_code=400, detail="Header X-Forge-Tenant mancante")
    try:
        tenant_id = UUID(x_forge_tenant)
    except ValueError as exc:
        _security_event("security.tenant_header_invalid", principal)
        raise HTTPException(status_code=404) from exc
    with user_transaction(engine, principal.user_id) as conn:
        membership = resolve_membership(conn, tenant_id)
    if membership is None:
        _security_event("security.tenant_not_member", principal, tenant_id)
        raise HTTPException(status_code=404)
    if (
        settings.require_mfa_for_admin
        and membership.role in ROLES_REQUIRING_MFA
        and not principal.mfa
    ):
        _security_event("security.mfa_required", principal, tenant_id)
        raise HTTPException(
            status_code=403, detail="Autenticazione a più fattori richiesta per questo ruolo"
        )
    return TenantContext(tenant_id=tenant_id, user_id=principal.user_id, role=membership.role)


TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


def _security_event(event: str, principal: Principal, tenant_id: UUID | None = None) -> None:
    extra = {"event": event, "user_id": str(principal.user_id)}
    if tenant_id is not None:
        extra["tenant_id"] = str(tenant_id)
    security_log.warning("security event", extra=extra)


def deny(
    engine: Engine, ctx: TenantContext, permission: str, target: str | None = None
) -> NoReturn:
    """Record an authorization denial in the audit log, then raise 403."""
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        record_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=str(ctx.user_id),
            action="authz.denied",
            target_type="permission",
            target_id=target,
            payload={"permission": permission, "role": ctx.role.value},
        )
    raise HTTPException(status_code=403)


def require(engine: Engine, ctx: TenantContext, permission: Permission) -> None:
    if not ctx.can(permission):
        deny(engine, ctx, permission.value)
