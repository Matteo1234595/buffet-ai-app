"""Comparability (RULES §5), deltas (§6), trend (§7), entity comparison (§8), directions (§11)."""

from __future__ import annotations

from datetime import date

from forge.finance.engine.model import AnalysisParameters, Reason, Status
from forge.finance.intelligence.comparability import (
    differing_params,
    method_params,
    pair_groups,
    prior_snapshot_groups,
)
from forge.finance.intelligence.comparison import comparison_values, median
from forge.finance.intelligence.output import IntelligenceValue
from forge.finance.intelligence.request import build_group, build_series
from forge.finance.intelligence.run import run_comparison, run_trend
from forge.finance.intelligence.tables import (
    DIRECTIONS,
    Direction,
    MetricClass,
    metric_class,
)
from forge.finance.intelligence.trend import is_worsening, slope, worsening_run
from tests.finance.intelligence.helpers import (
    ANNUALIZED,
    D,
    engine_series,
    engine_view,
    mr,
    npd,
    view,
)

NEG = Reason(
    "negative_denominator",
    "L'EBITDA è negativo: il valore è calcolato ma non è interpretabile come multiplo.",
)


def by_id(values: tuple[IntelligenceValue, ...] | list[IntelligenceValue]) -> dict:
    return {(v.result_id, v.analysis_id): v for v in values}


def refs(value: IntelligenceValue) -> list[tuple[str, tuple[str, ...]]]:
    return [(r.code, r.ref) for r in value.reasons]


# --- §5.2, §11 tables ---------------------------------------------------------------------
def test_classes_and_directions() -> None:
    assert metric_class("EBITDA") is MetricClass.FLOW
    assert metric_class("CIN") is MetricClass.STOCK
    assert metric_class("ROE") is MetricClass.NORMALIZED
    assert metric_class("EVA") is MetricClass.NORMALIZED
    assert DIRECTIONS["ROE"] is Direction.HIGHER_IS_FAVOURABLE
    assert DIRECTIONS["PFN_EBITDA"] is Direction.LOWER_IS_FAVOURABLE
    assert "DPO" not in DIRECTIONS
    assert not is_worsening(D(0), Direction.HIGHER_IS_FAVOURABLE)
    assert not is_worsening(D(0), Direction.LOWER_IS_FAVOURABLE)
    assert is_worsening(D(1), Direction.LOWER_IS_FAVOURABLE)
    assert worsening_run([D(1), D(2), D(3)], Direction.LOWER_IS_FAVOURABLE) == 2
    assert worsening_run([D(3), D(2), D(2)], Direction.HIGHER_IS_FAVOURABLE) == 0
    assert slope([D(1), D(2)]) == D(1)


# --- §5.4 method parameters ---------------------------------------------------------------
def _roic(aid: str, y: int, rate: str | None, vat: str | None = None) -> object:
    return view(
        aid,
        y,
        [
            mr(
                "ROIC",
                "0.1",
                inputs=[
                    ("NOPAT", "current", 10),
                    ("CIN", "current", 100),
                    ("CIN", "prior", 100),
                    ("param:period_days", "current", 365),
                ],
            ),
            mr(
                "NOPAT",
                "10",
                inputs=[("EBIT", "current", 13), ("param:nopat_tax_rate", "current", rate)],
            ),
            mr(
                "EBIT", "13", inputs=[("CE.A.1", "current", 13), ("param:vat_rate", "current", vat)]
            ),
            mr(
                "CIN",
                "100",
                inputs=[
                    ("PFN", "current", 1),
                    ("param:lease_debt", "current", 5),
                    ("EQUITY", "prior", 3),
                ],
            ),
            mr("PFN", "1"),
        ],
    )


def test_method_params_transitive_closure() -> None:
    a = _roic("a0", 2023, "0.22")
    b = _roic("a1", 2024, "0.220")
    assert method_params(a, "ROIC") == {"nopat_tax_rate": D("0.22")}  # lease_debt excluded
    assert differing_params(a, b, "ROIC") == ()  # 0.22 = 0.220
    c = _roic("a1", 2024, "0.24", vat="0.22")
    assert differing_params(a, c, "ROIC") == ("nopat_tax_rate", "vat_rate")
    d = _roic("a1", 2024, None)  # null value = absent (V-09)
    assert method_params(d, "ROIC") == {}
    assert differing_params(a, d, "ROIC") == ("nopat_tax_rate",)
    assert differing_params(d, _roic("a0", 2023, None), "ROIC") == ()


