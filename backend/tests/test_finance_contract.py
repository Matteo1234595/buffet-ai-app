"""Integrity of the fs-1.0.0 engine contract: canonical chart and model types."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from forge.finance.engine import FORMULA_SET
from forge.finance.engine.chart import (
    MAY_BE_NEGATIVE,
    NODES,
    SCHEMA_LINES,
    Schema,
    parents_of,
)
from forge.finance.engine.model import Statement, ValidationItem, ValidationReport


def _statement(**overrides: object) -> Statement:
    base: dict[str, object] = {
        "entity_ref": "FORGE-TEST-contract",
        "period_start": date(2025, 1, 1),
        "period_end": date(2025, 12, 31),
        "schema": Schema.ORDINARIO,
        "source_kind": "manual",
        "complete": True,
        "values": {"CE.A.1": Decimal("1000.00")},
    }
    base.update(overrides)
    return Statement(**base)  # type: ignore[arg-type]


def test_formula_set_version() -> None:
    assert FORMULA_SET == "fs-1.0.0"


def test_every_child_exists_and_weights_are_unit() -> None:
    for node in NODES.values():
        for child, weight in node.children:
            assert child in NODES
            assert weight in (1, -1)


def test_balance_sheet_and_income_statement_roots() -> None:
    assert [c for c, _ in NODES["SP.TOT_ATTIVO"].children] == ["SP.A", "SP.B", "SP.C", "SP.D"]
    assert NODES["CE.21"].children == (("CE.PRE_TAX", 1), ("CE.20", -1))
    assert NODES["CE.AB"].children == (("CE.A", 1), ("CE.B", -1))
    assert NODES["SP.C.II.OLTRE"].memo and NODES["SP.P.D.OLTRE"].memo


def test_memo_nodes_are_not_part_of_any_total() -> None:
    assert parents_of("SP.C.II.OLTRE") == ()
    assert parents_of("SP.P.D.OLTRE") == ()
    assert parents_of("SP.C.II.1.O") == ("SP.C.II.1", "SP.C.II.OLTRE")


def test_receivables_and_payables_split_entro_oltre() -> None:
    for code in ("SP.C.II.1", "SP.C.II.5quater", "SP.P.D.4", "SP.P.D.14"):
        assert [c for c, _ in NODES[code].children] == [f"{code}.E", f"{code}.O"]


def test_schema_lines() -> None:
    ordinario = SCHEMA_LINES[Schema.ORDINARIO]
    assert all(NODES[c].is_leaf for c in ordinario)
    assert "SP.P.D.4.E" in ordinario and "SP.P.D" not in ordinario
    abbreviato = SCHEMA_LINES[Schema.ABBREVIATO]
    assert "SP.P.D" in abbreviato and "SP.P.D.4" not in abbreviato
    assert SCHEMA_LINES[Schema.MICRO] == abbreviato
    assert NODES.keys() >= MAY_BE_NEGATIVE


def test_statement_rejects_unknown_codes_floats_and_bad_periods() -> None:
    with pytest.raises(ValueError, match="unknown canonical code"):
        _statement(values={"CE.XX": Decimal(1)})
    with pytest.raises(TypeError, match="finite Decimal"):
        _statement(values={"CE.A.1": 1.5})
    with pytest.raises(TypeError, match="finite Decimal"):
        _statement(values={"CE.A.1": Decimal("NaN")})
    with pytest.raises(TypeError, match="finite Decimal"):
        _statement(comparative={"CE.A.1": 2.0})
    with pytest.raises(ValueError, match="precedes"):
        _statement(period_end=date(2024, 12, 31))


def test_statement_values_are_read_only() -> None:
    stmt = _statement()
    with pytest.raises(TypeError):
        stmt.values["CE.A.1"] = Decimal(0)  # type: ignore[index]


@pytest.mark.parametrize(
    ("start", "end", "days", "twelve"),
    [
        (date(2025, 1, 1), date(2025, 12, 31), 365, True),
        (date(2024, 1, 1), date(2024, 12, 31), 366, True),
        (date(2024, 7, 1), date(2025, 6, 30), 365, True),
        (date(2024, 2, 29), date(2025, 2, 28), 366, True),
        (date(2025, 4, 1), date(2025, 12, 31), 275, False),
    ],
)
def test_period_length(start: date, end: date, days: int, twelve: bool) -> None:
    stmt = _statement(period_start=start, period_end=end)
    assert stmt.period_days == days
    assert stmt.is_twelve_months is twelve


def test_validation_report_blocking() -> None:
    warn = ValidationItem("V-05", "warning", "current", "segno")
    err = ValidationItem("V-01", "error", "current", "quadratura")
    assert not ValidationReport((warn,)).blocking
    assert ValidationReport((warn, err)).blocking
