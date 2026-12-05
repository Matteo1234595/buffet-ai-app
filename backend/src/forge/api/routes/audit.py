from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import text

from forge.api.deps import EngineDep, TenantDep, require
from forge.api.schemas import AuditEventOut, AuditPage, ChainVerificationOut
from forge.platform.audit.service import verify_chain
from forge.platform.authz.roles import Permission
from forge.platform.db import tenant_transaction

router = APIRouter(prefix="/api/v1/audit-events", tags=["audit"])


@router.get("")
def list_audit_events(
    engine: EngineDep,
    ctx: TenantDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    cursor: Annotated[int, Query(ge=0)] = 0,
) -> AuditPage:
    require(engine, ctx, Permission.AUDIT_READ)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        rows = (
            conn.execute(
                text(
                    """
                    SELECT seq, occurred_at, actor_type, actor_id, action, target_type,
                           target_id, request_id, payload
                      FROM audit_event WHERE seq > :after ORDER BY seq LIMIT :limit
                    """
                ),
                {"after": cursor, "limit": limit},
            )
            .mappings()
            .all()
        )
    items = [AuditEventOut(**r) for r in rows]
    next_cursor = items[-1].seq if len(items) == limit else None
    return AuditPage(items=items, next_cursor=next_cursor)


@router.get("/verify")
def verify_audit_chain(engine: EngineDep, ctx: TenantDep) -> ChainVerificationOut:
    require(engine, ctx, Permission.AUDIT_READ)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        result = verify_chain(conn, ctx.tenant_id)
    return ChainVerificationOut(**result.__dict__)
