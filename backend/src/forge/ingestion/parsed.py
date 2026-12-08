"""Types shared by the document parsers (Excel template, XBRL instance).

A parser returns a :class:`ParsedStatement`: the declared period, schema and completeness,
the values by canonical code for the current and the comparative column, where each value
comes from (``sources``) and the issues found. Issues carry codes and positions (a cell,
a concept), never values (C4). A file that cannot be read at all raises
:class:`DocumentRejectedError` with a code.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from forge.finance.engine.chart import Schema


class DocumentRejectedError(ValueError):
    """The file is not acceptable. ``code`` names the reason, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # "error" | "warning"
    location: str  # "Bilancio!C12", "itcc-ci:TotaleAttivo": never a value

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "location": self.location}


@dataclass
class ParsedStatement:
    period_start: date | None = None
    period_end: date | None = None
    schema: Schema | None = None
    complete: bool | None = None
    values: dict[str, Decimal] = field(default_factory=dict)
    comparative: dict[str, Decimal] = field(default_factory=dict)
    # (column, code) → where the value was read: {"sheet", "cell"} or {"concept", "context"}
    sources: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)


class Deadline:
    """Wall-clock budget of one parse: past it, the file is refused (``parse_timeout``)."""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def check(self) -> None:
        if time.monotonic() > self._end:
            raise DocumentRejectedError("parse_timeout")
