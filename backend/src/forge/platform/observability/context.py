"""Per-request correlation identifiers carried through context variables."""

from __future__ import annotations

import re
import uuid
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("forge_request_id", default=None)
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def new_request_id() -> str:
    """Server-generated request id: the only one stored in the audit log (review F-19)."""
    return uuid.uuid4().hex


def safe_client_request_id(incoming: str | None) -> str | None:
    """A client-supplied correlation id, kept separately and only if it is safe to log."""
    if incoming and _SAFE_REQUEST_ID.match(incoming):
        return incoming
    return None


def set_request_id(value: str | None) -> None:
    _request_id.set(value)


def get_request_id() -> str | None:
    return _request_id.get()
