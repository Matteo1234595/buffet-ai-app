"""Write and verify audit events. Callers must already be inside a tenant transaction."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from forge.platform.audit.chain import (
    GENESIS_HASH,
    AuditRecord,
    chain_hash,
    validate_payload,
)
from forge.platform.observability.context import get_request_id


@dataclass(frozen=True)
class ChainVerification:
    valid: bool
    events_checked: int
    first_invalid_seq: int | None


def record_event(
    conn: Connection,
    *,
    tenant_id: UUID,
    actor_type: str,
    actor_id: str,
    action: str,
    target_type: str | None = None,
    target_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> int:
    """Append an event to the tenant chain. Returns its sequence number."""
    body = payload or {}
    validate_payload(body)
    # Serialise writers of the same tenant so that seq/prev_hash stay consistent.
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"audit:{tenant_id}"},
    )
    last = (
        conn.execute(text("SELECT seq, hash FROM audit_event ORDER BY seq DESC LIMIT 1"))
        .mappings()
        .first()
    )
    prev_hash = bytes(last["hash"]) if last else GENESIS_HASH
    seq = int(last["seq"]) + 1 if last else 1
    record = AuditRecord(
        tenant_id=tenant_id,
        seq=seq,
        occurred_at=datetime.now(UTC),
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        request_id=get_request_id(),
        payload=body,
    )
    conn.execute(
        text(
            """
            INSERT INTO audit_event (tenant_id, seq, occurred_at, actor_type, actor_id, action,
                                     target_type, target_id, request_id, payload, prev_hash, hash)
            VALUES (:tenant_id, :seq, :occurred_at, :actor_type, :actor_id, :action,
                    :target_type, :target_id, :request_id, CAST(:payload AS jsonb),
                    :prev_hash, :hash)
            """
        ),
        {
            "tenant_id": tenant_id,
            "seq": seq,
            "occurred_at": record.occurred_at,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "request_id": record.request_id,
            "payload": json.dumps(body, ensure_ascii=False),
            "prev_hash": prev_hash,
            "hash": chain_hash(prev_hash, record),
        },
    )
    return seq


def verify_chain(conn: Connection, tenant_id: UUID, batch_size: int = 1000) -> ChainVerification:
    """Recompute every hash of the tenant chain, in order."""
    prev_hash = GENESIS_HASH
    expected_seq = 1
    checked = 0
    after = 0
    while True:
        rows = (
            conn.execute(
                text(
                    """
                    SELECT seq, occurred_at, actor_type, actor_id, action, target_type,
                           target_id, request_id, payload, prev_hash, hash
                      FROM audit_event WHERE seq > :after ORDER BY seq LIMIT :limit
                    """
                ),
                {"after": after, "limit": batch_size},
            )
            .mappings()
            .all()
        )
        if not rows:
            return ChainVerification(True, checked, None)
        for row in rows:
            seq = int(row["seq"])
            record = AuditRecord(
                tenant_id=tenant_id,
                seq=seq,
                occurred_at=row["occurred_at"],
                actor_type=row["actor_type"],
                actor_id=row["actor_id"],
                action=row["action"],
                target_type=row["target_type"],
                target_id=row["target_id"],
                request_id=row["request_id"],
                payload=row["payload"],
            )
            if (
                seq != expected_seq
                or bytes(row["prev_hash"]) != prev_hash
                or bytes(row["hash"]) != chain_hash(prev_hash, record)
            ):
                return ChainVerification(False, checked, seq)
            prev_hash = bytes(row["hash"])
            expected_seq += 1
            checked += 1
            after = seq
