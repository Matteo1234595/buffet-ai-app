"""JSON logging with an allow-list of fields.

Only the fields listed in ``ALLOWED_EXTRA`` can be attached to a record: financial data,
document text and request bodies cannot reach the logs by accident (SECURITY.md T-06).
"""

from __future__ import annotations

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

from forge.platform.observability.context import get_request_id

ALLOWED_EXTRA = frozenset(
    {
        "method",
        "path",
        "status",
        "duration_ms",
        "tenant_id",
        "user_id",
        "entity_id",
        "error_code",
        "event",
        "job_id",
        "job_kind",
        "client_request_id",
    }
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": get_request_id(),
        }
        for key in ALLOWED_EXTRA:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        if record.exc_info and record.exc_info[0] is not None:
            # Exception *messages* are never logged: driver errors can echo row values
            # (e.g. a unique-violation DETAIL). Type and stack frames only.
            payload["exc_type"] = record.exc_info[0].__name__
            payload["stack"] = "".join(traceback.format_tb(record.exc_info[2]))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Route every logger, uvicorn's included, through the redacting JSON formatter.

    Uvicorn installs its own handlers before calling the app factory; its error logger
    would otherwise print unhandled exception messages verbatim (review F-07). Its access
    log is silenced: ``forge.access`` already logs method, path and status only.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.asgi"):
        uv = logging.getLogger(name)
        uv.handlers[:] = []
        uv.propagate = True
    access = logging.getLogger("uvicorn.access")
    access.handlers[:] = []
    access.propagate = False
    access.disabled = True
