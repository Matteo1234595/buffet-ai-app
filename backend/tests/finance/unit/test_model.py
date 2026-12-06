"""Contract types: statement invariants used by the engine."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from forge.finance.engine.chart import Schema
from forge.finance.engine.model import Statement


def make(start: date, end: date, values: dict | None = None) -> Statement:
    return Statement(
        entity_ref="FORGE-TEST-BETA",
        period_start=start,
        period_end=end,
        schema=Schema.ORDINARIO,
        source_kind="manual",
        complete=True,
        values=values or {},
    )


def test_period_properties() -> None:
    s = make(date(2024, 1, 1), date(2024, 12, 31))
    assert s.period_days == 366
    assert s.is_twelve_months
    assert make(date(2024, 2, 29), date(2025, 2, 28)).is_twelve_months
    assert not make(date(2025, 1, 1), date(2025, 6, 30)).is_twelve_months


def test_statement_rejects_invalid_input() -> None:
    with pytest.raises(ValueError, match="precedes"):
        make(date(2025, 1, 2), date(2025, 1, 1))
    with pytest.raises(ValueError, match="unknown canonical code"):
        make(date(2025, 1, 1), date(2025, 12, 31), {"XX": Decimal(1)})
    with pytest.raises(TypeError):
        make(date(2025, 1, 1), date(2025, 12, 31), {"SP.D": 1})
    with pytest.raises(TypeError):
        make(date(2025, 1, 1), date(2025, 12, 31), {"SP.D": Decimal("NaN")})