def test_parameter_differs_on_delta() -> None:
    series = build_series([_roic("a0", 2023, "0.22"), _roic("a1", 2024, "0.24")])
    delta = by_id(run_trend(series, ["ROIC"]))["DELTA_ABS:ROIC", "a1"]
    assert delta.status is Status.WARNING
    assert refs(delta) == [
        ("parameter_differs", ("metric:ROIC@a0", "metric:ROIC@a1", "param:nopat_tax_rate"))
    ]


def test_parameter_differs_on_engine_runs() -> None:
    p1 = AnalysisParameters(nopat_tax_rate=D("0.24"))
    p2 = AnalysisParameters(nopat_tax_rate=D("0.27"))
    a = engine_view(2024, params=p1)
    b = engine_view(2025, params=p2)
    assert differing_params(a, b, "ROIC") == ("nopat_tax_rate",)
    assert differing_params(a, b, "ROE") == ()


def test_prior_snapshot() -> None:
    a0 = view("a0", 2023, [], current_snapshot="s0")
    assert prior_snapshot_groups(a0, view("a1", 2024, [], prior_snapshot=None)) == []
    assert prior_snapshot_groups(a0, view("a1", 2024, [], prior_snapshot="s0")) == []
    (group,) = prior_snapshot_groups(a0, view("a1", 2024, [], prior_snapshot="sX"))
    assert group.reason.ref == ("analysis:a1",)


# --- §6 deltas ----------------------------------------------------------------------------
def test_delta_blocked_analysis_dominates() -> None:
    a0 = view(
        "a0", 2023, [mr("ROE", None, reasons=[Reason("validation_failed", "x")])], blocked=True
    )
    a1 = view("a1", 2024, [mr("ROE", "0.1", variants={"average": "closing_only"})])
    values = by_id(run_trend(build_series([a0, a1]), ["ROE"]))
    for result_id in ("DELTA_ABS:ROE", "DELTA_REL:ROE"):
        assert refs(values[result_id, "a1"]) == [("analysis_blocked", ("analysis:a0",))]


def test_delta_variant_and_period_length() -> None:
    a0 = view(
        "a0", 2023, [mr("ROE", "0.1", variants={"average": "closing_only"}), mr("EBITDA", "10")]
    )
    a1 = view(
        "a1",
        2024,
        [mr("ROE", "0.2"), mr("EBITDA", "12")],
        period=(date(2024, 1, 1), date(2024, 6, 30)),
    )
    values = by_id(run_trend(build_series([a0, a1]), ["ROE", "EBITDA"]))
    assert refs(values["DELTA_ABS:ROE", "a1"]) == [
        ("variant_mismatch", ("metric:ROE@a0", "metric:ROE@a1"))
    ]
    assert refs(values["DELTA_ABS:EBITDA", "a1"]) == [
        ("period_length_differs", ("metric:EBITDA@a0", "metric:EBITDA@a1"))
    ]


def test_delta_input_warning_and_not_interpretable() -> None:
    a0 = view(
        "a0",
        2023,
        [mr("ROE", "0.1", reasons=[ANNUALIZED]), mr("PFN_EBITDA", "2")],
        period=(date(2023, 1, 1), date(2023, 12, 31)),
    )
    a1 = view("a1", 2024, [mr("ROE", "0.2"), mr("PFN_EBITDA", "-3", reasons=[NEG])])
    values = by_id(run_trend(build_series([a0, a1]), ["ROE", "PFN_EBITDA"]))
    roe = values["DELTA_ABS:ROE", "a1"]
    assert roe.status is Status.WARNING and roe.value == D("0.1")
    assert [(r.code, r.source) for r in roe.reasons] == [
        ("input_warning", "intelligence"),
        ("annualized", "engine"),
    ]
    pfn = values["DELTA_REL:PFN_EBITDA", "a1"]
    assert refs(pfn) == [("input_not_interpretable", ("metric:PFN_EBITDA@a1",))]


