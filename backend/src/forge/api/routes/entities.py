from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import Connection

from forge.api.deps import EngineDep, TenantDep, deny, require
from forge.api.schemas import EntityAccessSet, EntityCreate, EntityOut, EntityPage, EntityUpdate
from forge.platform.audit.service import record_event
from forge.platform.authz.context import TenantContext
from forge.platform.authz.roles import Permission
from forge.platform.db import tenant_transaction
from forge.platform.entities import service
from forge.platform.entities.service import AccessLevel, Entity

router = APIRouter(prefix="/api/v1/entities", tags=["entities"])


def _out(entity: Entity, level: AccessLevel) -> EntityOut:
    return EntityOut(**entity.__dict__, access_level=level)


def _audit(
    conn: Connection, ctx: TenantContext, action: str, entity_id: UUID, payload: dict[str, Any]
) -> None:
    record_event(
        conn,
        tenant_id=ctx.tenant_id,
        actor_type="user",
        actor_id=str(ctx.user_id),
        action=action,
        target_type="entity",
        target_id=str(entity_id),
        payload=payload,
    )


@router.post("", status_code=201)
def create_entity(body: EntityCreate, engine: EngineDep, ctx: TenantDep) -> EntityOut:
    require(engine, ctx, Permission.ENTITY_CREATE)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        entity = service.create_entity(conn, ctx, body.model_dump())
        _audit(conn, ctx, "entity.create", entity.id, {"fields": sorted(body.model_fields_set)})
    return _out(entity, "write")


@router.get("")
def list_entities(
    engine: EngineDep,
    ctx: TenantDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: UUID | None = None,
) -> EntityPage:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        entities = service.list_entities(conn, ctx, limit, cursor)
        items = []
        for entity in entities:
            level = service.access_level(conn, ctx, entity.id)
            if level is not None:
                items.append(_out(entity, level))
    next_cursor = entities[-1].id if len(entities) == limit else None
    return EntityPage(items=items, next_cursor=next_cursor)


@router.get("/{entity_id}")
def get_entity(entity_id: UUID, engine: EngineDep, ctx: TenantDep) -> EntityOut:
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        level = service.access_level(conn, ctx, entity_id)
        entity = service.get_entity(conn, entity_id) if level else None
    if entity is None or level is None:
        raise HTTPException(status_code=404)
    return _out(entity, level)


@router.patch("/{entity_id}")
def update_entity(
    entity_id: UUID, body: EntityUpdate, engine: EngineDep, ctx: TenantDep
) -> EntityOut:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nessun campo da aggiornare")
    if "legal_name" in changes and changes["legal_name"] is None:
        raise HTTPException(status_code=400, detail="La ragione sociale non può essere vuota")
    if "fiscal_year_end" in changes and changes["fiscal_year_end"] is None:
        raise HTTPException(status_code=400, detail="La data di chiusura esercizio è obbligatoria")
    entity = None
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        level = service.access_level(conn, ctx, entity_id)
        if level is None:
            raise HTTPException(status_code=404)
        if level == "write":
            entity = service.update_entity(conn, entity_id, changes)
            _audit(conn, ctx, "entity.update", entity_id, {"fields": sorted(changes)})
    if entity is None:
        # F-18: the denial is recorded after the first transaction has been released,
        # so a request never holds two pooled connections at once.
        deny(engine, ctx, "entity.write", str(entity_id))
    return _out(entity, "write")


@router.put("/{entity_id}/access/{user_id}", status_code=204)
def set_entity_access(
    entity_id: UUID, user_id: UUID, body: EntityAccessSet, engine: EngineDep, ctx: TenantDep
) -> Response:
    require(engine, ctx, Permission.ENTITY_MANAGE_ACCESS)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        target_role = service.member_role(conn, user_id)
        if service.get_entity(conn, entity_id) is None or target_role is None:
            raise HTTPException(status_code=404)
        if service.cap_level(target_role, body.access_level) != body.access_level:
            raise HTTPException(
                status_code=400,
                detail="Livello di accesso non consentito per il ruolo dell'utente",
            )
        service.set_access(conn, ctx, entity_id, user_id, body.access_level)
        _audit(
            conn,
            ctx,
            "entity.access_set",
            entity_id,
            {"user_id": str(user_id), "access_level": body.access_level},
        )
    return Response(status_code=204)


@router.delete("/{entity_id}/access/{user_id}", status_code=204)
def remove_entity_access(
    entity_id: UUID, user_id: UUID, engine: EngineDep, ctx: TenantDep
) -> Response:
    require(engine, ctx, Permission.ENTITY_MANAGE_ACCESS)
    with tenant_transaction(engine, ctx.tenant_id, ctx.user_id) as conn:
        if not service.remove_access(conn, entity_id, user_id):
            raise HTTPException(status_code=404)
        _audit(conn, ctx, "entity.access_removed", entity_id, {"user_id": str(user_id)})
    return Response(status_code=204)
