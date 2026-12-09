"""Arithmetic conventions of rs-1.0.0 (RULES §2).

Every computation runs inside the engine context (precision 28, ROUND_HALF_EVEN, traps on
invalid operation, division by zero and overflow). Values are never rounded; every computed
value is canonicalised with ``+ 0`` (negative zero becomes zero, the exponent is kept).
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from decimal import Context, Decimal
from typing import Final

from forge.finance.engine._decimal import engine_context

ZERO: Final = Decimal(0)
ONE: Final = Decimal(1)
TWO: Final = Decimal(2)
DAYS_PER_YEAR: Final = Decimal(365)
TOLERANCE_FACTOR: Final = Decimal("1E-20")
"""``TOL(M) = 10^-20 x max(1, M)`` (RULES §2.8, AR-03)."""


def context() -> AbstractContextManager[Context]:
    """The engine arithmetic context (RULES §2.1)."""
    return engine_context()


def canonical(value: Decimal) -> Decimal:
    """RULES §2.6: ``value + 0`` turns ``-0.00`` into ``0.00`` and keeps the exponent."""
    return value + ZERO


def tolerance(scale: Decimal) -> Decimal:
    """RULES §2.8: ``TOL(M) = 10^-20 x max(1, M)``."""
    return TOLERANCE_FACTOR * max(ONE, scale)


def exact_text(value: Decimal) -> str:
    """Fixed-point text of a value without rounding (same form as ``metric_value``)."""
    return format(value, "f")
