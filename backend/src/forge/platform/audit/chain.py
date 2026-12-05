"""Hash-chain primitives. Pure functions: no database access."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

GENESIS_HASH = bytes(32)
JsonValue = str | int | bool | None | list["JsonValue"] | dict[str, "JsonValue"]


class InvalidPayloadError(ValueError):
    """Audit payloads accept only JSON values that round-trip exactly through jsonb."""


def validate_payload(value: Any, depth: int = 0) -> None:
    if depth > 8:
        raise InvalidPayloadError("Payload nested too deeply")
    if value is None or isinstance(value, bool | str):
        return
    if isinstance(value, int):
        if abs(value) > 2**53:
            raise InvalidPayloadError("Integer out of safe range")
        return
    if isinstance(value, list):
        for item in value:
            validate_payload(item, depth + 1)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise InvalidPayloadError("Payload keys must be strings")
            validate_payload(item, depth + 1)
        return
    raise InvalidPayloadError(f"Unsupported payload type: {type(value).__name__}")


@dataclass(frozen=True)
class AuditRecord:
    tenant_id: UUID
    seq: int
    occurred_at: datetime
    actor_type: str
    actor_id: str
    action: str
    target_type: str | None
    target_id: str | None
    request_id: str | None
    payload: dict[str, Any]

    def canonical_bytes(self) -> bytes:
        document = {
            "tenant_id": str(self.tenant_id),
            "seq": self.seq,
            "occurred_at": self.occurred_at.astimezone(UTC).isoformat(timespec="microseconds"),
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "request_id": self.request_id,
            "payload": self.payload,
        }
        return json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")


def chain_hash(prev_hash: bytes, record: AuditRecord) -> bytes:
    return hashlib.sha256(prev_hash + record.canonical_bytes()).digest()
