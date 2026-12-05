from __future__ import annotations

from fastapi import APIRouter

from forge.api.deps import EngineDep, PrincipalDep
from forge.api.schemas import MembershipOut, MeOut
from forge.platform.db import system_transaction
from forge.platform.identity.service import list_memberships

router = APIRouter(prefix="/api/v1", tags=["identity"])


@router.get("/me")
def me(engine: EngineDep, principal: PrincipalDep) -> MeOut:
    with system_transaction(engine) as conn:
        memberships = list_memberships(conn, principal.user_id)
    return MeOut(
        user_id=principal.user_id,
        memberships=[
            MembershipOut(tenant_id=m.tenant_id, tenant_name=m.tenant_name, role=m.role.value)
            for m in memberships
        ],
    )
