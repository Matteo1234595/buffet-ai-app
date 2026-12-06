"""Indicators (spec §8): values, not_computable and warning branches, variants."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from forge.finance.engine.model import CapmInputs, DebtService, InputRef, Status
from forge.finance.engine.resolve import Resolver

from .builders import (
    Y2024,
    current_stmt,
    current_values,
    prior_stmt,
    prior_values,
    reason_codes,
    result,
    run,
    stmt,
    value,
)

D = Decimal
EPS = D("1e-20")
HALF = (date(2025, 1, 1), date(2025, 6, 30))  # 181 days
VAT = D("0.22")
TAX = D("0.24")


def close(actual: Decimal, expected: Decimal) -> bool:
    return abs(actual - expected) <= EPS


def prior_res() -> Resolver:
    return Resolver(prior_stmt())


def prior_ccno() -> Decimal:
    p = prior_res()
    operating = sum(
        p.resolve(f"SP.P.D.{s}")
        for s in ("6", "7", "8", "9", "10", "11", "11bis", "12", "13", "14")
    )
    return (p.resolve("SP.C.I") + p.resolve("SP.C.II") + p.resolve("SP.D") - operating) - p.resolve(
        "SP.P.E"
    )


def prior_cin() -> Decimal:
    p = prior_res()
    return (
        p.resolve("SP.A")
        + p.resolve("SP.B")
        + prior_ccno()
        + p.resolve("SP.C.III")
        - p.resolve("SP.P.B")
        - p.resolve("SP.P.C")
    )


# --- §8.1 -------------------------------------------------------------------------------
def test_returns_two_point_average() -> None:
    a = run(current_stmt(), prior_stmt(), nopat_tax_rate=TAX)
    eq_prior = prior_res().resolve("SP.P.A")
    assert close(value(a, "ROE"), D(120_000) / ((eq_prior + 360_000) / 2))
    avg_cin = (prior_cin() + 628_000) / 2
    assert close(value(a, "ROI"), D(195_000) / avg_cin)
    assert close(value(a, "ROIC"), D(148_200) / avg_cin)
    assert close(value(a, "ASSET_TURNOVER"), D(1_000_000) / avg_cin)
    ta_prior = prior_res().resolve("SP.TOT_ATTIVO")
    assert close(value(a, "ROA"), D(195_000) / ((ta_prior + 1_012_000) / 2))
    assert result(a, "ROE").variants == {"average": "avg_two_point"}
    assert result(a, "ROI").variants == {
        "average": "avg_two_point",
        "pfn": "pfn_bank_practice",
        "c3": "c3_operating",
    }
    inputs = result(a, "ROE").inputs
    assert InputRef("EQUITY", "prior", eq_prior) in inputs
    assert InputRef("EQUITY", "current", D(360_000)) in inputs
    assert InputRef("NET_INCOME", "current", D(120_000)) in inputs


def test_returns_closing_only() -> None:
    a = run(nopat_tax_rate=TAX)
    assert close(value(a, "ROE"), D(120_000) / D(360_000))
    assert close(value(a, "ROI"), D(195_000) / D(628_000))
    assert result(a, "ROE").variants == {"average": "closing_only"}
    assert result(a, "ROE").status is Status.OK


def test_annualization_for_short_period() -> None:
    a = run(stmt(current_values(), period=HALF), nopat_tax_rate=TAX)
    factor = D(365) / D(181)
    expected = {
        "ROE": D(120_000) * factor / D(360_000),
        "ROI": D(195_000) * factor / D(628_000),
        "ROA": D(195_000) * factor / D(1_012_000),
        "ROIC": D(148_200) * factor / D(628_000),
        "ASSET_TURNOVER": D(1_000_000) * factor / D(628_000),
        "WORKING_CAPITAL_TURNOVER": D(1_000_000) * factor / D(178_000),
        "PFN_EBITDA": D(218_000) / (D(252_000) * factor),
    }
    for metric_id, exp in expected.items():
        r = result(a, metric_id)
        assert r.status is Status.WARNING, metric_id
        assert {x.code for x in r.reasons} == {"annualized"}
        assert close(r.value, exp), metric_id
        assert InputRef("param:period_days", "current", D(181)) in r.inputs, metric_id
    # ratios between flows are not annualized
    assert result(a, "ROS").status is Status.OK
    assert close(value(a, "DIO"), D(150_000) / D(390_000) * 181)
    assert InputRef("param:period_days", "current", D(181)) in result(a, "DIO").inputs
    # twelve months: no annualization, but the period still decides it (spec §9)
    full = run(nopat_tax_rate=TAX)
    assert result(full, "PFN_EBITDA").status is Status.OK
    assert InputRef("param:period_days", "current", D(365)) in result(full, "ROE").inputs


def test_missing_prior_value_for_average() -> None:
    values = prior_values()
    values["SP.TOT_PASSIVO"] = prior_res().resolve("SP.TOT_PASSIVO")
    values["SP.TOT_ATTIVO"] = values["SP.TOT_PASSIVO"]
    del values["SP.P.A.I"]
    prior = stmt(values, period=Y2024, complete=False)
    a = run(current_stmt(), prior)
    assert not a.validation.blocking
    assert reason_codes(a, "ROE") == {"missing_prior_value"}
    assert InputRef("EQUITY", "prior", None) in result(a, "ROE").inputs


def test_negative_average_base_not_computable() -> None:
    a = run(current_stmt(**{"SP.P.D.14.E": 2_000_000}), nopat_tax_rate=TAX)
    for metric_id in ("ROE", "ROI", "ROIC", "ASSET_TURNOVER", "WORKING_CAPITAL_TURNOVER"):
        assert reason_codes(a, metric_id) == {"non_positive_denominator"}, metric_id


def test_margins() -> None:
    a = run()
    assert value(a, "ROS") == D("0.195")
    assert value(a, "EBIT_MARGIN") == D("0.195")
    assert value(a, "EBITDA_MARGIN") == D("0.252")
    assert value(a, "NET_MARGIN") == D("0.12")
    assert result(a, "EBITDA_MARGIN").variants == {"ebitda": "ebitda_reported"}
    zero = run(current_stmt(**{"CE.A.1": 0}))
    negative = run(current_stmt(**{"CE.A.1": -10}))
    for metric_id in ("ROS", "EBITDA_MARGIN", "EBIT_MARGIN", "NET_MARGIN"):
        assert reason_codes(zero, metric_id) == {"zero_denominator"}
        assert reason_codes(negative, metric_id) == {"non_positive_denominator"}


def test_cash_conversion() -> None:
    a = run(current_stmt(), prior_stmt())
    assert close(value(a, "CASH_CONVERSION"), D(152_000) / D(252_000))
    assert reason_codes(run(), "CASH_CONVERSION") == {"missing_input"}
    a = run(current_stmt(**{"CE.B.7": 500_000}), prior_stmt())
    assert reason_codes(a, "CASH_CONVERSION") == {"non_positive_denominator"}


# --- §8.2 -------------------------------------------------------------------------------
def test_liquidity_ratios() -> None:
    a = run()
    assert close(value(a, "CURRENT_RATIO"), D(522_000) / D(352_000))
    assert close(value(a, "QUICK_RATIO"), D(372_000) / D(352_000))
    assert close(value(a, "CASH_RATIO"), D(82_000) / D(352_000))
    no_short_term = {f"SP.P.D.{s}.E": 0 for s in ("4", "7", "9", "12", "13", "14")} | {"SP.P.E": 0}
    a = run(current_stmt(**no_short_term))
    for metric_id in ("CURRENT_RATIO", "QUICK_RATIO", "CASH_RATIO"):
        assert reason_codes(a, metric_id) == {"zero_denominator"}


def test_days_indicators() -> None:
    a = run(vat_rate=VAT)
    dso = D(260_000) / (D(1_000_000) * D("1.22")) * 365
    dpo = D(180_000) / (D(580_000) * D("1.22")) * 365
    dio = D(150_000) / D(390_000) * 365
    assert close(value(a, "DSO"), dso)
    assert close(value(a, "DPO"), dpo)
    assert close(value(a, "DIO"), dio)
    assert close(value(a, "CASH_CONVERSION_CYCLE"), dso + dio - dpo)
    assert InputRef("param:vat_rate", "current", VAT) in result(a, "DSO").inputs


def test_days_indicator_branches() -> None:
    a = run()
    assert reason_codes(a, "DSO") == {"missing_parameter"}
    assert reason_codes(a, "DPO") == {"missing_parameter"}
    assert reason_codes(a, "CASH_CONVERSION_CYCLE") == {"missing_input"}
    a = run(vat_rate=D("1.01"))
    assert reason_codes(a, "DSO") == {"invalid_parameter"}
    assert reason_codes(a, "DPO") == {"invalid_parameter"}
    a = run(current_stmt(**{"CE.A.1": 0}), vat_rate=VAT)
    assert reason_codes(a, "DSO") == {"zero_denominator"}
    a = run(current_stmt(**{"CE.B.6": 0, "CE.B.7": 0, "CE.B.8": 0}), vat_rate=VAT)
    assert reason_codes(a, "DPO") == {"zero_denominator"}
    assert reason_codes(a, "DIO") == {"non_positive_denominator"}  # 0 + B.11 (-10 000)


def test_cash_runway() -> None:
    a = run(current_stmt(**{"SP.B.II.1": 600_000}), prior_stmt())
    flow = value(a, "CF_OPERATING") + value(a, "CF_INVESTING")
    assert flow == -190_000
    burn = D(190_000) / (D(365) * 12 / D(365))
    r = result(a, "CASH_RUNWAY")
    assert close(r.value, D(82_000) / burn)
    assert r.variants == {"runway": "historical_burn"}
    assert InputRef("param:period_days", "current", D(365)) in r.inputs
    assert reason_codes(run(current_stmt(), prior_stmt()), "CASH_RUNWAY") == {"not_burning_cash"}
    assert reason_codes(run(), "CASH_RUNWAY") == {"missing_input"}
    for cash in (0, -1_000):
        burning = current_stmt(**{"SP.B.II.1": 600_000, "SP.C.IV.1": cash, "SP.C.IV.3": 0})
        a = run(burning, prior_stmt())
        assert value(a, "CF_OPERATING") + value(a, "CF_INVESTING") < 0
        assert reason_codes(a, "CASH_RUNWAY") == {"non_positive_cash"}


def test_cash_runway_short_period_uses_actual_months() -> None:
    a = run(stmt(current_values(**{"SP.B.II.1": 600_000}), period=HALF), prior_stmt())
    flow = value(a, "CF_OPERATING") + value(a, "CF_INVESTING")
    burn = -flow / (D(181) * 12 / D(365))
    r = result(a, "CASH_RUNWAY")
    assert close(r.value, D(82_000) / burn)
    assert r.status is Status.OK  # a stock over a monthly flow: no annualization
    assert InputRef("param:period_days", "current", D(181)) in r.inputs


# --- §8.3 -------------------------------------------------------------------------------
def test_solidity_ratios() -> None:
    a = run()
    assert close(value(a, "LEVERAGE"), D(1_012_000) / D(360_000))
    assert close(value(a, "DEBT_EQUITY"), D(300_000) / D(360_000))
    assert close(value(a, "DEBT_ASSETS"), D(300_000) / D(1_012_000))
    assert close(value(a, "EQUITY_RATIO"), D(360_000) / D(1_012_000))
    assert close(value(a, "PFN_EBITDA"), D(218_000) / D(252_000))
    assert close(value(a, "PFN_EQUITY"), D(218_000) / D(360_000))
    assert value(a, "ICR") == D("7.8")
    assert value(a, "EBITDA_INTEREST_COVER") == D("10.08")
    assert close(value(a, "FIXED_ASSET_COVERAGE"), D(660_000) / D(490_000))
    assert result(a, "PFN_EBITDA").variants == {
        "pfn": "pfn_bank_practice",
        "c3": "c3_operating",
        "ebitda": "ebitda_reported",
    }


def test_negative_equity_branches() -> None:
    a = run(current_stmt(**{"SP.P.D.14.E": 2_000_000}))
    assert value(a, "EQUITY") < 0
    for metric_id in ("LEVERAGE", "DEBT_EQUITY", "PFN_EQUITY"):
        assert reason_codes(a, metric_id) == {"non_positive_denominator"}
    r = result(a, "EQUITY_RATIO")
    assert r.status is Status.WARNING
    assert {x.code for x in r.reasons} == {"negative_equity"}
    assert r.value < 0


def test_pfn_ebitda_zero_and_negative() -> None:
    a = run(current_stmt(**{"CE.B.7": 402_000}))
    assert value(a, "EBITDA") == 0
    assert reason_codes(a, "PFN_EBITDA") == {"zero_denominator"}
    a = run(current_stmt(**{"CE.B.7": 500_000}))
    r = result(a, "PFN_EBITDA")
    assert r.status is Status.WARNING
    assert {x.code for x in r.reasons} == {"negative_denominator"}
    assert close(r.value, D(218_000) / D(-98_000))
    a = run(stmt(current_values(**{"CE.B.7": 500_000}), period=HALF))
    r = result(a, "PFN_EBITDA")
    assert {x.code for x in r.reasons} == {"negative_denominator", "annualized"}
    assert close(r.value, D(218_000) / (D(-98_000) * 365 / 181))


def test_coverage_denominators() -> None:
    a = run(current_stmt(**{"CE.C.17": 0}))
    assert reason_codes(a, "ICR") == {"zero_denominator"}
    assert reason_codes(a, "EBITDA_INTEREST_COVER") == {"zero_denominator"}
    a = run(
        current_stmt(
            **{"SP.B.I.5": 0, "SP.B.II.1": 0, "SP.B.II.2": 0, "SP.B.III.2.a": 0, "SP.C.II.1.O": 0}
        )
    )
    assert reason_codes(a, "FIXED_ASSET_COVERAGE") == {"zero_denominator"}
    a = run(current_stmt(**{"CE.B.9.a": 0, "CE.B.9.b": 0, "CE.B.9.c": 0}))
    assert reason_codes(a, "VALUE_ADDED_PER_PERSONNEL_COST") == {"zero_denominator"}
    assert close(value(run(), "VALUE_ADDED_PER_PERSONNEL_COST"), D(457_000) / D(205_000))


def test_dscr_historical() -> None:
    service = DebtService(principal=D(50_000), interest=D(25_000))
    a = run(current_stmt(), prior_stmt(), debt_service=service)
    assert close(value(a, "DSCR"), D(110_000) / D(75_000))
    inputs = result(a, "DSCR").inputs
    assert InputRef("param:debt_service.principal", "current", D(50_000)) in inputs
    assert result(a, "DSCR").variants["dscr"] == "dscr_historical"
    assert reason_codes(run(current_stmt(), prior_stmt()), "DSCR") == {"missing_parameter"}
    assert reason_codes(run(debt_service=service), "DSCR") == {"missing_input"}
    zero = DebtService(principal=D(0), interest=D(0))
    assert reason_codes(run(current_stmt(), prior_stmt(), debt_service=zero), "DSCR") == {
        "zero_denominator"
    }


def test_dscr_bank_simplified() -> None:
    service = DebtService(principal=D(50_000), interest=D(25_000))
    params = {"dscr_variant": "dscr_bank_simplified", "debt_service": service}
    a = run(current_stmt(), prior_stmt(), maintenance_capex=D(30_000), **params)
    d_ccno = D(178_000) - prior_ccno()
    assert d_ccno == 20_000
    assert close(value(a, "DSCR"), (D(252_000) - 49_000 - d_ccno - 30_000) / D(75_000))
    assert reason_codes(run(current_stmt(), prior_stmt(), **params), "DSCR") == {
        "missing_parameter"
    }
    assert reason_codes(run(maintenance_capex=D(1), **params), "DSCR") == {"requires_prior_period"}


def test_dscr_forward_budget_not_available() -> None:
    a = run(current_stmt(), prior_stmt(), dscr_variant="dscr_forward_12m_budget")
    assert reason_codes(a, "DSCR") == {"requires_forecast_module"}


# --- §8.5 -------------------------------------------------------------------------------
def test_cost_of_equity() -> None:
    a = run(cost_of_equity=D("0.11"))
    assert value(a, "COST_OF_EQUITY") == D("0.11")
    assert result(a, "COST_OF_EQUITY").variants == {"cost_of_equity": "user_input"}
    capm = CapmInputs(D("0.03"), D("1.2"), D("0.05"), D("0.01"))
    a = run(capm=capm)
    assert value(a, "COST_OF_EQUITY") == D("0.10")
    assert InputRef("param:capm.additional_premium", "current", D("0.01")) in (
        result(a, "COST_OF_EQUITY").inputs
    )
    declared_zero = CapmInputs(D("0.03"), D("1.2"), D("0.05"), additional_premium=D(0))
    assert value(run(capm=declared_zero), "COST_OF_EQUITY") == D("0.09")
    assert result(a, "COST_OF_EQUITY").variants == {"cost_of_equity": "capm"}
    assert value(run(capm=capm, cost_of_equity=D("0.2")), "COST_OF_EQUITY") == D("0.2")
    assert reason_codes(run(), "COST_OF_EQUITY") == {"missing_parameter"}


VALUE_PARAMS = {
    "cost_of_equity": D("0.10"),
    "cost_of_debt": D("0.05"),
    "wacc_tax_rate": TAX,
    "nopat_tax_rate": TAX,
}


def book_wacc() -> Decimal:
    return D(360_000) / D(660_000) * D("0.10") + D(300_000) / D(660_000) * D("0.05") * D("0.76")


def test_wacc_book_and_target() -> None:
    a = run(**VALUE_PARAMS)
    assert close(value(a, "WACC"), book_wacc())
    assert result(a, "WACC").variants["wacc_weights"] == "book"
    a = run(**VALUE_PARAMS, target_debt_weight=D("0.4"))
    assert close(value(a, "WACC"), D("0.6") * D("0.10") + D("0.4") * D("0.05") * D("0.76"))
    assert result(a, "WACC").variants["wacc_weights"] == "target"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"cost_of_debt": None}, "missing_parameter"),
        ({"wacc_tax_rate": None}, "missing_parameter"),
        ({"wacc_tax_rate": D(2)}, "invalid_parameter"),
        ({"target_debt_weight": D("1.2")}, "invalid_parameter"),
        ({"cost_of_equity": None}, "missing_input"),
    ],
)
def test_wacc_parameter_branches(changes: dict, expected: str) -> None:
    assert reason_codes(run(**{**VALUE_PARAMS, **changes}), "WACC") == {expected}


def test_wacc_book_weight_branches() -> None:
    a = run(current_stmt(**{"SP.P.D.14.E": 2_000_000}), **VALUE_PARAMS)
    assert reason_codes(a, "WACC") == {"non_positive_denominator"}
    a = run(current_stmt(**{"SP.P.D.4.E": -10_000, "SP.P.D.4.O": 0}), **VALUE_PARAMS)
    assert reason_codes(a, "WACC") == {"invalid_parameter"}
    changes = {"SP.P.D.4.E": -3_000_000, "SP.P.D.4.O": 0, "SP.P.D.14.E": 2_000_000}
    a = run(current_stmt(**changes), **VALUE_PARAMS)
    assert value(a, "EQUITY") > 0
    assert value(a, "FIN_DEBT") + value(a, "EQUITY") < 0
    assert reason_codes(a, "WACC") == {"non_positive_denominator"}


def test_value_metrics() -> None:
    a = run(current_stmt(), prior_stmt(), **VALUE_PARAMS)
    avg_cin = (prior_cin() + 628_000) / 2
    roic = D(148_200) / avg_cin
    assert close(value(a, "ROIC_WACC_SPREAD"), roic - book_wacc())
    assert close(value(a, "EVA"), D(148_200) - book_wacc() * avg_cin)
    fcff = D(148_200) - (D(628_000) - prior_cin())
    assert close(value(a, "FCFF"), fcff)
    prior_debt = prior_res().resolve("SP.P.D.4")
    expected_fcfe = fcff - D(25_000) * D("0.76") + (D(300_000) - prior_debt)
    assert close(value(a, "FCFE"), expected_fcfe)
    assert set(result(a, "EVA").variants) == {
        "average",
        "pfn",
        "c3",
        "wacc_weights",
        "cost_of_equity",
    }


def test_value_metric_branches() -> None:
    a = run(**VALUE_PARAMS)
    assert reason_codes(a, "FCFF") == {"requires_prior_period"}
    assert reason_codes(a, "FCFE") == {"requires_prior_period"}
    assert result(a, "EVA").status is Status.OK
    a = run(current_stmt(**{"SP.P.D.14.E": 2_000_000}), **VALUE_PARAMS, target_debt_weight=D(0))
    assert reason_codes(a, "EVA") == {"non_positive_denominator"}
    a = run(stmt(current_values(), period=HALF), **VALUE_PARAMS)
    r = result(a, "EVA")
    assert r.status is Status.WARNING
    assert {x.code for x in r.reasons} == {"annualized"}
    assert close(r.value, D(148_200) * 365 / 181 - book_wacc() * 628_000)
    # ROIC_WACC_SPREAD inherits `annualized` from ROIC (spec §1.6, exception to §1.8)
    assert result(a, "ROIC").status is Status.WARNING
    spread = result(a, "ROIC_WACC_SPREAD")
    assert spread.status is Status.WARNING
    assert {x.code for x in spread.reasons} == {"annualized"}
    assert close(spread.value, value(a, "ROIC") - value(a, "WACC"))
    assert result(run(**VALUE_PARAMS), "ROIC_WACC_SPREAD").status is Status.OK
