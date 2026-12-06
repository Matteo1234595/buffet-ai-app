"""Reconstructed indirect cash flow (spec §7)."""

from __future__ import annotations

from decimal import Decimal

from forge.finance.engine.chart import Schema
from forge.finance.engine.model import InputRef, Status
from forge.finance.engine.resolve import Resolver

from .builders import (
    Y2024,
    current_stmt,
    prior_stmt,
    prior_values,
    reason_codes,
    result,
    run,
    stmt,
    value,
)

CF_IDS = (
    "CF_OPERATING",
    "CF_INVESTING",
    "CF_FINANCING",
    "CF_NET_CHANGE",
    "CF_CASH_RECONCILIATION_DIFF",
)


def test_requires_prior_period() -> None:
    a = run()
    for metric_id in CF_IDS:
        assert reason_codes(a, metric_id) == {"requires_prior_period"}


def test_values_for_synthetic_pair() -> None:
    cur, pri = current_stmt(), prior_stmt()
    rc, rp = Resolver(cur), Resolver(pri)

    def d(code: str) -> Decimal:
        return rc.resolve(code) - rp.resolve(code)

    a = run(cur, pri)
    d_fin = sum(d(f"SP.P.D.{i}") for i in range(1, 6))
    assert value(a, "CF_OPERATING") == 152_000
    assert value(a, "CF_INVESTING") == -42_000
    assert value(a, "CF_FINANCING") == d_fin + d("SP.P.A") - 120_000 - d("SP.A")
    assert value(a, "CF_NET_CHANGE") == d("SP.C.IV") == 20_000
    assert value(a, "CF_CASH_RECONCILIATION_DIFF") == 0
    inputs = result(a, "CF_OPERATING").inputs
    assert InputRef("SP.C.I", "prior", Decimal(140_000)) in inputs
    assert InputRef("D_AND_A", "current", Decimal(50_000)) in inputs
    assert result(a, "CF_OPERATING").variants == {}


def test_missing_prior_line_propagates() -> None:
    values = prior_values()
    values["SP.TOT_ATTIVO"] = Resolver(prior_stmt()).resolve("SP.TOT_ATTIVO")
    values["SP.TOT_PASSIVO"] = values["SP.TOT_ATTIVO"]
    del values["SP.D"]
    prior = stmt(values, period=Y2024, complete=False)
    a = run(current_stmt(), prior)
    assert not a.validation.blocking
    assert reason_codes(a, "CF_OPERATING") == {"missing_input"}
    assert InputRef("SP.D", "prior", None) in result(a, "CF_OPERATING").inputs
    # incomplete statement: absent zero lines are unknown too (spec §2.4)
    assert InputRef("SP.B", "prior", None) in result(a, "CF_INVESTING").inputs
    assert reason_codes(a, "CF_NET_CHANGE") == {"missing_input"}
    assert reason_codes(a, "CF_CASH_RECONCILIATION_DIFF") == {"missing_input"}


def test_pdf_rounding_residual_is_reported_not_raised() -> None:
    values = prior_values()
    values["SP.D"] += 1  # 1 EUR rounding gap admitted by V-01 for PDF sources
    a = run(current_stmt(), stmt(values, period=Y2024, source="pdf"))
    assert not a.validation.blocking
    assert value(a, "CF_CASH_RECONCILIATION_DIFF") == -1  # residual(current) - residual(prior)


def test_abbreviated_prior_has_no_financing_split() -> None:
    values = {
        "SP.B.II": 1,
        "SP.P.D": 1,
    }
    prior = stmt(values, period=Y2024, schema=Schema.ABBREVIATO)
    a = run(current_stmt(), prior)
    assert result(a, "CF_INVESTING").status is Status.OK
    assert reason_codes(a, "CF_OPERATING") == {"missing_input"}
    assert reason_codes(a, "CF_FINANCING") == {"missing_input"}
