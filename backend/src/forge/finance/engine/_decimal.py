"""Decimal arithmetic context of the engine (spec §1.1).

Every computation runs inside ``engine_context()``: precision 28, ROUND_HALF_EVEN, traps on
invalid operations, division by zero and overflow. Results are never rounded by the engine.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)
from typing import Final

ENGINE_CONTEXT: Final = Context(
    prec=28,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)

ZERO: Final = Decimal(0)
ONE: Final = Decimal(1)
TWO: Final = Decimal(2)
DAYS_PER_YEAR: Final = Decimal(365)
MONTHS_PER_YEAR: Final = Decimal(12)


def engine_context() -> AbstractContextManager[Context]:
    """A local copy of the engine context (the caller's context is left untouched)."""
    return localcontext(ENGINE_CONTEXT)
