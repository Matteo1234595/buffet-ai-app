"""Logs carry only allow-listed fields and never exception messages (SECURITY T-06)."""

from __future__ import annotations

import io
import json
import logging
import sys

from forge.platform.observability.context import set_request_id
from forge.platform.observability.logging import JsonFormatter, configure_logging


def _record(**extra: object) -> logging.LogRecord:
    record = logging.LogRecord("forge.test", logging.INFO, __file__, 1, "hello", None, None)
    record.__dict__.update(extra)
    return record


def test_only_allowlisted_extra_fields() -> None:
    set_request_id("req-12345678")
    out = json.loads(
        JsonFormatter().format(_record(status=200, revenue="1234567.89", body="FORGE-TEST-x"))
    )
    assert out["status"] == 200
    assert out["request_id"] == "req-12345678"
    assert "revenue" not in out
    assert "body" not in out


def test_exception_message_is_not_logged() -> None:
    secret_value = "FORGE-TEST-IT01234567890"
    try:
        raise ValueError(f"Key (tax_code)=({secret_value}) already exists")
    except ValueError:
        record = logging.LogRecord(
            "forge.test", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )
    line = JsonFormatter().format(record)
    out = json.loads(line)
    assert out["exc_type"] == "ValueError"
    assert "test_exception_message_is_not_logged" in out["stack"]
    assert secret_value not in line


def test_configure_logging_emits_json() -> None:
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        configure_logging(logging.INFO)
        stream = io.StringIO()
        root.handlers[0].setStream(stream)  # type: ignore[attr-defined]
        logging.getLogger("forge.test").info("ping", extra={"event": "x"})
        assert json.loads(stream.getvalue())["event"] == "x"
    finally:
        root.handlers[:], root.level = saved[0], saved[1]
