"""Resolution of statement values (spec §2).

``resolve(code)``: provided value; else weighted sum of the children when all of them are
resolvable; else zero for a line of the statement's schema in a ``complete`` statement;
else unknown (``None``), never zero.
"""

from __future__ import annotations

from decimal import Decimal

from forge.finance.engine._decimal import ONE, ZERO
from forge.finance.engine.chart import NODES, SCHEMA_LINES
from forge.finance.engine.model import Statement


class Resolver:
    """Memoised resolver for one statement. Pure: depends only on the statement."""

    def __init__(self, statement: Statement) -> None:
        self.statement = statement
        self._lines = SCHEMA_LINES[statement.schema]
        self._memo: dict[str, Decimal | None] = {}

    def resolve(self, code: str) -> Decimal | None:
        if code in self._memo:
            return self._memo[code]
        node = NODES[code]  # KeyError on an unknown code: internal bug, not data
        value: Decimal | None = self.statement.values.get(code)
        if value is None and node.children:
            value = self.sum_children(code)
        if value is None and self.statement.complete and code in self._lines:
            value = ZERO
        self._memo[code] = value
        return value

    def sum_children(self, code: str) -> Decimal | None:
        """Weighted sum of the children of ``code``; ``None`` if any child is unknown."""
        total = ZERO
        for child, weight in NODES[code].children:
            part = self.resolve(child)
            if part is None:
                return None
            total += part if weight == 1 else ZERO - part
        return total


def tolerance(statement: Statement) -> Decimal:
    """Validation tolerance (spec §3): 1 EUR for PDF sources, 0 otherwise."""
    return ONE if statement.source_kind == "pdf" else ZERO
