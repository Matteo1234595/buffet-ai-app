"""Decompositions (RULES §9) and Shapley attribution (§10): edge cases and invariants."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from forge.finance.engine.analysis import analyze
from forge.finance.engine.model import AnalysisParameters, EbitdaAdjustment, Status
from forge.finance.intelligence.decomposition import (
    bridge_values,
    dupont3,
    dupont5,
    factor_values,
    roi2,
    volmargin_values,
)
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.output import IntelligenceValue
from forge.finance.intelligence.request import Decomposition, build_series
from forge.finance.intelligence.run import run_decomposition
from forge.finance.intelligence.shapley import shapley, shapley_values
from forge.finance.intelligence.view import AnalysisView
from tests.finance.intelligence.helpers import (
    ANNUALIZED,
    E09A,
    D,
    dupont_metrics,
    e09a_views,
    e09c_views,
    engine_series,
    engine_view,
    mr,
    npd,
    statement,
    view,
)

POS = {"a_2023": 0, "a_2024": 1}


def by_id(values: tuple[IntelligenceValue, ...] | list[IntelligenceValue]) -> dict:
    return {(v.result_id, v.analysis_id): v for v in values}


def refs(value: IntelligenceValue) -> list[tuple[str, tuple[str, ...]]]:
    return [(r.code, r.ref) for r in value.reasons]


def _replace(metrics: list, *new: object) -> list:
    ids = {m.metric_id for m in new}  # type: ignore[attr-defined]
    return [m for m in metrics if m.metric_id not in ids] + list(new)


def test_dupont5_zero_denominators() -> None:
    metrics = _replace(dupont_metrics(E09A[2023]), mr("PRE_TAX_INCOME", "0.00"), mr("EBIT", "0"))
    factor_set = dupont5(view("a_2023", 2023, metrics))
    assert not factor_set.computable
    rows = factor_values(factor_set, POS)
    assert len(rows) == 6
    for row in rows:
        assert row.status is Status.NOT_COMPUTABLE
        assert refs(row) == [
            ("zero_denominator", ("metric:PRE_TAX_INCOME@a_2023",)),
            ("zero_denominator", ("metric:EBIT@a_2023",)),
        ]
    assert dupont3(view("a_2023", 2023, metrics)).computable


def test_dupont5_missing_inputs_in_declared_order() -> None:
    metrics = _replace(
        dupont_metrics(E09A[2023]),
        mr("EBIT_MARGIN", None, reasons=[npd("i ricavi")]),
        mr("PRE_TAX_INCOME", None, reasons=[npd("x")]),
        mr("ROA", None, reasons=[npd("il totale attivo medio")]),
    )
    rows = factor_values(dupont5(view("a_2023", 2023, metrics)), POS)
    assert [c for c, _ in refs(rows[0]) if c != "non_positive_denominator"] == [
        "input_not_computable"
    ] * 3
    assert [r for _, (r,) in refs(rows[0])][::2] == [
        "metric:ROA@a_2023",
        "metric:PRE_TAX_INCOME@a_2023",
        "metric:EBIT_MARGIN@a_2023",
    ]


def test_dupont_blocked_analysis() -> None:
    v = view("a_2023", 2023, [], blocked=True)
    for row in factor_values(dupont3(v), POS):
        assert refs(row) == [("analysis_blocked", ("analysis:a_2023",))]


def test_dupont_annualization_mismatch_is_a_violation() -> None:
    metrics = dupont_metrics(E09A[2023])
    roe = next(m for m in metrics if m.metric_id == "ROE")
    bad = _replace(metrics, replace(roe, reasons=(ANNUALIZED,), status=Status.WARNING))
    with pytest.raises(InvariantViolation):
        dupont3(view("a_2023", 2023, bad))


def test_dupont_identity_violation() -> None:
    metrics = _replace(
        dupont_metrics(E09A[2023]),
        mr(
            "ROE",
            "0.21",
            variants={"average": "avg_two_point"},
            inputs=[(i.ref, i.period, i.value) for i in dupont_metrics(E09A[2023])[0].inputs],
        ),
    )
    with pytest.raises(InvariantViolation):
        dupont3(view("a_2023", 2023, metrics))
    with pytest.raises(InvariantViolation):
        dupont5(view("a_2023", 2023, metrics))


def test_roi2_on_engine_runs_including_short_period() -> None:
    values = by_id(run_decomposition(build_series(engine_series(2024, 2025)), [Decomposition.ROI2]))
    assert all(v.status is Status.OK for v in values.values()), [
        (k, refs(v)) for k, v in values.items() if v.status is not Status.OK
    ]
    short = engine_view(2024)
    # a six-month period: ROI and ASSET_TURNOVER are annualized by the engine
    current = replace(statement(2024), period_start=date(2024, 7, 1))
    analysis = analyze(current, None, AnalysisParameters())
    half = AnalysisView.from_analysis(
        analysis,
        analysis_id="h",
        entity_id="e",
        current_snapshot_id="s",
        prior_snapshot_id=None,
        period_start=current.period_start,
        period_end=current.period_end,
    )
    rows = {v.result_id: v for v in factor_values(roi2(half), {"h": 0})}
    assert rows["ROI2.ROS"].status is Status.OK
    assert [r.code for r in rows["ROI2.CIN_TURNOVER"].reasons] == ["input_warning", "annualized"]
    assert [r.code for r in rows["ROI2.CHECK"].reasons] == ["input_warning", "annualized"]
    assert short.blocked is False


def test_roi2_missing_inputs() -> None:
    rows = factor_values(roi2(view("a_2023", 2023, [mr("ROS", "0.1")])), POS)
    assert [r for c, (r,) in refs(rows[0]) if c == "input_not_computable"] == [
        "metric:ROI@a_2023",
        "metric:ASSET_TURNOVER@a_2023",
    ]


def test_full_decomposition_on_engine_series() -> None:
    views = engine_series(2023, 2024, 2025)
    values = run_decomposition(build_series(views), list(Decomposition))
    assert values and all(v.status is Status.OK for v in values), [
        (v.result_id, refs(v)) for v in values if v.status is not Status.OK
    ]
    residual = [v for v in values if v.result_id == "BRIDGE.RESIDUAL"]
    assert len(residual) == 2 and all(v.value == 0 for v in residual)
    families = [v.result_id.split(".")[0].split(":")[0] for v in values]
    assert families == sorted(
        families, key=["DUPONT3", "DUPONT5", "ROI2", "BRIDGE", "VOLMARGIN", "SHAPLEY"].index
    )


def test_bridge_adjusted_and_core_on_engine() -> None:
    for params in (
        AnalysisParameters(ebitda_variant="ebitda_core"),
        AnalysisParameters(
            ebitda_variant="ebitda_adjusted",
            ebitda_adjustments=(EbitdaAdjustment("FORGE-TEST", D("1234.50"), "test"),),
        ),
    ):
        before, after = engine_series(2024, 2025, params=params)
        rows = {
            v.result_id: v
            for v in bridge_values(before, after, {before.analysis_id: 0, after.analysis_id: 1})
        }
        assert rows["BRIDGE.RESIDUAL"].value == 0
        assert ("BRIDGE:ADJUSTMENTS" in rows) == (params.ebitda_variant == "ebitda_adjusted")
        assert ("BRIDGE:CE.A.5" in rows) == (params.ebitda_variant != "ebitda_core")


def test_bridge_adjusted_synthetic() -> None:
    rows = {v.result_id: v for v in bridge_values(*e09c_views("ebitda_adjusted"), POS)}
    assert rows["BRIDGE:ADJUSTMENTS"].value == D("1200.00")
    assert rows["BRIDGE.RESIDUAL"].value == 0


def test_bridge_variant_mismatch_and_missing_ebitda() -> None:
    before, _ = e09c_views()
    _, after = e09c_views("ebitda_core")
    rows = bridge_values(before, after, POS)
    assert [v.result_id for v in rows][-1] == "BRIDGE.RESIDUAL"
    assert "BRIDGE:CE.A.5" not in {v.result_id for v in rows}  # rows follow a_t (core)
    for row in rows:
        assert refs(row) == [("variant_mismatch", ("metric:EBITDA@a_2023", "metric:EBITDA@a_2024"))]
    gone = replace(
        after,
        results={
            **after.results,
            "EBITDA": mr(
                "EBITDA", None, variants={"ebitda": "ebitda_reported"}, reasons=[npd("x")]
            ),
        },
    )
    rows = bridge_values(before, gone, POS)
    assert all(r.status is Status.NOT_COMPUTABLE for r in rows)
    assert refs(rows[0])[0] == ("input_not_computable", ("metric:EBITDA@a_2024",))


def test_bridge_period_length() -> None:
    before, after = e09c_views()
    short = replace(after, period_start=date(2024, 7, 1))
    rows = bridge_values(before, short, POS)
    assert refs(rows[0]) == [
        ("period_length_differs", ("metric:EBITDA@a_2023", "metric:EBITDA@a_2024"))
    ]
    # RULES §21 C-05: one reason per declared flow input (EBITDA, REVENUE), in §4.4.5 order.
    for row in volmargin_values(before, short, POS):
        assert row.status is Status.NOT_COMPUTABLE
        assert refs(row) == [
            ("period_length_differs", ("metric:EBITDA@a_2023", "metric:EBITDA@a_2024")),
            ("period_length_differs", ("metric:REVENUE@a_2023", "metric:REVENUE@a_2024")),
        ]


def test_volmargin_checks_every_declared_input() -> None:
    """RULES §21 C-05: variant_mismatch on EBITDA and EBITDA_MARGIN (both keyed ``ebitda``)."""
    before, _ = e09c_views()
    _, after = e09c_views("ebitda_core")
    for row in volmargin_values(before, after, POS):
        assert row.status is Status.NOT_COMPUTABLE
        assert refs(row) == [
            ("variant_mismatch", ("metric:EBITDA@a_2023", "metric:EBITDA@a_2024")),
            (
                "variant_mismatch",
                ("metric:EBITDA_MARGIN@a_2023", "metric:EBITDA_MARGIN@a_2024"),
            ),
        ]


def test_bridge_residual_must_be_zero() -> None:
    before, after = e09c_views()
    ebitda = after.metric("EBITDA")
    wrong = replace(ebitda, value=ebitda.value + D("0.01"))  # type: ignore[operator]
    with pytest.raises(InvariantViolation):
        bridge_values(before, replace(after, results={**after.results, "EBITDA": wrong}), POS)


def test_volmargin_missing_input_and_tolerance() -> None:
    before, after = e09c_views()
    gone = replace(
        after,
        results={**after.results, "EBITDA_MARGIN": mr("EBITDA_MARGIN", None, reasons=[npd("x")])},
    )
    rows = volmargin_values(before, gone, POS)
    assert [v.status for v in rows] == [Status.NOT_COMPUTABLE] * 3
    assert refs(rows[0])[0] == ("input_not_computable", ("metric:EBITDA_MARGIN@a_2024",))
    off = replace(after, results={**after.results, "EBITDA_MARGIN": mr("EBITDA_MARGIN", "0.13")})
    with pytest.raises(InvariantViolation):
        volmargin_values(before, off, POS)


def test_decomposition_single_year_has_no_pairs() -> None:
    values = run_decomposition(build_series(e09a_views()[:1]), list(Decomposition))
    ids = {v.result_id for v in values}
    assert not any(i.startswith(("SHAPLEY", "BRIDGE", "VOLMARGIN")) for i in ids)
    assert "DUPONT3.NM" in ids


def test_shapley_variant_mismatch() -> None:
    a23, a24 = e09a_views()
    roa = a24.metric("ROA")
    a24 = replace(
        a24,
        results={
            **a24.results,
            "ROA": replace(
                roa,
                variants={"average": "closing_only"},
                inputs=(roa.inputs[0], roa.inputs[1], roa.inputs[3]),
                value=D("150000.00") / D("1100000.00"),
            ),
        },
    )
    rows = shapley_values(dupont3(a23), dupont3(a24), POS)
    for row in rows:
        assert row.status is Status.NOT_COMPUTABLE
        assert refs(row) == [("variant_mismatch", ("metric:ROA@a_2023", "metric:ROA@a_2024"))]


def test_shapley_residual_violation() -> None:
    a23, a24 = e09a_views()
    before = dupont3(a23)
    shifted = replace(before, values={**before.values, "NM": D("0.09")})
    with pytest.raises(InvariantViolation):
        shapley_values(shifted, dupont3(a24), POS)


def test_shapley_argument_checks() -> None:
    with pytest.raises(ValueError):
        shapley((), ())
    with pytest.raises(ValueError):
        shapley((D(1),), (D(1), D(2)))