# --- §7 trend -----------------------------------------------------------------------------
def test_trend_with_two_years() -> None:
    series = build_series(
        [view("a0", 2023, [mr("ROE", "0.1")]), view("a1", 2024, [mr("ROE", "0.2")])]
    )
    values = by_id(run_trend(series, ["ROE", "DPO"]))
    slope_value = values["TREND.SLOPE:ROE", "a1"]
    assert slope_value.status is Status.NOT_COMPUTABLE
    assert refs(slope_value) == [("insufficient_history", ("analysis:a1",))]
    assert values["DELTA_ABS:ROE", "a1"].value == D("0.1")
    assert ("TREND.WORSENING_RUN:DPO", "a1") not in values  # no direction for DPO
    assert ("TREND.SLOPE:DPO", "a1") in values


def test_trend_union_of_pair_reasons() -> None:
    a0 = view("a0", 2022, [mr("ROE", "0.1")])
    a1 = view("a1", 2023, [mr("ROE", None, reasons=[npd("il patrimonio netto medio")])])
    a2 = view("a2", 2024, [mr("ROE", "0.3")], prior_snapshot="other")
    values = by_id(run_trend(build_series([a0, a1, a2]), ["ROE"]))
    trend = values["TREND.SLOPE:ROE", "a2"]
    # the reason is shared by both pairs and kept once (§4.4.6); the warning is dropped
    assert [(r.code, r.source, r.ref) for r in trend.reasons] == [
        ("input_not_computable", "intelligence", ("metric:ROE@a1",)),
        ("non_positive_denominator", "engine", ("metric:ROE@a1",)),
    ]
    assert refs(values["TREND.WORSENING_RUN:ROE", "a2"]) == refs(trend)


def test_trend_warnings_only() -> None:
    a0 = view("a0", 2022, [mr("ROE", "0.1")])
    a1 = view("a1", 2023, [mr("ROE", "0.05")], prior_snapshot="x")
    a2 = view("a2", 2024, [mr("ROE", "0.04")], prior_snapshot="y")
    values = by_id(run_trend(build_series([a0, a1, a2]), ["ROE"]))
    run = values["TREND.WORSENING_RUN:ROE", "a2"]
    assert run.value == 2 and run.status is Status.WARNING
    assert refs(run) == [
        ("prior_snapshot_differs", ("analysis:a1",)),
        ("prior_snapshot_differs", ("analysis:a2",)),
    ]


def test_trend_on_engine_series() -> None:
    values = run_trend(build_series(engine_series(2023, 2024, 2025)), ["EBITDA", "REVENUE"])
    rows = by_id(values)
    revenue = rows["TREND.SLOPE:REVENUE", "FORGE-TEST-ALFA-a2025"]
    assert revenue.value == D(25000) and revenue.status is Status.OK
    assert rows["TREND.WORSENING_RUN:REVENUE", "FORGE-TEST-ALFA-a2025"].value == 1


# --- §8 entity comparison -----------------------------------------------------------------
def _member(entity: str, value: str | None, **kwargs: object) -> object:
    metrics = kwargs.pop("metrics", None) or [
        mr("ROE", value, reasons=[] if value else [npd("il patrimonio netto medio")]),
        mr("EBITDA", "100"),
    ]
    return view(f"a_{entity}", 2024, metrics, entity=entity, **kwargs)  # type: ignore[arg-type]


def test_median_function() -> None:
    assert median([D(3), D(1), D(2)]) == D(2)
    assert median([D(4), D(1), D(3), D(2)]) == D("2.5")


def test_comparison_reference_blocked() -> None:
    group = build_group(
        [
            _member("alfa", "0.1"),
            _member("beta", None, blocked=True, metrics=[mr("ROE", None)]),
            _member("gamma", "0.2"),
        ],
        "beta",
    )
    rows = by_id(comparison_values(group, ["ROE"]))
    med = rows["CMP.MEDIAN:ROE", "a_beta"]
    assert med.status is Status.NOT_COMPUTABLE
    assert refs(med) == [("analysis_blocked", ("analysis:a_beta",))]
    diff = rows["CMP.DIFF_REF:ROE@alfa", "a_alfa"]
    assert refs(diff) == [("analysis_blocked", ("analysis:a_beta",))]


def test_comparison_reference_not_computable_is_excluded() -> None:
    group = build_group(
        [_member("alfa", "0.1"), _member("beta", None), _member("gamma", "0.3")], "beta"
    )
    med = by_id(comparison_values(group, ["ROE"]))["CMP.MEDIAN:ROE", "a_beta"]
    assert med.value == D("0.2")
    assert refs(med) == [("members_excluded", ("entity:beta",))]


