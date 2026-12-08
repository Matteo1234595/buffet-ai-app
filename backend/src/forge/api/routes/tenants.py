from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text

from forge.api.deps import EngineDep, PrincipalDep, TenantDep, require
from forge.api.errors import problem
from forge.api.schemas import TenantCreate, TenantOut
from forge.platform.audit.service import record_event
from forge.platform.authz.roles import Permission
from forge.platform.db import tenant_transaction
from forge.platform.ids import uuid7

router = APIRouter(prefix="/api/v1", tags=["tenants"])
_TENANT_COLUMNS = "id, name, plan, status, data_region, created_at"
# Organisations one user may own. Every per-tenant limit (pending documents, corrections)
# would otherwise be bypassed by creating tenants at will (review M3 closing F-01, TD-04).
MAX_OWNED_TENANTS = 10


@router.post("/tenants", status_code=201, response_model=None)
def create_tenant(
    body: TenantCreate, engine: EngineDep, principal: PrincipalDep
) -> TenantOut | JSONResponse:
    """Create an organisation; the caller becomes its owner."""
    tenant_id = uuid7()
    with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        # Serialises the creations of one user, so concurrent requests cannot both pass
        # the count below.
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"tenant.create:{principal.user_id}"},
        )
        owned = conn.execute(
            text("SELECT count(*) FROM forge_current_user_memberships() WHERE role = 'owner'")
        ).scalar_one()
        if owned >= MAX_OWNED_TENANTS:
            return problem(
                409,
                f"Hai già raggiunto il numero massimo di organizzazioni ({MAX_OWNED_TENANTS})",
                code="tenant_limit",
            )
        row = (
            conn.execute(
                text(
                    f"INSERT INTO tenant (id, name) VALUES (:id, :name) "  # noqa: S608  # nosec B608
                    f"RETURNING {_TENANT_COLUMNS}"
                ),
                {"id": tenant_id, "name": body.name},
            )
            .mappings()
            .one()
        )
        conn.execute(
            text(
                "INSERT INTO app_user_membership (tenant_id, user_id, role) "
                "VALUES (:t, :u, 'owner')"
            ),
            {"t": tenant_id, "u": principal.user_id},
        )
        record_event(
            conn,
            tenant_id=tenant_id,
            actor_type="user",
            actor_id=str(principal.user_id),
            action="tenant.create",
            target_type="tenant",
            target_id=str(tenant_id),
        )
    return TenantOut(**row)


@router.get("/tenant")
def current_tenant(engine: EngineDep, ctx: TenantDep) -> TenantOut:
    require(engine, ctx, Permission.TENANT_READ)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        row = (
            conn.execute(text(f"SELECT {_TENANT_COLUMNS} FROM tenant"))  # noqa: S608  # nosec B608
            .mappings()
            .first()
        )
    if row is None:
        raise HTTPException(status_code=404)
    return TenantOut(**row)
