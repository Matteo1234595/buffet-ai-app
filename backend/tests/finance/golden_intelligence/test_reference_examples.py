"""The independent reference against every worked example of RULES rs-1.0.0 (v1.2).

These tests anchor ``reference.py`` to the numbers and messages written in the
specification: E-04 (reason order), E-06 (deltas), E-07 (trend), E-08 (entity comparison),
E-09a-d (decompositions), E-10a-c (Shapley), the rule examples of section 13 (L1-L11,
F1-F7, DET-01...COE-05), the full messages of appendix B.4 and the example of section 15.2.

The views are synthetic: they start from the frozen fixtures of this directory (or from the
fixture builder) and change single engine values with ``with_metric``. Nothing here imports
the intelligence package.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from tests.finance.golden_intelligence import build_fixtures as bf
from tests.finance.golden_intelligence import reference as ref

HERE = Path(__file__).resolve().parent
TOLERANCE = Fraction(1, 10**9)
POLICY = ref.illustrative_policy()
TAIL = " Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge)."
SUF = (
    " Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili"
    " o studi."
)


# --------------------------------------------------------------------------- helpers


@cache
def _fixture_views(name: str) -> dict[str, ref.View]:
    data = json.loads((HERE / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))
    return ref.load_fixture_views(data)


def alfa() -> list[ref.View]:
    """FORGE-TEST-GI01-ALFA 2021...2024 (12-month years; E-09a numbers in 2023-2024)."""
    views = _fixture_views("GI-01")
    return [views[f"FORGE-TEST-GI01-ALFA-{y}"] for y in (2021, 2022, 2023, 2024)]


def with_metric(
    view: ref.View,
    metric_id: str,
    value: str | None,
    *reasons: tuple[str, str],
    status: str | None = None,
) -> ref.View:
    """The view with one engine value replaced (lineage and variants unchanged)."""
    m = view.metric(metric_id)
    if status is None:
        status = "not_computable" if value is None else ("warning" if reasons else "ok")
    new = dataclasses.replace(
        m,
        status=status,
        value=None if value is None else Fraction(value),
        text=value,
        reasons=tuple(ref.EngineReason(c, msg) for c, msg in reasons),
    )
    return dataclasses.replace(view, results={**view.results, metric_id: new})


def with_lineage(view: ref.View, metric_id: str, lineage_ref: str, value: str) -> ref.View:
    m = view.metric(metric_id)
    inputs = tuple(
        dataclasses.replace(i, value=Fraction(value), text=value) if i.ref == lineage_ref else i
        for i in m.inputs
    )
    assert any(i.ref == lineage_ref for i in m.inputs)
    new = dataclasses.replace(m, inputs=inputs)
    return dataclasses.replace(view, results={**view.results, metric_id: new})


def series_of(metric_id: str, values: Sequence[str | None]) -> list[ref.View]:
    """ALFA 2021...2024 (last ``len(values)`` years) with ``metric_id`` set year by year."""
    base = alfa()[4 - len(values) :]
    return [
        v if x is None else with_metric(v, metric_id, x) for v, x in zip(base, values, strict=True)
    ]


def evaluate(
    rule_id: str,
    series: Sequence[ref.View],
    t: int,
    subject: str | None = None,
    param: ref.Param | None = None,
) -> dict[str, Any]:
    rp = POLICY.rules[rule_id]
    if param is None:
        param = dict(rp.subjects)[subject] if subject is not None else rp.param
    outcome = ref.evaluate(rule_id, subject, param, series, t, rp)
    return ref.evaluation_json(rule_id, subject, series, t, outcome, rp, param, POLICY)


def reasons(item: dict[str, Any]) -> list[tuple[str, str, tuple[str, ...]]]:
    return [(r["code"], r["source"], tuple(r["ref"])) for r in item["reasons"]]


def m(metric_id: str, view: ref.View) -> str:
    return f"metric:{metric_id}@{view.analysis_id}"


def an(view: ref.View) -> str:
    return f"analysis:{view.analysis_id}"


def rows_by_id(rows: Sequence[ref.ValueRow], analysis_id: str) -> dict[str, ref.ValueRow]:
    return {r.result_id: r for r in rows if r.view.analysis_id == analysis_id}


def row_reasons(row: ref.ValueRow) -> list[tuple[str, str, tuple[str, ...]]]:
    return reasons({"reasons": [r.as_json() for r in row.reasons]})


def close(value: Fraction | None, expected: str) -> bool:
    assert value is not None
    return abs(value - Fraction(expected)) <= TOLERANCE


IP: tuple[str, str, tuple[str, ...]] = ("illustrative_policy", "intelligence", ())


# --------------------------------------------------------------------------- E-04


def test_e04a_reason_order_input_before_chronology() -> None:
    v23, v24 = alfa()[2:]
    v23 = with_metric(
        v23,
        "NET_MARGIN",
        None,
        ("non_positive_denominator", "Indicatore non significativo: i ricavi è negativo."),
    )
    v24 = with_metric(
        v24,
        "ROE",
        None,
        (
            "non_positive_denominator",
            "Indicatore non significativo: il patrimonio netto medio è negativo.",
        ),
    )
    row = rows_by_id(ref.run_decomposition([v23, v24], ["DUPONT3"]), v24.analysis_id)[
        "SHAPLEY.DUPONT3.NM"
    ]
    assert row.status == "not_computable"
    assert row_reasons(row) == [
        ("input_not_computable", "intelligence", (m("ROE", v24),)),
        ("non_positive_denominator", "engine", (m("ROE", v24),)),
        ("input_not_computable", "intelligence", (m("NET_MARGIN", v23),)),
        ("non_positive_denominator", "engine", (m("NET_MARGIN", v23),)),
    ]


def test_e04b_warnings_order() -> None:
    v23, v24 = alfa()[2:]
    # EBT and EBIT negative in both years; NET_INCOME/REVENUE unchanged, so the product
    # TAX_BURDEN x INTEREST_BURDEN x EBIT_MARGIN still equals NET_MARGIN.
    v23 = with_metric(v23, "PRE_TAX_INCOME", "-100000.00")
    v23 = with_metric(v23, "EBIT", "-125000.00")
    v23 = with_metric(v23, "EBIT_MARGIN", "-0.125")
    v24 = with_metric(v24, "PRE_TAX_INCOME", "-112500.00")
    v24 = with_metric(v24, "EBIT", "-150000.00")
    v24 = with_metric(v24, "EBIT_MARGIN", "-0.125")
    v24 = dataclasses.replace(v24, prior_snapshot_id="FORGE-TEST-EX-SNAP-OTHER")
    row = rows_by_id(ref.run_decomposition([v23, v24], ["DUPONT5"]), v24.analysis_id)[
        "SHAPLEY.DUPONT5.INTEREST_BURDEN"
    ]
    assert row.status == "warning"
    assert row_reasons(row) == [
        ("prior_snapshot_differs", "intelligence", (an(v24),)),
        ("sign_not_interpretable", "intelligence", (m("PRE_TAX_INCOME", v23),)),
        ("sign_not_interpretable", "intelligence", (m("PRE_TAX_INCOME", v24),)),
        ("sign_not_interpretable", "intelligence", (m("EBIT", v23),)),
        ("sign_not_interpretable", "intelligence", (m("EBIT", v24),)),
    ]


# --------------------------------------------------------------------------- E-06, E-07


def test_e06_deltas() -> None:
    v23, v24 = alfa()[2:]
    assert v23.metric("ROE").value == Fraction("0.2")
    assert v24.metric("ROE").value == Fraction("0.225")
    rows = rows_by_id(ref.run_trend([v23, v24], ["ROE"]), v24.analysis_id)
    assert rows["DELTA_ABS:ROE"].status == "ok"
    assert rows["DELTA_ABS:ROE"].value == Fraction("0.025")
    assert rows["DELTA_REL:ROE"].value == Fraction("0.125")
    # T = 2: trend not computable, deltas still computed (review R-14)
    assert rows["TREND.SLOPE:ROE"].status == "not_computable"
    assert row_reasons(rows["TREND.SLOPE:ROE"]) == [
        ("insufficient_history", "intelligence", (an(v24),))
    ]
    v23n = with_metric(v23, "ROE", "-0.05")
    rows = rows_by_id(ref.run_trend([v23n, v24], ["ROE"]), v24.analysis_id)
    assert rows["DELTA_ABS:ROE"].value == Fraction("0.275")
    assert rows["DELTA_REL:ROE"].status == "not_computable"
    assert row_reasons(rows["DELTA_REL:ROE"]) == [
        ("non_positive_base", "intelligence", (m("ROE", v23n),))
    ]


def test_e07_trend() -> None:
    s = series_of("ROE", ["0.20", "0.18", "0.15"])
    rows = rows_by_id(ref.run_trend(s, ["ROE"]), s[-1].analysis_id)
    assert rows["TREND.SLOPE:ROE"].status == "ok"
    assert rows["TREND.SLOPE:ROE"].value == Fraction("-0.025")
    assert rows["TREND.WORSENING_RUN:ROE"].value == 2
    s = series_of("ROE", ["0.12", "0.10", "0.08", "0.07"])
    rows = rows_by_id(ref.run_trend(s, ["ROE"]), s[-1].analysis_id)
    assert rows["TREND.SLOPE:ROE"].value == Fraction("-0.017")
    assert ref.trend_slope([Fraction(x) for x in ("0.12", "0.10", "0.08", "0.07")]) == Fraction(
        "-0.017"
    )


# --------------------------------------------------------------------------- E-08


def _e08_group(*, epsilon: bool) -> list[ref.View]:
    views = _fixture_views("GI-07")
    names = ["ALFA", "BETA", "GAMMA", "DELTA"] + (["EPSILON"] if epsilon else [])
    group = []
    for name in names:
        view = next(v for v in views.values() if v.entity_id == f"FORGE-TEST-GI07-{name}")
        if name == "DELTA":  # "stessa chiusura" in E-08
            view = dataclasses.replace(
                view, period_start=date(2024, 1, 1), period_end=date(2024, 12, 31)
            )
        group.append(view)
    return group


def test_e08_entity_comparison() -> None:
    group = _e08_group(epsilon=False)
    alfa_v, beta, gamma, delta = group
    rows = {r.result_id: r for r in ref.run_comparison(group, ["ROE"], beta.entity_id)}
    assert rows[f"CMP.DIFF_REF:ROE@{alfa_v.entity_id}"].value == Fraction("-0.08")
    assert rows[f"CMP.DIFF_REF:ROE@{gamma.entity_id}"].value == Fraction("-0.13")
    d = rows[f"CMP.DIFF_REF:ROE@{delta.entity_id}"]
    assert d.status == "not_computable"
    assert row_reasons(d) == [
        ("input_not_computable", "intelligence", (m("ROE", delta),)),
        ("non_positive_denominator", "engine", (m("ROE", delta),)),
    ]
    v = rows[f"CMP.VALUE:ROE@{delta.entity_id}"]
    assert v.status == "not_computable"
    assert row_reasons(v) == [("non_positive_denominator", "engine", (m("ROE", delta),))]
    med = rows["CMP.MEDIAN:ROE"]
    assert med.status == "warning"
    assert med.value == Fraction("0.10")
    assert med.view.entity_id == beta.entity_id
    assert row_reasons(med) == [
        ("members_excluded", "intelligence", (f"entity:{delta.entity_id}",))
    ]
    group5 = _e08_group(epsilon=True)
    rows = {r.result_id: r for r in ref.run_comparison(group5, ["ROE"], beta.entity_id)}
    assert rows["CMP.MEDIAN:ROE"].value == Fraction("0.14")


# --------------------------------------------------------------------------- E-09, E-10


def test_e09a_factors() -> None:
    v = alfa()
    rows = ref.run_decomposition(v[2:], ["DUPONT3", "DUPONT5"])
    expected = {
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
    for view, k in ((v[2], 0), (v[3], 1)):
        by_id = rows_by_id(rows, view.analysis_id)
        for result_id, values in expected.items():
            assert by_id[result_id].status == "ok", result_id
            assert by_id[result_id].value == Fraction(values[k]), result_id


def _short_year_view() -> ref.View:
    facts = bf.Facts(
        "2024-07-01",
        "2024-12-31",
        A1="600000.00",
        B9="400000.00",
        B6="100000.00",
        DA="20000.00",
        INT="10000.00",
        EBT="70000.00",
        NI="50000.00",
        TA="1100000.00",
        E="450000.00",
        CA="500000.00",
        CL="300000.00",
        INV="100000.00",
        CASH="80000.00",
        CIN="800000.00",
        TR="200000.00",
        TP="150000.00",
        FD="300000.00",
        CFO=None,
        CFI=None,
    )
    data = bf.analysis("EX", "SHORT", facts, bf.Balances("900000.00", "350000.00", "700000.00"))
    return ref.view_from_json(data, ref.FORMULA_SET)


def test_e09b_short_year() -> None:
    view = _short_year_view()
    assert view.period_days == 184
    rows = rows_by_id(ref.run_decomposition([view], ["DUPONT3"]), view.analysis_id)
    at = rows["DUPONT3.AT"]
    assert at.value == Fraction(600000 * 365, 184 * 1000000)
    assert close(at.value, "1.190217391304347826086956522")
    assert at.status == "warning"
    assert row_reasons(at) == [
        ("input_warning", "intelligence", (m("ROA", view),)),
        ("annualized", "engine", (m("ROA", view),)),
    ]
    assert rows["DUPONT3.EM"].status == "ok"
    assert rows["DUPONT3.EM"].reasons == []
    assert rows["DUPONT3.CHECK"].status == "warning"
    assert row_reasons(rows["DUPONT3.CHECK"]) == [
        ("input_warning", "intelligence", (m("ROE", view),)),
        ("annualized", "engine", (m("ROE", view),)),
    ]


def _e09c_views() -> list[ref.View]:
    def year(y: int, **items: str) -> bf.Facts:
        start, end = bf.fy(y)
        common = {
            "DA": "20000.00",
            "INT": "5000.00",
            "TA": "1000000.00",
            "E": "400000.00",
            "CA": "500000.00",
            "CL": "300000.00",
            "INV": "100000.00",
            "CASH": "50000.00",
            "CIN": "800000.00",
            "TR": "200000.00",
            "TP": "150000.00",
            "FD": "300000.00",
            "CFO": None,
            "CFI": None,
        }
        return bf.Facts(start, end, **{**common, **items})  # type: ignore[arg-type]

    f23 = year(
        2023,
        A1="1000000.00",
        A5="20000.00",
        B6="400000.00",
        B7="200000.00",
        B8="50000.00",
        B9="250000.00",
        B11="-10000.00",
        B14="10000.00",
        EBT="95000.00",
        NI="66500.00",
    )
    f24 = year(
        2024,
        A1="1200000.00",
        A2="10000.00",
        A5="15000.00",
        B6="500000.00",
        B7="230000.00",
        B8="50000.00",
        B9="280000.00",
        B11="5000.00",
        B14="12000.00",
        EBT="123000.00",
        NI="86100.00",
    )
    data = bf.series(
        "EX", "BRIDGE", [f23, f24], bf.Balances("1000000.00", "400000.00", "800000.00")
    )
    return [ref.view_from_json(a, ref.FORMULA_SET) for a in data]


def test_e09c_bridge() -> None:
    v23, v24 = _e09c_views()
    assert v23.metric("EBITDA").value == 120000
    assert v24.metric("EBITDA").value == 148000
    rows = rows_by_id(ref.run_decomposition([v23, v24], ["BRIDGE"]), v24.analysis_id)
    expected = {
        "CE.A.1": 200000,
        "CE.A.2": 10000,
        "CE.A.3": 0,
        "CE.A.4": 0,
        "CE.A.5": -5000,
        "CE.B.6": -100000,
        "CE.B.7": -30000,
        "CE.B.8": 0,
        "CE.B.9": -30000,
        "CE.B.11": -15000,
        "CE.B.14": -2000,
    }
    for code, value in expected.items():
        assert rows[f"BRIDGE:{code}"].value == value, code
    assert sum(expected.values()) == 28000
    assert rows["BRIDGE.RESIDUAL"].value == 0
    assert rows["BRIDGE:CE.B.8"].as_json()["value"] == "0"  # -1 x 0 is canonical 0


def test_e09d_volmargin_and_e10c() -> None:
    v23, v24 = _e09c_views()
    m23, m24 = v23.metric("EBITDA_MARGIN").val(), v24.metric("EBITDA_MARGIN").val()
    assert m23 == Fraction("0.12")
    assert m24 == Fraction("0.1233333333333333333333333333")
    rows = rows_by_id(ref.run_decomposition([v23, v24], ["VOLMARGIN"]), v24.analysis_id)
    volume = rows["VOLMARGIN.VOLUME"].value
    assert volume == Fraction("24333.33333333333333333333333")
    assert rows["VOLMARGIN.MARGIN"].value == Fraction("3666.666666666666666666666630")
    residual = rows["VOLMARGIN.RESIDUAL"].value
    assert residual == Fraction("4E-23")
    assert abs(residual) <= Fraction("1.48E-15")
    assert ref.fmt(Fraction("24333.33333333333333333333333"), "eur", "always") == "+24.333 €"
    assert ref.fmt(Fraction("3666.666666666666666666666630"), "eur", "always") == "+3.667 €"
    # E-10c: the closed form of section 9.5 is Shapley with n = 2; exact values coincide,
    # the two Decimal forms differ only in the last digit (V-12)
    phi = ref.shapley([Fraction(1000000), m23], [Fraction(1200000), m24])
    assert phi[0] == volume
    assert close(phi[0], "24333.33333333333333333333335")


def test_e10a_shapley_dupont3() -> None:
    v23, v24 = alfa()[2:]
    rows = rows_by_id(ref.run_decomposition([v23, v24], ["DUPONT3"]), v24.analysis_id)
    assert rows["SHAPLEY.DUPONT3.NM"].value == Fraction(-661, 48000)
    assert rows["SHAPLEY.DUPONT3.AT"].value == Fraction(-209, 24000)
    assert rows["SHAPLEY.DUPONT3.EM"].value == Fraction(2279, 48000)
    assert rows["SHAPLEY.DUPONT3.RESIDUAL"].value == 0
    assert close(rows["SHAPLEY.DUPONT3.NM"].value, "-0.01377083333333333333333333333")
    total = sum(
        (rows[f"SHAPLEY.DUPONT3.{f}"].value or Fraction(0) for f in ("NM", "AT", "EM")),
        start=Fraction(0),
    )
    assert total == Fraction(1, 40)
    assert ref.shapley(
        [Fraction("0.08"), Fraction("1.25"), Fraction(2)],
        [Fraction("0.075"), Fraction("1.2"), Fraction("2.5")],
    ) == [Fraction(-661, 48000), Fraction(-209, 24000), Fraction(2279, 48000)]
    assert ref.fmt(Fraction(-661, 48000), "points", "always") == "-1,38"
    assert ref.fmt(Fraction(2279, 48000), "points", "always") == "+4,75"


def test_e10b_shapley_dupont5() -> None:
    v23, v24 = alfa()[2:]
    rows = rows_by_id(ref.run_decomposition([v23, v24], ["DUPONT5"]), v24.analysis_id)
    expected = {
        "TAX_BURDEN": Fraction(0),
        "INTEREST_BURDEN": Fraction(-661, 48000),
        "EBIT_MARGIN": Fraction(0),
        "AT": Fraction(-209, 24000),
        "EM": Fraction(2279, 48000),
        "RESIDUAL": Fraction(0),
    }
    for name, value in expected.items():
        assert rows[f"SHAPLEY.DUPONT5.{name}"].status == "ok"
        assert rows[f"SHAPLEY.DUPONT5.{name}"].value == value, name


# --------------------------------------------------------------------------- level rules

NB = "Nel periodo i flussi operativi al netto degli investimenti non sono negativi: "
LEVEL_CASES: list[tuple[str, str, str, tuple[tuple[str, str], ...], str]] = [
    (
        "L1",
        "CURRENT_RATIO",
        "0.9375",
        (),
        "[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di disponibilità "
        "(current ratio): 0,94x, inferiore al minimo di 1,00x." + TAIL + SUF,
    ),
    (
        "L2",
        "CURRENT_RATIO",
        "1",
        (),
        "[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di disponibilità "
        "(current ratio): 1,00x, non inferiore al minimo di 1,00x." + TAIL + SUF,
    ),
    (
        "L4",
        "EQUITY_RATIO",
        "-0.05",
        (bf.R_NEGATIVE_EQUITY,),
        "[LIV-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di autonomia "
        "finanziaria: -5,00%, inferiore al minimo di 10,00%." + TAIL + SUF,
    ),
    (
        "L5",
        "ICR",
        "1.25",
        (),
        "[LIV-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Copertura degli oneri "
        "finanziari (ICR): 1,25x, inferiore al minimo di 1,50x." + TAIL + SUF,
    ),
    (
        "L6",
        "DSCR",
        "0.8",
        (),
        "[LIV-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di copertura del "
        "servizio del debito (DSCR), variante dscr_historical: 0,80x, inferiore al minimo di "
        "1,00x." + TAIL + SUF,
    ),
    (
        "L7",
        "PFN_EBITDA",
        "4.5",
        (),
        "[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. PFN / EBITDA: 4,50x, "
        "superiore al massimo di 4,00x." + TAIL + SUF,
    ),
    (
        "L8",
        "PFN_EBITDA",
        "-0.8",
        (),
        "[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. PFN / EBITDA: -0,80x, "
        "non superiore al massimo di 4,00x." + TAIL + SUF,
    ),
    (
        "L10",
        "CASH_RUNWAY",
        "7.5",
        (),
        "[LIV-06 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Autonomia di cassa: 7,5 mesi, "
        "inferiore al minimo di 12,0 mesi." + TAIL + SUF,
    ),
]
LEVEL_RULE = {
    "CURRENT_RATIO": "LIV-01",
    "EQUITY_RATIO": "LIV-02",
    "ICR": "LIV-03",
    "DSCR": "LIV-04",
    "PFN_EBITDA": "LIV-05",
    "CASH_RUNWAY": "LIV-06",
}


@pytest.mark.parametrize(
    ("metric_id", "value", "engine", "text"),
    [pytest.param(*case[1:], id=case[0]) for case in LEVEL_CASES],
)
def test_level_rules(
    metric_id: str, value: str, engine: tuple[tuple[str, str], ...], text: str
) -> None:
    s = alfa()
    s[3] = with_metric(s[3], metric_id, value, *engine)
    item = evaluate(LEVEL_RULE[metric_id], s, 3)
    assert item["message_it"] == text
    triggered = ", inferiore al" in text or ", superiore al" in text
    assert item["outcome"] == ("triggered" if triggered else "not_triggered")
    assert item["severity"] == ("attention" if triggered else None)
    expected = [IP]
    if engine:
        expected = [
            ("input_warning", "intelligence", (m(metric_id, s[3]),)),
            (engine[0][0], "engine", (m(metric_id, s[3]),)),
            IP,
        ]
    assert reasons(item) == expected


def test_level_rules_not_evaluable() -> None:
    s = alfa()
    s3 = with_metric(
        s[3],
        "CURRENT_RATIO",
        None,
        (
            "non_positive_denominator",
            "Indicatore non significativo: le passività correnti è negativo.",
        ),
    )
    item = evaluate("LIV-01", [*s[:3], s3], 3)  # L3
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [
        ("input_not_computable", "intelligence", (m("CURRENT_RATIO", s3),)),
        ("non_positive_denominator", "engine", (m("CURRENT_RATIO", s3),)),
    ]
    assert item["message_it"] == (
        "[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Indice di "
        "disponibilità sotto il minimo» non è valutabile. Motivi: Dato di input non calcolabile "
        "dal motore. Indicatore non significativo: le passività correnti è negativo."
    )
    assert item["template_id"] == "common.not_evaluable.v1"
    s3 = with_metric(s[3], "PFN_EBITDA", "-2.5", bf.R_NEGATIVE_DENOMINATOR)
    item = evaluate("LIV-05", [*s[:3], s3], 3)  # L9
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [("input_not_interpretable", "intelligence", (m("PFN_EBITDA", s3),))]
    assert item["message_it"] == (
        "[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «PFN / EBITDA sopra "
        "il massimo» non è valutabile. Motivi: Il valore dell'indicatore è calcolato ma non è "
        "interpretabile come multiplo."
    )
    s3 = with_metric(s[3], "CASH_RUNWAY", None, bf.R_NOT_BURNING)
    item = evaluate("LIV-06", [*s[:3], s3], 3)  # L11
    assert reasons(item) == [
        ("input_not_computable", "intelligence", (m("CASH_RUNWAY", s3),)),
        ("not_burning_cash", "engine", (m("CASH_RUNWAY", s3),)),
    ]
    assert item["message_it"] == (
        "[LIV-06 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Autonomia di cassa "
        "sotto il minimo» non è valutabile. Motivi: Dato di input non calcolabile dal motore. "
        + NB
        + "l'autonomia di cassa non è definita."
    )


def test_section_15_2_example() -> None:
    s = alfa()
    s[3] = with_metric(s[3], "CURRENT_RATIO", "0.9375")
    item = evaluate("LIV-01", s, 3)
    assert {k: item[k] for k in ("rule_id", "rule_version", "rule_set", "subject")} == {
        "rule_id": "LIV-01",
        "rule_version": 1,
        "rule_set": "rs-1.0.0",
        "subject": None,
    }
    assert item["period_end"] == "2024-12-31"
    assert item["outcome"] == "triggered"
    assert item["severity"] == "attention"
    assert item["inputs"] == [
        {
            "analysis_id": s[3].analysis_id,
            "metric_id": "CURRENT_RATIO",
            "period_end": "2024-12-31",
            "status": "ok",
            "value_exact": "0.9375",
        }
    ]
    assert item["derived"] == []
    assert item["parameters"] == [
        {
            "name": "min",
            "value": "1.00",
            "unit": "multiple",
            "illustrative": True,
            "provenance": {
                "kind": "forge_illustrative",
                "source": "Valore illustrativo Forge per test e dimostrazione; non deriva da "
                "norme, principi contabili o studi.",
            },
        }
    ]
    assert item["reasons"] == [
        {
            "code": "illustrative_policy",
            "source": "intelligence",
            "ref": [],
            "message": SUF.strip(),
        }
    ]
    assert item["template_id"] == "LIV-01.triggered.v1"


# --------------------------------------------------------------------------- fact rules


FACT_CASES: list[tuple[str, str, dict[str, str], str, str | None, str]] = [
    (
        "F1",
        "FAT-01",
        {"EQUITY": "-42000.00"},
        "triggered",
        "significant",
        "Patrimonio netto: -42.000 €, valore negativo.",
    ),
    (
        "F2",
        "FAT-01",
        {"EQUITY": "0.00"},
        "not_triggered",
        None,
        "Patrimonio netto: 0 €, valore non negativo.",
    ),
    (
        "F3",
        "FAT-02",
        {"EBITDA": "0.00"},
        "triggered",
        "attention",
        "Margine operativo lordo (EBITDA), variante ebitda_reported: 0 €, valore non positivo.",
    ),
    (
        "F4",
        "FAT-03",
        {"CF_OPERATING": "-15000.00"},
        "triggered",
        "attention",
        "Flusso di cassa della gestione operativa (rendiconto ricostruito, OIC 10, metodo "
        "indiretto): -15.000 €, valore negativo.",
    ),
    (
        "F6",
        "FAT-04",
        {"NET_INCOME": "50000.00", "CF_OPERATING": "-15000.00"},
        "triggered",
        "info",
        "Utile (perdita) dell'esercizio: 50.000 €, positivo; Flusso di cassa della gestione "
        "operativa (rendiconto ricostruito): -15.000 €, negativo.",
    ),
    (
        "F7",
        "FAT-04",
        {"NET_INCOME": "0.00", "CF_OPERATING": "-15000.00"},
        "not_triggered",
        None,
        "Utile (perdita) dell'esercizio: 0 €; Flusso di cassa della gestione operativa "
        "(rendiconto ricostruito): -15.000 €. La combinazione di utile positivo e flusso "
        "negativo non si verifica.",
    ),
]


@pytest.mark.parametrize(
    ("rule_id", "values", "outcome", "severity", "body"),
    [pytest.param(*case[1:], id=case[0]) for case in FACT_CASES],
)
def test_fact_rules(
    rule_id: str, values: dict[str, str], outcome: str, severity: str | None, body: str
) -> None:
    s = alfa()
    for metric_id, value in values.items():
        s[3] = with_metric(s[3], metric_id, value)
    item = evaluate(rule_id, s, 3)
    assert item["outcome"] == outcome
    assert item["severity"] == severity
    assert reasons(item) == [IP]
    assert item["message_it"] == (
        f"[{rule_id} v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. {body}{SUF}"
    )


def test_fact_rule_not_evaluable() -> None:
    s = alfa()
    s[3] = with_metric(s[3], "CF_OPERATING", None, bf.R_REQUIRES_PRIOR)
    item = evaluate("FAT-03", s, 3)  # F5
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [
        ("input_not_computable", "intelligence", (m("CF_OPERATING", s[3]),)),
        ("requires_prior_period", "engine", (m("CF_OPERATING", s[3]),)),
    ]
    assert item["message_it"] == (
        "[FAT-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Flusso di cassa "
        "della gestione operativa negativo» non è valutabile. Motivi: Dato di input non "
        "calcolabile dal motore. Il calcolo richiede il bilancio dell'esercizio precedente."
    )


# --------------------------------------------------------------------------- DET rules


def test_det01() -> None:
    s = series_of("NET_INCOME", ["30000.00", "-10000.00", "-25000.00", "5000.00"])
    items = [evaluate("DET-01", s, t) for t in range(4)]
    assert [i["outcome"] for i in items] == [
        "not_triggered",
        "not_triggered",
        "triggered",
        "not_triggered",
    ]
    assert items[2]["severity"] == "attention"
    assert [{d["id"]: d["value"] for d in i["derived"]}.get("DET-01.RUN") for i in items] == [
        "0",
        "1",
        "2",
        "0",
    ]
    assert items[2]["message_it"] == (
        "[DET-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2023. Utile (perdita) dell'esercizio: "
        "perdita in 2 esercizi consecutivi (31/12/2022: -10.000 €; 31/12/2023: -25.000 €)."
        + TAIL
        + SUF
    )
    assert items[1]["message_it"] == (
        "[DET-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2022. Utile (perdita) dell'esercizio: "
        "non risultano 2 esercizi consecutivi in perdita fino a questo esercizio; l'esercizio "
        "chiuso il 31/12/2021 non è in perdita (30.000 €)." + TAIL + SUF
    )
    # series starting in 2022
    s22 = s[1:]
    item = evaluate("DET-01", s22, 0)
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [("insufficient_history", "intelligence", (an(s22[0]),))]
    assert item["derived"] == []
    blocked = [dataclasses.replace(s22[0], blocked=True), *s22[1:]]
    item = evaluate("DET-01", blocked, 0)
    assert reasons(item) == [("analysis_blocked", "intelligence", (an(blocked[0]),))]


def test_det02() -> None:
    s = series_of("ROE", ["0.12", "0.10", "0.08", "0.07"])
    items = [evaluate("DET-02", s, t, "ROE") for t in range(4)]
    assert [i["outcome"] for i in items] == ["not_evaluable"] * 3 + ["triggered"]
    for t in range(3):
        assert reasons(items[t]) == [("insufficient_history", "intelligence", (an(s[t]),))]
    assert items[3]["severity"] == "attention"
    assert items[3]["message_it"] == (
        "[DET-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Redditività del capitale "
        "proprio (ROE): peggioramento, nel verso dichiarato dal rule set, in 3 variazioni "
        "consecutive (31/12/2021: 12,00%; 31/12/2022: 10,00%; 31/12/2023: 8,00%; 31/12/2024: "
        "7,00%)." + TAIL + SUF
    )
    s = series_of("ROE", ["0.12", "0.10", "0.08", "0.08"])
    item = evaluate("DET-02", s, 3, "ROE")
    assert item["outcome"] == "not_triggered"
    assert item["message_it"] == (
        "[DET-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Redditività del capitale "
        "proprio (ROE): le ultime 3 variazioni non sono tutte peggiorative; la variazione dal "
        "31/12/2023 al 31/12/2024 non lo è (8,00% → 8,00%)." + TAIL + SUF
    )


def _p020() -> ref.Param:
    return dataclasses.replace(dict(POLICY.rules["DET-03"].subjects)["REVENUE"], text="0.20")


def test_det03() -> None:
    s = series_of("REVENUE", ["1000000.00", "750000.00"])
    item = evaluate("DET-03", s, 1, "REVENUE")
    assert item["outcome"] == "triggered"
    assert item["severity"] == "attention"
    assert {d["id"]: d["value"] for d in item["derived"]} == {"DELTA_REL:REVENUE": "-0.25"}
    assert item["message_it"] == (
        "[DET-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Ricavi delle vendite e delle "
        "prestazioni: variazione del -25,00% rispetto all'esercizio precedente (1.000.000 € → "
        "750.000 €); la variazione sfavorevole supera il limite di 20,00%." + TAIL + SUF
    )
    short = [s[0], dataclasses.replace(s[1], period_start=date(2024, 7, 1))]
    assert short[1].period_days == 184
    item = evaluate("DET-03", short, 1, "REVENUE")
    assert item["outcome"] == "not_evaluable"
    assert [r[0] for r in reasons(item)] == ["period_length_differs"]
    s = series_of("PFN", ["-50000.00", "100000.00"])
    item = evaluate("DET-03", s, 1, "PFN", _p020())
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [("non_positive_base", "intelligence", (m("PFN", s[0]),))]
    s = series_of("PFN", ["400000.00", "520000.00"])
    item = evaluate("DET-03", s, 1, "PFN", _p020())
    assert item["outcome"] == "triggered"
    assert {d["id"]: d["value"] for d in item["derived"]} == {"DELTA_REL:PFN": "0.3"}


def test_det04() -> None:
    s = series_of("EBITDA_MARGIN", ["0.12", "0.085"])
    item = evaluate("DET-04", s, 1)
    assert item["outcome"] == "triggered"
    assert item["severity"] == "info"
    assert {d["id"]: d["value"] for d in item["derived"]} == {"DET-04.DECLINE": "0.035"}
    assert item["message_it"] == (
        "[DET-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. EBITDA margin: calo di 3,50 "
        "punti percentuali (12,00% → 8,50%), oltre il limite di 3,00 punti." + TAIL + SUF
    )


# --------------------------------------------------------------------------- COE rules


def _two(values: dict[str, tuple[str, str]]) -> list[ref.View]:
    s = alfa()[2:]
    for metric_id, (a, b) in values.items():
        s = [with_metric(s[0], metric_id, a), with_metric(s[1], metric_id, b)]
    return s


def test_coe01_coe02() -> None:
    s = _two(
        {"TRADE_RECEIVABLES": ("200000.00", "260000.00"), "REVENUE": ("1000000.00", "1050000.00")}
    )
    item = evaluate("COE-01", s, 1)
    assert item["outcome"] == "triggered"
    assert item["severity"] == "info"
    assert reasons(item) == [IP]
    assert item["message_it"] == (
        "[COE-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Crediti commerciali: +30,00%; "
        "Ricavi delle vendite e delle prestazioni: +5,00%. La differenza di +25,00 punti "
        "percentuali supera il limite di 20,00 punti." + TAIL + SUF
    )
    s = _two({"INVENTORIES": ("150000.00", "165000.00"), "REVENUE": ("1000000.00", "1050000.00")})
    item = evaluate("COE-02", s, 1)
    assert item["outcome"] == "not_triggered"
    assert item["message_it"] == (
        "[COE-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Rimanenze: +10,00%; Ricavi "
        "delle vendite e delle prestazioni: +5,00%. La differenza di +5,00 punti percentuali "
        "non supera il limite di 20,00 punti." + TAIL + SUF
    )


def test_coe03_coe04() -> None:
    item = evaluate("COE-03", _two({"DSO": ("60", "95.5")}), 1)
    assert (item["outcome"], item["severity"]) == ("triggered", "info")
    assert item["message_it"] == (
        "[COE-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di incasso dai "
        "clienti (DSO): da 60,0 giorni a 95,5 giorni (+35,5 giorni), variazione superiore a "
        "30,0 giorni." + TAIL + SUF
    )
    item = evaluate("COE-04", _two({"DIO": ("40", "45")}), 1)
    assert item["outcome"] == "not_triggered"
    assert item["message_it"] == (
        "[COE-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di giacenza delle "
        "rimanenze (DIO): da 40,0 giorni a 45,0 giorni (+5,0 giorni), variazione non superiore "
        "a 30,0 giorni." + TAIL + SUF
    )


def test_coe05() -> None:
    s = _two({"DPO": ("90", "58")})
    s = [
        with_lineage(s[0], "DPO", "param:vat_rate", "0.22"),
        with_lineage(s[1], "DPO", "param:vat_rate", "0.10"),
    ]
    item = evaluate("COE-05", s, 1)
    assert (item["outcome"], item["severity"]) == ("triggered", "info")
    assert reasons(item) == [
        ("parameter_differs", "intelligence", (m("DPO", s[0]), m("DPO", s[1]), "param:vat_rate")),
        IP,
    ]
    assert item["message_it"] == (
        "[COE-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di pagamento ai "
        "fornitori (DPO): da 90,0 giorni a 58,0 giorni (-32,0 giorni), variazione superiore a "
        "30,0 giorni." + TAIL + SUF
    )
    s = alfa()[2:]
    s1 = with_metric(
        s[1],
        "DPO",
        None,
        ("zero_denominator", "Indicatore non calcolabile: gli acquisti è pari a zero."),
    )
    item = evaluate("COE-05", [s[0], s1], 1)
    assert item["outcome"] == "not_evaluable"
    assert reasons(item) == [
        ("input_not_computable", "intelligence", (m("DPO", s1),)),
        ("zero_denominator", "engine", (m("DPO", s1),)),
    ]
    assert item["message_it"] == (
        "[COE-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Variazione dei "
        "giorni medi di pagamento oltre il limite» non è valutabile. Motivi: Dato di input non "
        "calcolabile dal motore. Indicatore non calcolabile: gli acquisti è pari a zero."
    )
