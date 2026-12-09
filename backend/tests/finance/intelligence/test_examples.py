"""Worked examples of RULES rs-1.0.0 v1.2 (E-04, E-06 ... E-10), reproduced exactly."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from forge.finance.engine.model import Status
from forge.finance.intelligence._arith import context
from forge.finance.intelligence.comparison import comparison_values
from forge.finance.intelligence.decomposition import bridge_values, volmargin_values
from forge.finance.intelligence.output import IntelligenceValue
from forge.finance.intelligence.request import Decomposition, build_group, build_series
from forge.finance.intelligence.run import run_decomposition, run_trend
from forge.finance.intelligence.shapley import shapley
from tests.finance.intelligence.helpers import (
    ANNUALIZED,
    E09A,
    D,
    averaged,
    dupont_metrics,
    e09a_views,
    e09c_views,
    mr,
    npd,
    view,
)


def by_id(values: tuple[IntelligenceValue, ...] | list[IntelligenceValue]) -> dict:
    return {(v.result_id, v.analysis_id): v for v in values}


def codes(value: IntelligenceValue) -> list[tuple[str, str, tuple[str, ...]]]:
    return [(r.code, r.source, r.ref) for r in value.reasons]


def roe_view(aid: str, y: int, roe: str | None, **kwargs) -> object:
    reasons = [npd("il patrimonio netto medio")] if roe is None else []
    return view(aid, y, [mr("ROE", roe, reasons=reasons)], **kwargs)


# --- E-06 (§6) -----------------------------------------------------------------------------
def test_e06_deltas() -> None:
    series = build_series([roe_view("a_2023", 2023, "0.2"), roe_view("a_2024", 2024, "0.225")])
    values = by_id(run_trend(series, ["ROE"]))
    assert values["DELTA_ABS:ROE", "a_2024"].value == D("0.025")
    assert values["DELTA_ABS:ROE", "a_2024"].status is Status.OK
    assert values["DELTA_REL:ROE", "a_2024"].value == D("0.125")
    assert values["DELTA_REL:ROE", "a_2024"].unit.value == "ratio"


def test_e06_negative_base() -> None:
    series = build_series([roe_view("a_2023", 2023, "-0.05"), roe_view("a_2024", 2024, "0.225")])
    values = by_id(run_trend(series, ["ROE"]))
    assert values["DELTA_ABS:ROE", "a_2024"].value == D("0.275")
    rel = values["DELTA_REL:ROE", "a_2024"]
    assert rel.status is Status.NOT_COMPUTABLE and rel.value is None
    assert codes(rel) == [("non_positive_base", "intelligence", ("metric:ROE@a_2023",))]


# --- E-07 (§7) -----------------------------------------------------------------------------
def test_e07_slope_and_run() -> None:
    views = [roe_view(f"a_{y}", y, v) for y, v in ((2022, "0.20"), (2023, "0.18"), (2024, "0.15"))]
    values = by_id(run_trend(build_series(views), ["ROE"]))
    slope = values["TREND.SLOPE:ROE", "a_2024"]
    assert slope.value == D("-0.025") and slope.status is Status.OK
    assert slope.unit.value == "ratio"
    run = values["TREND.WORSENING_RUN:ROE", "a_2024"]
    assert run.value == 2 and run.unit.value == "count"


def test_e07_four_years() -> None:
    data = ((2021, "0.12"), (2022, "0.10"), (2023, "0.08"), (2024, "0.07"))
    values = by_id(run_trend(build_series([roe_view(f"a_{y}", y, v) for y, v in data]), ["ROE"]))
    assert values["TREND.SLOPE:ROE", "a_2024"].value == D("-0.017")
    assert values["TREND.WORSENING_RUN:ROE", "a_2024"].value == 3


# --- E-08 (§8) -----------------------------------------------------------------------------
def _group(extra: bool = False) -> list:
    members = [("alfa", "0.10"), ("beta", "0.18"), ("gamma", "0.05"), ("delta", None)]
    if extra:
        members.append(("epsilon", "0.20"))
    return [roe_view(f"a_{e}", 2024, v, entity=e) for e, v in members]


def test_e08_comparison() -> None:
    group = build_group(_group(), "beta")
    values = by_id(comparison_values(group, ["ROE"]))
    assert values["CMP.DIFF_REF:ROE@alfa", "a_alfa"].value == D("-0.08")
    assert values["CMP.DIFF_REF:ROE@gamma", "a_gamma"].value == D("-0.13")
    delta = values["CMP.DIFF_REF:ROE@delta", "a_delta"]
    assert delta.status is Status.NOT_COMPUTABLE
    assert codes(delta) == [
        ("input_not_computable", "intelligence", ("metric:ROE@a_delta",)),
        ("non_positive_denominator", "engine", ("metric:ROE@a_delta",)),
    ]
    copy = values["CMP.VALUE:ROE@delta", "a_delta"]
    assert copy.status is Status.NOT_COMPUTABLE
    assert codes(copy) == [("non_positive_denominator", "engine", ("metric:ROE@a_delta",))]
    median = values["CMP.MEDIAN:ROE", "a_beta"]
    assert median.value == D("0.10") and median.status is Status.WARNING
    assert median.entity_id == "beta"
    assert codes(median) == [("members_excluded", "intelligence", ("entity:delta",))]
    assert "CMP.DIFF_REF:ROE@beta" not in {v[0] for v in values}


def test_e08_even_median() -> None:
    values = by_id(comparison_values(build_group(_group(extra=True), "beta"), ["ROE"]))
    assert values["CMP.MEDIAN:ROE", "a_beta"].value == D("0.14")


# --- E-09a / E-09b (§9.1 - §9.2) -----------------------------------------------------------
E09A_FACTORS = {
    "DUPONT3.NM": ("0.08", "0.075"),
    "DUPONT3.AT": ("1.25", "1.2"),
    "DUPONT3.EM": ("2", "2.5"),
    "DUPONT3.CHECK": ("0", "0"),
    "DUPONT5.TAX_BURDEN": ("0.8", "0.8"),
    "DUPONT5.INTEREST_BURDEN": ("0.8", "0.75"),
    "DUPONT5.EBIT_MARGIN": ("0.125", "0.125"),
    "DUPONT5.AT": ("1.25", "1.2"),
    "DUPONT5.EM": ("2", "2.5"),
    "DUPONT5.CHECK": ("0", "0"),
}


def test_e09a_dupont() -> None:
    values = by_id(
        run_decomposition(
            build_series(e09a_views()), [Decomposition.DUPONT3, Decomposition.DUPONT5]
        )
    )
    for result_id, (v23, v24) in E09A_FACTORS.items():
        for aid, expected in (("a_2023", v23), ("a_2024", v24)):
            value = values[result_id, aid]
            assert value.value == D(expected), (result_id, aid)
            assert value.status is Status.OK and value.reasons == ()
    assert values["DUPONT3.AT", "a_2024"].unit.value == "multiple"
    assert values["DUPONT3.NM", "a_2024"].unit.value == "ratio"


def test_e09b_short_period() -> None:
    rev, ni = D("600000.00"), D("30000.00")
    with context():
        roe = ni * 365 / 184 / D(400000)
        roa = D("60000.00") * 365 / 184 / D(1000000)
    metrics = [
        averaged("ROE", roe, ni, "420000.00", "380000.00", days=184, annualized=True),
        averaged("ROA", roa, "60000.00", "1100000.00", "900000.00", days=184, annualized=True),
        mr("NET_MARGIN", ni / rev),
        mr("REVENUE", rev),
        mr("NET_INCOME", ni),
        mr("EBIT", "60000.00"),
        mr("EQUITY", "420000.00"),
        mr("TOTAL_ASSETS", "1100000.00"),
    ]
    short = view("a", 2024, metrics, period=(date(2024, 7, 1), date(2024, 12, 31)))
    values = by_id(run_decomposition(build_series([short]), [Decomposition.DUPONT3]))
    at = values["DUPONT3.AT", "a"]
    assert at.value == D("1.190217391304347826086956522")
    assert at.status is Status.WARNING
    assert codes(at) == [
        ("input_warning", "intelligence", ("metric:ROA@a",)),
        ("annualized", "engine", ("metric:ROA@a",)),
    ]
    assert at.reasons[1].message == ANNUALIZED.message
    em = values["DUPONT3.EM", "a"]
    assert em.status is Status.OK and em.reasons == ()
    check = values["DUPONT3.CHECK", "a"]
    assert check.status is Status.WARNING
    assert codes(check) == [
        ("input_warning", "intelligence", ("metric:ROE@a",)),
        ("annualized", "engine", ("metric:ROE@a",)),
    ]


# --- E-09c / E-09d (§9.4 - §9.5) -----------------------------------------------------------
E09C_BRIDGE = {
    "CE.A.1": "200000.00",
    "CE.A.2": "10000.00",
    "CE.A.3": "0.00",
    "CE.A.4": "0.00",
    "CE.A.5": "-5000.00",
    "CE.B.6": "-100000.00",
    "CE.B.7": "-30000.00",
    "CE.B.8": "0.00",
    "CE.B.9": "-30000.00",
    "CE.B.11": "-15000.00",
    "CE.B.14": "-2000.00",
}


def test_e09c_bridge() -> None:
    before, after = e09c_views()
    values = bridge_values(before, after, {"a_2023": 0, "a_2024": 1})
    rows = {v.result_id: v for v in values}
    assert [v.result_id for v in values] == [
        *(f"BRIDGE:{code}" for code in E09C_BRIDGE),
        "BRIDGE.RESIDUAL",
    ]
    for code, expected in E09C_BRIDGE.items():
        assert rows[f"BRIDGE:{code}"].value == D(expected)
    b8 = rows["BRIDGE:CE.B.8"].value
    assert b8 is not None and str(b8) == "0.00"  # -1 x 0.00 = -0.00, canonicalised
    residual = rows["BRIDGE.RESIDUAL"].value
    assert residual is not None and residual == 0 and str(residual) == "0.00"
    total = sum((v.value for v in values if v.value is not None), D(0))
    assert total == D("28000.00")
    assert all(v.analysis_id == "a_2024" and v.unit.value == "eur" for v in values)


def test_e09d_volume_margin() -> None:
    before, after = e09c_views()
    assert before.metric("EBITDA_MARGIN").value == D("0.12")
    assert after.metric("EBITDA_MARGIN").value == D("0.1233333333333333333333333333")
    rows = {v.result_id: v for v in volmargin_values(before, after, {"a_2023": 0, "a_2024": 1})}
    assert rows["VOLMARGIN.VOLUME"].value == D("24333.33333333333333333333333")
    assert rows["VOLMARGIN.MARGIN"].value == D("3666.666666666666666666666630")
    assert rows["VOLMARGIN.RESIDUAL"].value == D("4E-23")
    assert all(v.status is Status.OK for v in rows.values())


# --- E-10a / E-10b / E-10c (§10) -----------------------------------------------------------
def test_e10a_shapley_dupont3() -> None:
    values = by_id(run_decomposition(build_series(e09a_views()), [Decomposition.DUPONT3]))
    expected = {
        "NM": "-0.01377083333333333333333333333",
        "AT": "-0.008708333333333333333333333333",
        "EM": "0.04747916666666666666666666667",
        "RESIDUAL": "-1E-29",
    }
    for component, text in expected.items():
        value = values[f"SHAPLEY.DUPONT3.{component}", "a_2024"]
        assert value.value == D(text) and value.status is Status.OK
    em = values["SHAPLEY.DUPONT3.EM", "a_2024"].as_dict()
    assert em["value_exact"] == "0.04747916666666666666666666667"
    assert em["period_end"] == "2024-12-31" and em["unit"] == "ratio"
    assert [
        (i["kind"], i["analysis_id"], i.get("metric_id") or i["result_id"], i["value_exact"])
        for i in em["inputs"]
    ] == [
        ("metric", "a_2023", "ROE", "0.2"),
        ("metric", "a_2024", "ROE", "0.225"),
        ("result", "a_2023", "DUPONT3.NM", "0.08"),
        ("result", "a_2023", "DUPONT3.AT", "1.25"),
        ("result", "a_2023", "DUPONT3.EM", "2"),
        ("result", "a_2024", "DUPONT3.NM", "0.075"),
        ("result", "a_2024", "DUPONT3.AT", "1.2"),
        ("result", "a_2024", "DUPONT3.EM", "2.5"),
    ]


def test_e10b_shapley_dupont5() -> None:
    values = by_id(run_decomposition(build_series(e09a_views()), [Decomposition.DUPONT5]))
    expected = {
        "TAX_BURDEN": "0",
        "INTEREST_BURDEN": "-0.01377083333333333333333333333",
        "EBIT_MARGIN": "0",
        "AT": "-0.008708333333333333333333333333",
        "EM": "0.04747916666666666666666666667",
        "RESIDUAL": "-1E-29",
    }
    for component, text in expected.items():
        assert values[f"SHAPLEY.DUPONT5.{component}", "a_2024"].value == D(text)


def test_e10c_two_factor_forms() -> None:
    r0, r1 = D("1000000.00"), D("1200000.00")
    m0, m1 = D("0.12"), D("0.1233333333333333333333333333")
    with context():
        phi_r, phi_m = shapley((r0, m0), (r1, m1))
    assert phi_r == D("24333.33333333333333333333335")  # §10.2 form (V-12)
    rows = {v.result_id: v for v in volmargin_values(*e09c_views(), {"a_2023": 0, "a_2024": 1})}
    assert rows["VOLMARGIN.VOLUME"].value == D("24333.33333333333333333333333")  # §9.5 form
    assert abs(phi_m - D("3666.666666666666666666666630")) < D("1E-20")


# --- E-04 (§4.4.5) -------------------------------------------------------------------------
def test_e04a_blocking_order() -> None:
    m23 = dupont_metrics(E09A[2023])
    m23 = [m for m in m23 if m.metric_id != "NET_MARGIN"]
    m23.append(mr("NET_MARGIN", None, reasons=[npd("i ricavi")]))
    m24 = [m for m in dupont_metrics(E09A[2024]) if m.metric_id != "ROE"]
    m24.append(mr("ROE", None, reasons=[npd("il patrimonio netto medio")]))
    series = build_series([view("a_2023", 2023, m23), view("a_2024", 2024, m24)])
    values = by_id(run_decomposition(series, [Decomposition.DUPONT3]))
    nm = values["SHAPLEY.DUPONT3.NM", "a_2024"]
    assert nm.status is Status.NOT_COMPUTABLE
    assert codes(nm) == [
        ("input_not_computable", "intelligence", ("metric:ROE@a_2024",)),
        ("non_positive_denominator", "engine", ("metric:ROE@a_2024",)),
        ("input_not_computable", "intelligence", ("metric:NET_MARGIN@a_2023",)),
        ("non_positive_denominator", "engine", ("metric:NET_MARGIN@a_2023",)),
    ]
    assert nm.reasons[3].message == "Indicatore non significativo: i ricavi è negativo."


def _negative_year(ni: str, ebt: str, ebit: str, rev: str, *, ta: tuple, eq: tuple) -> list:
    n, b, e, r = D(ni), D(ebt), D(ebit), D(rev)
    with context():
        avg_e = (D(eq[0]) + D(eq[1])) / 2
        avg_ta = (D(ta[0]) + D(ta[1])) / 2
        roe, roa = n / avg_e, e / avg_ta
    return [
        averaged("ROE", roe, n, eq[1], eq[0]),
        averaged("ROA", roa, e, ta[1], ta[0]),
        mr("NET_MARGIN", n / r),
        mr("EBIT_MARGIN", e / r),
        mr("REVENUE", r),
        mr("NET_INCOME", n),
        mr("PRE_TAX_INCOME", b),
        mr("EBIT", e),
        mr("EQUITY", eq[1]),
        mr("TOTAL_ASSETS", ta[1]),
    ]


def negative_views() -> list:
    a23 = view(
        "a_2023",
        2023,
        _negative_year(
            "-150000",
            "-125000",
            "-100000",
            "1000000",
            ta=("700000", "900000"),
            eq=("420000", "380000"),
        ),
    )
    a24 = view(
        "a_2024",
        2024,
        _negative_year(
            "-90000",
            "-80000",
            "-60000",
            "1200000",
            ta=("900000", "1100000"),
            eq=("380000", "420000"),
        ),
        prior_snapshot="snap-other",
    )
    return [a23, a24]


def test_e04b_warning_order() -> None:
    values = by_id(run_decomposition(build_series(negative_views()), [Decomposition.DUPONT5]))
    ib = values["SHAPLEY.DUPONT5.INTEREST_BURDEN", "a_2024"]
    assert ib.status is Status.WARNING
    assert codes(ib) == [
        ("prior_snapshot_differs", "intelligence", ("analysis:a_2024",)),
        ("sign_not_interpretable", "intelligence", ("metric:PRE_TAX_INCOME@a_2023",)),
        ("sign_not_interpretable", "intelligence", ("metric:PRE_TAX_INCOME@a_2024",)),
        ("sign_not_interpretable", "intelligence", ("metric:EBIT@a_2023",)),
        ("sign_not_interpretable", "intelligence", ("metric:EBIT@a_2024",)),
    ]
    tax = values["SHAPLEY.DUPONT5.TAX_BURDEN", "a_2024"]
    assert [c for c, _, _ in codes(tax)] == ["prior_snapshot_differs"] + [
        "sign_not_interpretable"
    ] * 2
    residual = values["SHAPLEY.DUPONT5.RESIDUAL", "a_2024"]
    assert codes(residual) == [("prior_snapshot_differs", "intelligence", ("analysis:a_2024",))]
    tb24 = values["DUPONT5.TAX_BURDEN", "a_2024"]
    assert tb24.value == D("1.125") and tb24.status is Status.WARNING
    assert values["DUPONT5.EBIT_MARGIN", "a_2024"].status is Status.OK
    em = values["DUPONT5.EM", "a_2024"]
    assert em.status is Status.OK and em.value == D("2.5")
    assert isinstance(em.value, Decimal)