def test_comparison_insufficient_members_and_variants() -> None:
    group = build_group(
        [
            _member("alfa", None),
            _member("beta", "0.1"),
            _member(
                "gamma",
                None,
                blocked=True,
                metrics=[mr("ROE", None, variants={"average": "closing_only"})],
            ),
            _member("delta", None, metrics=[mr("ROE", None, variants={"average": "closing_only"})]),
        ],
        "beta",
    )
    med = by_id(comparison_values(group, ["ROE"]))["CMP.MEDIAN:ROE", "a_beta"]
    assert med.status is Status.NOT_COMPUTABLE
    # blocked gamma: variants not compared; excluded members alfa and delta are compared
    assert refs(med) == [
        ("variant_mismatch", ("metric:ROE@a_beta", "metric:ROE@a_delta")),
        ("insufficient_members", ()),
    ]


def test_comparison_period_and_parameters() -> None:
    late = (date(2024, 7, 1), date(2025, 6, 30))
    short = (date(2024, 1, 1), date(2024, 6, 30))
    group = build_group(
        [
            _member("alfa", "0.1", period=late),
            _member("beta", "0.2"),
            _member(
                "gamma",
                "0.3",
                metrics=[mr("ROE", "0.3", reasons=[ANNUALIZED]), mr("EBITDA", "50")],
                period=short,
            ),
        ],
        "beta",
    )
    rows = by_id(run_comparison(group, ["ROE", "EBITDA"]))
    alfa = rows["CMP.DIFF_REF:ROE@alfa", "a_alfa"]
    assert alfa.value == D("-0.1") and alfa.status is Status.WARNING
    assert refs(alfa) == [("period_differs", ("entity:alfa", "entity:beta"))]
    gamma = rows["CMP.DIFF_REF:EBITDA@gamma", "a_gamma"]
    assert refs(gamma) == [
        ("period_length_differs", ("metric:EBITDA@a_beta", "metric:EBITDA@a_gamma"))
    ]
    med = rows["CMP.MEDIAN:ROE", "a_beta"]
    assert refs(med) == [
        ("input_warning", ("metric:ROE@a_gamma",)),
        ("annualized", ("metric:ROE@a_gamma",)),
        ("period_differs", ("entity:alfa", "entity:beta", "entity:gamma")),
    ]
    ebitda_median = rows["CMP.MEDIAN:EBITDA", "a_beta"]
    assert refs(ebitda_median) == [
        ("period_length_differs", ("metric:EBITDA@a_beta", "metric:EBITDA@a_gamma"))
    ]
    order = [v.result_id for v in run_comparison(group, ["ROE", "EBITDA"])]
    assert order[:3] == ["CMP.VALUE:ROE@alfa", "CMP.VALUE:ROE@beta", "CMP.VALUE:ROE@gamma"]
    assert order.index("CMP.DIFF_REF:ROE@alfa") < order.index("CMP.MEDIAN:ROE")


def test_comparison_parameter_differs_in_median() -> None:
    group = build_group([_roic_member("alfa", "0.22"), _roic_member("beta", "0.24")], "beta")
    med = by_id(comparison_values(group, ["ROIC"]))["CMP.MEDIAN:ROIC", "a_beta"]
    assert refs(med) == [
        ("parameter_differs", ("metric:ROIC@a_alfa", "metric:ROIC@a_beta", "param:nopat_tax_rate"))
    ]
    assert med.value == D("0.1")


def _roic_member(entity: str, rate: str) -> object:
    v = _roic(f"a_{entity}", 2024, rate)
    return view(f"a_{entity}", 2024, list(v.results.values()), entity=entity)  # type: ignore[attr-defined]


def test_pair_groups_collects_everything() -> None:
    a0 = view("a0", 2023, [mr("ROE", None)], blocked=True)
    a1 = view("a1", 2024, [mr("ROE", None)], blocked=True, prior_snapshot="z")
    codes = [g.code.value for g in pair_groups(a0, a1, ("ROE",))]
    assert codes == [
        "analysis_blocked",
        "analysis_blocked",
        "input_not_computable",
        "input_not_computable",
        "prior_snapshot_differs",
    ]
