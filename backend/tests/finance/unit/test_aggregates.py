"""Income statement and balance sheet aggregates, PFN variants (spec §4 - §6)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from forge.finance.engine import FORMULA_SET
from forge.finance.engine.chart import Schema
from forge.finance.engine.model import EbitdaAdjustment, InputRef, Status
from forge.finance.engine.resolve import Resolver

from .builders import current_stmt, prior_stmt, reason_codes, result, run, stmt, value

BASE = {
    "REVENUE": 1_000_000,
    "PRODUCTION_VALUE_OPERATING": 1_015_000,
    "EXTERNAL_COSTS": 570_000,
    "VALUE_ADDED": 457_000,
    "EBITDA": 252_000,
    "EBIT": 195_000,
    "INTEREST_EXPENSE": 25_000,
    "PRE_TAX_INCOME": 169_000,
    "NET_INCOME": 120_000,
    "D_AND_A": 50_000,
    "TOTAL_ASSETS": 1_012_000,
    "LIQ_IMMEDIATE": 82_000,
    "LIQ_DEFERRED": 290_000,
    "INVENTORIES": 150_000,
    "CURRENT_ASSETS": 522_000,
    "NET_FIXED_ASSETS": 490_000,
    "CURRENT_LIABILITIES": 352_000,
    "NONCURRENT_LIABILITIES": 300_000,
    "EQUITY": 360_000,
    "CCN": 170_000,
    "CASH": 82_000,
    "CURRENT_FIN_ASSETS": 0,
    "FIN_DEBT": 300_000,
    "PFN": 218_000,
    "QUASI_EQUITY": 50_000,
    "TRADE_RECEIVABLES": 260_000,
    "TRADE_PAYABLES": 180_000,
    "OPERATING_PAYABLES": 245_000,
    "CCNO": 178_000,
    "CIN": 628_000,
}


@pytest.mark.parametrize(("metric_id", "expected"), sorted(BASE.items()))
def test_base_values(metric_id: str, expected: int) -> None:
    a = run()
    r = result(a, metric_id)
    assert r.status is Status.OK
    assert r.value == Decimal(expected)
    assert r.formula_set == FORMULA_SET == "fs-1.1.0"


def test_balance_sheet_identities() -> None:
    a = run()
    assert value(a, "CURRENT_ASSETS") + value(a, "NET_FIXED_ASSETS") == value(a, "TOTAL_ASSETS")
    total_sources = (
        value(a, "CURRENT_LIABILITIES") + value(a, "NONCURRENT_LIABILITIES") + value(a, "EQUITY")
    )
    assert total_sources == value(a, "TOTAL_ASSETS")
    assert value(a, "CIN") == value(a, "EQUITY") + value(a, "QUASI_EQUITY") + value(a, "PFN")


def test_shareholder_loans_do_not_reduce_cin() -> None:
    # Review R-01: a shareholder loan kept in cash changes PFN and QUASI_EQUITY, not CIN.
    base = run(current_stmt(), prior_stmt(), nopat_tax_rate=Decimal("0.24"))
    funded = run(
        current_stmt(**{"SP.P.D.3.O": 150_000, "SP.C.IV.1": 180_000}),
        prior_stmt(),
        nopat_tax_rate=Decimal("0.24"),
    )
    assert value(funded, "CIN") == value(base, "CIN") == 628_000
    assert value(funded, "PFN") == value(base, "PFN") - 100_000
    assert value(funded, "QUASI_EQUITY") == value(base, "QUASI_EQUITY") + 100_000
    for metric_id in ("FCFF", "FCFE", "ROI"):
        assert value(funded, metric_id) == value(base, metric_id), metric_id
    assert result(base, "QUASI_EQUITY").inputs == (
        InputRef("SP.P.D.3", "current", Decimal(50_000)),
    )
    assert result(base, "QUASI_EQUITY").variants == {"pfn": "pfn_bank_practice"}


def test_ebitda_identity_with_schedule() -> None:
    # reported EBITDA = CE.AB + B.10 + B.12 + B.13
    assert value(run(), "EBITDA") == 195_000 + 55_000 + 2_000


def test_ebitda_core_and_adjusted() -> None:
    a = run(ebitda_variant="ebitda_core")
    assert value(a, "EBITDA") == 252_000 - 20_000 + 8_000
    assert result(a, "EBITDA").variants == {"ebitda": "ebitda_core"}
    adj = (
        EbitdaAdjustment("FORGE-TEST costo non ricorrente", Decimal(10_000), "sintetico"),
        EbitdaAdjustment("FORGE-TEST provento non ricorrente", Decimal(-4_000), "sintetico"),
    )
    a = run(ebitda_variant="ebitda_adjusted", ebitda_adjustments=adj)
    assert value(a, "EBITDA") == 258_000
    params = [i for i in result(a, "EBITDA").inputs if i.ref.startswith("param:")]
    assert params == [
        InputRef("param:ebitda_adjustments[0]", "current", Decimal(10_000)),
        InputRef("param:ebitda_adjustments[1]", "current", Decimal(-4_000)),
    ]
    a = run(ebitda_variant="ebitda_adjusted")
    assert reason_codes(a, "EBITDA") == {"missing_parameter"}
    assert InputRef("param:ebitda_adjustments", "current", None) in result(a, "EBITDA").inputs
    assert reason_codes(a, "EBITDA_MARGIN") == {"missing_input"}


def test_ebitda_adjusted_with_prior_keeps_current_value() -> None:
    adj = (EbitdaAdjustment("FORGE-TEST", Decimal(1_000), "sintetico"),)
    a = run(current_stmt(), prior_stmt(), ebitda_variant="ebitda_adjusted", ebitda_adjustments=adj)
    assert value(a, "EBITDA") == 253_000


def test_nopat() -> None:
    a = run(nopat_tax_rate=Decimal("0.24"))
    assert value(a, "NOPAT") == Decimal(148_200)
    assert InputRef("param:nopat_tax_rate", "current", Decimal("0.24")) in result(a, "NOPAT").inputs
    assert reason_codes(run(), "NOPAT") == {"missing_parameter"}
    assert reason_codes(run(nopat_tax_rate=Decimal("1.5")), "NOPAT") == {"invalid_parameter"}
    assert reason_codes(run(nopat_tax_rate=Decimal(-1)), "NOPAT") == {"invalid_parameter"}
    assert value(run(nopat_tax_rate=Decimal(1)), "NOPAT") == 0


def test_shareholder_loans_variant() -> None:
    a = run(pfn_variant="pfn_incl_shareholder_loans")
    assert value(a, "FIN_DEBT") == 350_000
    assert value(a, "PFN") == 268_000
    assert value(a, "CIN") == 628_000
    assert value(a, "QUASI_EQUITY") == 0
    assert result(a, "QUASI_EQUITY").inputs == ()  # coefficient zero: not an input
    assert result(a, "PFN").variants == {"pfn": "pfn_incl_shareholder_loans", "c3": "c3_operating"}
    assert all(i.ref != "SP.P.D.3" for i in result(a, "CIN").inputs)


def test_leases_variant() -> None:
    a = run(pfn_variant="pfn_incl_leases", lease_debt=Decimal(40_000))
    assert value(a, "FIN_DEBT") == 340_000
    assert value(a, "PFN") == 258_000
    assert value(a, "CIN") == 668_000
    assert InputRef("param:lease_debt", "current", Decimal(40_000)) in result(a, "CIN").inputs
    a = run(pfn_variant="pfn_incl_leases")
    for metric_id in ("FIN_DEBT", "CIN"):
        assert reason_codes(a, metric_id) == {"missing_parameter"}
    assert reason_codes(a, "PFN") == {"missing_input"}
    assert value(a, "OPERATING_PAYABLES") == 245_000
    assert value(a, "CCNO") == 178_000
    a = run(pfn_variant="pfn_incl_leases", lease_debt=Decimal(-1))
    assert reason_codes(a, "FIN_DEBT") == {"invalid_parameter"}


def test_intragroup_variant() -> None:
    a = run(pfn_variant="pfn_incl_intragroup", intragroup_financial_debt=Decimal(20_000))
    assert value(a, "FIN_DEBT") == 320_000
    assert value(a, "OPERATING_PAYABLES") == 225_000
    assert value(a, "CCNO") == 198_000
    assert value(a, "CIN") == 648_000
    assert value(a, "PFN") == 238_000
    a = run(pfn_variant="pfn_incl_intragroup")
    for metric_id in ("FIN_DEBT", "OPERATING_PAYABLES"):
        assert reason_codes(a, metric_id) == {"missing_parameter"}
    for metric_id in ("PFN", "CCNO", "CIN"):
        assert result(a, metric_id).status is Status.NOT_COMPUTABLE
    for bad in (Decimal(30_001), Decimal(-1)):
        a = run(pfn_variant="pfn_incl_intragroup", intragroup_financial_debt=bad)
        assert reason_codes(a, "FIN_DEBT") == {"invalid_parameter"}
        assert reason_codes(a, "OPERATING_PAYABLES") == {"invalid_parameter"}
    a = run(pfn_variant="pfn_incl_intragroup", intragroup_financial_debt=Decimal(30_000))
    assert value(a, "FIN_DEBT") == 330_000


def test_c3_readily_liquid() -> None:
    a = run(c3_readily_liquid=True)
    assert value(a, "CURRENT_FIN_ASSETS") == 20_000
    assert value(a, "PFN") == 198_000
    assert value(a, "CIN") == 608_000
    assert result(a, "CIN").variants == {"pfn": "pfn_bank_practice", "c3": "c3_readily_liquid"}
    assert result(run(), "CURRENT_FIN_ASSETS").inputs == ()


def prior_ccno_base() -> Decimal:
    p = Resolver(prior_stmt())
    operating = sum(
        p.resolve(f"SP.P.D.{s}")
        for s in ("6", "7", "8", "9", "10", "11", "11bis", "12", "13", "14")
    )
    return (
        p.resolve("SP.C.I")
        + p.resolve("SP.C.II")
        + p.resolve("SP.D")
        - operating
        - p.resolve("SP.P.E")
    )


def prior_cin_base() -> Decimal:
    p = Resolver(prior_stmt())
    fixed = p.resolve("SP.A") + p.resolve("SP.B") + p.resolve("SP.C.III")
    return fixed + prior_ccno_base() - p.resolve("SP.P.B") - p.resolve("SP.P.C")


def test_prior_parameters_are_never_the_current_ones() -> None:
    # Spec §6 (R-06): the prior statement uses prior_lease_debt / prior_intragroup_*;
    # if they are missing the prior values are not computable, never reusing the current.
    a = run(current_stmt(), prior_stmt(), pfn_variant="pfn_incl_leases", lease_debt=Decimal(1))
    assert value(a, "CIN") == 628_001
    assert reason_codes(a, "ROI") == {"missing_prior_value"}
    assert InputRef("CIN", "prior", None) in result(a, "ROI").inputs
    assert result(a, "FCFF").status is Status.NOT_COMPUTABLE
    a = run(
        current_stmt(),
        prior_stmt(),
        pfn_variant="pfn_incl_leases",
        lease_debt=Decimal(1),
        prior_lease_debt=Decimal(7),
        nopat_tax_rate=Decimal("0.24"),
    )
    prior_cin = prior_cin_base() + 7
    assert InputRef("CIN", "prior", prior_cin) in result(a, "ROI").inputs
    assert value(a, "ROI") == Decimal(195_000) / ((prior_cin + 628_001) / 2)
    assert value(a, "FCFF") == Decimal(148_200) - (628_001 - prior_cin)
    a = run(
        current_stmt(),
        prior_stmt(),
        pfn_variant="pfn_incl_leases",
        lease_debt=Decimal(1),
        prior_lease_debt=Decimal(-7),
    )
    assert reason_codes(a, "ROI") == {"missing_prior_value"}


def test_prior_intragroup_parameter() -> None:
    a = run(
        current_stmt(),
        prior_stmt(),
        pfn_variant="pfn_incl_intragroup",
        intragroup_financial_debt=Decimal(1),
    )
    assert value(a, "CIN") == 628_001
    assert reason_codes(a, "WORKING_CAPITAL_TURNOVER") == {"missing_prior_value"}
    a = run(
        current_stmt(),
        prior_stmt(),
        pfn_variant="pfn_incl_intragroup",
        intragroup_financial_debt=Decimal(1),
        prior_intragroup_financial_debt=Decimal(2),
    )
    wct = result(a, "WORKING_CAPITAL_TURNOVER")
    assert wct.status is Status.OK
    prior_ccno = prior_ccno_base() + 2
    assert InputRef("CCNO", "prior", prior_ccno) in wct.inputs
    current_ccno = value(a, "CCNO")
    assert current_ccno == 178_001
    assert wct.value == Decimal(1_000_000) / ((prior_ccno + current_ccno) / 2)
    # prior bound: D.9 - D.11-bis of the prior statement (30 000)
    a = run(
        current_stmt(),
        prior_stmt(),
        pfn_variant="pfn_incl_intragroup",
        intragroup_financial_debt=Decimal(1),
        prior_intragroup_financial_debt=Decimal(30_001),
    )
    assert reason_codes(a, "WORKING_CAPITAL_TURNOVER") == {"missing_prior_value"}


def test_abbreviated_schema_limits() -> None:
    values = {
        "SP.B.II": 480_000,
        "SP.C.I": 150_000,
        "SP.C.II": 275_000,
        "SP.C.II.OLTRE": 10_000,
        "SP.C.III": 20_000,
        "SP.C.IV": 82_000,
        "SP.D": 5_000,
        "SP.P.A.I": 360_000,
        "SP.P.B": 10_000,
        "SP.P.C": 40_000,
        "SP.P.D": 595_000,
        "SP.P.D.OLTRE": 250_000,
        "SP.P.E": 7_000,
        "CE.A.1": 100,
        "CE.B.7": 100,
        "CE.B.10": 30,
        "CE.B.10.d": 5,
    }
    values["SP.P.A.I"] = 360_000 - 0 + 30  # CE.21 = -30 is booked in IX below
    values["SP.P.A.IX"] = -30
    a = run(stmt(values, schema=Schema.ABBREVIATO))
    assert not a.validation.blocking
    assert value(a, "CURRENT_LIABILITIES") == 352_000
    assert value(a, "D_AND_A") == 25
    for metric_id in (
        "FIN_DEBT",
        "PFN",
        "OPERATING_PAYABLES",
        "CCNO",
        "CIN",
        "TRADE_RECEIVABLES",
        "TRADE_PAYABLES",
    ):
        assert reason_codes(a, metric_id) == {"missing_input"}, metric_id
    detail = {**values, "SP.C.II.1": 260_000}
    assert value(run(stmt(detail, schema=Schema.ABBREVIATO)), "TRADE_RECEIVABLES") == 260_000


def test_missing_input_lineage_and_reason() -> None:
    values = {"SP.TOT_ATTIVO": 10, "SP.TOT_PASSIVO": 10, "CE.A.1": 7}
    a = run(stmt(values, complete=False))
    r = result(a, "PRODUCTION_VALUE_OPERATING")
    assert r.status is Status.NOT_COMPUTABLE
    assert {x.code for x in r.reasons} == {"missing_input"}
    assert InputRef("CE.A.1", "current", Decimal(7)) in r.inputs
    assert InputRef("CE.A.2", "current", None) in r.inputs
    assert any("CE.A.2" in x.message for x in r.reasons)
    assert value(a, "REVENUE") == 7
