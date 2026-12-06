"""Validations V-01 … V-09 (spec §3)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from forge.finance.engine.chart import Schema
from forge.finance.engine.model import AnalysisParameters, Status
from forge.finance.engine.registry import REGISTRY

from .builders import (
    Y2024,
    current_stmt,
    current_values,
    prior_stmt,
    prior_values,
    reason_codes,
    run,
    stmt,
    value,
)


def codes(analysis, severity: str | None = None) -> list[tuple[str, str, str]]:
    return [
        (i.code, i.severity, i.statement)
        for i in analysis.validation.items
        if severity is None or i.severity == severity
    ]


def test_clean_statement_has_no_items() -> None:
    a = run(current_stmt(), prior_stmt())
    assert a.validation.items == ()
    assert not a.validation.blocking


def test_v01_imbalance_blocks_everything() -> None:
    values = current_values()
    values["SP.D"] += 1
    a = run(stmt(values))
    assert ("V-01", "error", "current") in codes(a)
    assert a.validation.blocking
    for metric_id in REGISTRY:
        r = a.results[metric_id]
        assert r.status is Status.NOT_COMPUTABLE
        assert r.value is None
        assert [x.code for x in r.reasons] == ["validation_failed"]
        assert r.inputs == ()
        assert set(r.variants) == set(REGISTRY[metric_id].variant_keys)


def test_v01_totals_not_determinable() -> None:
    a = run(stmt({"SP.D": 5}, complete=False))
    item = next(i for i in a.validation.items if i.code == "V-01")
    assert item.severity == "error"
    assert "non determinabili" in item.message


@pytest.mark.parametrize("source", ["xbrl", "excel", "pdf", "manual"])
def test_v01_zero_tolerance_for_every_source(source: str) -> None:
    values = current_values()
    values["SP.D"] += Decimal("0.01")
    a = run(stmt(values, source=source))
    assert codes(a, "error") == [("V-01", "error", "current")]


def test_v02_provided_aggregate_must_match_children() -> None:
    values = current_values()
    values["SP.C.IV"] = Decimal(82_000)
    assert not run(stmt(values)).validation.blocking
    values["SP.C.IV"] = Decimal(82_001)
    values["SP.D"] -= 1  # keep V-01 satisfied: the aggregate itself is what is wrong
    a = run(stmt(values))
    v02 = [i for i in a.validation.items if i.code == "V-02"]
    assert {i.refs for i in v02} >= {("SP.C.IV",)}
    assert all(i.severity == "error" for i in v02)


def test_v02_skipped_when_children_not_resolvable() -> None:
    values = {"SP.C.II": 50, "SP.C.II.1": 10, "SP.P.D": 50}
    a = run(stmt(values, schema=Schema.ABBREVIATO))
    assert "V-02" not in [c for c, _, _ in codes(a)]


def test_v02_and_v04_exact_for_pdf() -> None:
    values = current_values()
    values["SP.C.IV"] = Decimal(82_001)
    values["SP.P.E"] += 1
    a = run(stmt(values, source="pdf"))
    assert ("V-02", "error", "current") in codes(a)
    values = current_values()
    values["CE.AB"] = Decimal("195000.01")
    a = run(stmt(values, source="pdf"))
    assert ("V-04", "error", "current") in codes(a)


def test_v03_profit_mismatch() -> None:
    values = current_values()
    values["SP.P.A.IX"] += 10
    values["SP.P.A.VIII"] -= 10
    a = run(stmt(values))
    assert ("V-03", "error", "current") in codes(a)


def test_v04_declared_ab_mismatch_and_ce_ab_excluded_from_v02() -> None:
    values = current_values()
    values["CE.AB"] = Decimal(195_000)
    assert not run(stmt(values)).validation.blocking
    values["CE.AB"] = Decimal(195_500)
    a = run(stmt(values))
    found = [c for c, _, _ in codes(a)]
    assert "V-04" in found
    assert all(i.refs != ("CE.AB",) for i in a.validation.items if i.code == "V-02")


def test_v04_skipped_when_components_unknown() -> None:
    values = {"CE.AB": 10, "SP.TOT_ATTIVO": 1, "SP.TOT_PASSIVO": 1}
    a = run(stmt(values, complete=False))
    assert "V-04" not in [c for c, _, _ in codes(a)]


def test_v05_negative_values() -> None:
    values = current_values()
    assert values["CE.B.11"] < 0  # allowed: may be negative
    values["SP.C.IV.3"] = Decimal(-2_000)
    values["SP.D"] += 4_000
    a = run(stmt(values))
    v05 = [i for i in a.validation.items if i.code == "V-05"]
    assert [i.refs for i in v05] == [("SP.C.IV.3",)]
    assert v05[0].severity == "warning"
    assert not a.validation.blocking


def test_v06_comparative_differs_from_prior() -> None:
    prior = prior_stmt()
    same = {"CE.A.1": Decimal(900_000), "SP.D": Decimal(5_000)}
    a = run(stmt(current_values(), comparative=same), prior)
    assert "V-06" not in [c for c, _, _ in codes(a)]
    differing = {**same, "CE.A.1": Decimal(899_000), "SP.C.IV": Decimal(1)}
    a = run(stmt(current_values(), comparative=differing), prior)
    v06 = [i for i in a.validation.items if i.code == "V-06"]
    assert len(v06) == 1
    assert v06[0].severity == "warning"
    assert v06[0].statement == "current"
    assert set(v06[0].refs) == {"CE.A.1", "SP.C.IV"}
    # no prior statement: nothing to compare with
    a = run(stmt(current_values(), comparative=differing))
    assert "V-06" not in [c for c, _, _ in codes(a)]


def test_v07_non_twelve_month_period_current_and_prior() -> None:
    half = (date(2025, 1, 1), date(2025, 6, 30))
    a = run(stmt(current_values(), period=half))
    assert ("V-07", "warning", "current") in codes(a)
    prior = stmt(prior_values(), period=(date(2024, 7, 1), date(2024, 12, 31)))
    a = run(current_stmt(), prior)
    assert ("V-07", "warning", "prior") in codes(a)


def test_v08_days_over_365_and_negative_cash() -> None:
    a = run(current_stmt(**{"SP.C.I.4": 900_000}), vat_rate=Decimal("0.22"))
    assert value(a, "DIO") > 365
    v08 = [i for i in a.validation.items if i.code == "V-08"]
    assert [(i.statement, i.refs) for i in v08] == [("current", ("DIO",))]
    values = current_values(**{"SP.C.IV.1": -1_000, "SP.C.IV.3": 0})
    prior_cash = prior_values(**{"SP.C.IV.1": -500, "SP.C.IV.3": 0})
    a = run(stmt(values), stmt(prior_cash, period=Y2024))
    found = {(i.statement, i.refs) for i in a.validation.items if i.code == "V-08"}
    assert found == {("current", ("SP.C.IV",)), ("prior", ("SP.C.IV",))}
    # V-08(a) adds to V-05 on the negative leaf (review R-16)
    assert ("V-05", "warning", "prior") in codes(a)


def test_v08a_negative_cash_reported_even_when_blocked() -> None:
    values = current_values(**{"SP.C.IV.1": -1_000, "SP.C.IV.3": 0})
    values["SP.D"] += 1  # V-01 error
    prior_cash = prior_values(**{"SP.C.IV.1": -500, "SP.C.IV.3": 0})
    a = run(stmt(values), stmt(prior_cash, period=Y2024))
    assert a.validation.blocking
    assert codes(a) == [
        ("V-01", "error", "current"),
        ("V-05", "warning", "current"),
        ("V-05", "warning", "prior"),
        ("V-08", "warning", "current"),
        ("V-08", "warning", "prior"),
    ]


def test_v08b_days_only_when_not_blocked() -> None:
    prior = prior_values()
    prior["SP.D"] += 1  # V-01 error on the prior statement blocks every result
    a = run(
        current_stmt(**{"SP.C.I.4": 900_000}), stmt(prior, period=Y2024), vat_rate=Decimal("0.22")
    )
    assert a.validation.blocking
    assert [c for c, _, _ in codes(a)] == ["V-01"]


def test_v08_days_over_365_for_dso_and_dpo() -> None:
    a = run(
        current_stmt(**{"SP.C.II.1.E": 1_500_000, "SP.P.D.7.E": 900_000}),
        vat_rate=Decimal("0.22"),
    )
    refs = {i.refs for i in a.validation.items if i.code == "V-08"}
    assert refs == {("DSO",), ("DPO",)}


def test_v09_non_contiguous_prior_blocks() -> None:
    prior = stmt(prior_values(), period=(date(2023, 1, 1), date(2023, 12, 31)))
    a = run(current_stmt(), prior)
    assert ("V-09", "error", "current") in codes(a)
    assert reason_codes(a, "REVENUE") == {"validation_failed"}


def test_errors_on_prior_block_current() -> None:
    values = prior_values()
    values["SP.D"] += 7
    a = run(current_stmt(), stmt(values, period=Y2024))
    assert ("V-01", "error", "prior") in codes(a)
    assert a.results["REVENUE"].status is Status.NOT_COMPUTABLE


def test_items_are_sorted_deterministically() -> None:
    values = current_values(**{"SP.C.IV.3": -2_000, "SP.D": 9_000})
    values["SP.P.A.IX"] += 1
    a = run(stmt(values, period=(date(2025, 1, 1), date(2025, 3, 31))))
    order = [i.code for i in a.validation.items]
    assert order == sorted(order)
    assert AnalysisParameters() == AnalysisParameters()
