"""Property-based tests (FI-04, FI-05): Shapley additivity, symmetry and dummy factor; exact
zero residual of the EBITDA bridge; identities of the decompositions; determinism; ordering of
reasons independent of the collection order."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from forge.finance.intelligence._arith import context
from forge.finance.intelligence.decomposition import bridge_values
from forge.finance.intelligence.output import results_hash
from forge.finance.intelligence.reasons import (
    OrderingContext,
    ReasonCode,
    finalize,
    reason,
)
from forge.finance.intelligence.request import Decomposition, build_series
from forge.finance.intelligence.run import run_decomposition, run_trend
from forge.finance.intelligence.shapley import coalition_value, shapley
from tests.finance.intelligence.helpers import (
    D,
    averaged,
    ebitda_metrics,
    mr,
    view,
)

LIMIT = Decimal("1E-20")

factor = st.decimals(
    min_value=Decimal(-10), max_value=Decimal(10), places=4, allow_nan=False, allow_infinity=False
)


@st.composite
def factor_pairs(draw: st.DrawFn) -> tuple[list[Decimal], list[Decimal]]:
    n = draw(st.integers(min_value=1, max_value=5))
    x0 = draw(st.lists(factor, min_size=n, max_size=n))
    x1 = draw(st.lists(factor, min_size=n, max_size=n))
    return x0, x1


@given(factor_pairs())
def test_shapley_additivity(pair: tuple[list[Decimal], list[Decimal]]) -> None:
    x0, x1 = pair
    with context():
        phis = shapley(x0, x1)
        total = Decimal(0)
        for phi in phis:
            total += phi
        target = coalition_value(x1, x1, 0) - coalition_value(x0, x0, 0)
        assert abs(target - total) <= LIMIT


@given(factor_pairs(), st.randoms(use_true_random=False))
def test_shapley_symmetry(pair: tuple[list[Decimal], list[Decimal]], rnd: object) -> None:
    x0, x1 = pair
    order = list(range(len(x0)))
    rnd.shuffle(order)  # type: ignore[attr-defined]
    with context():
        phis = shapley(x0, x1)
        permuted = shapley([x0[i] for i in order], [x1[i] for i in order])
    for position, i in enumerate(order):
        assert abs(permuted[position] - phis[i]) <= LIMIT


@given(factor_pairs(), st.data())
def test_shapley_dummy_factor(
    pair: tuple[list[Decimal], list[Decimal]], data: st.DataObject
) -> None:
    x0, x1 = pair
    i = data.draw(st.integers(min_value=0, max_value=len(x0) - 1))
    x1[i] = x0[i]
    with context():
        assert shapley(x0, x1)[i] == 0


amount = st.decimals(
    min_value=Decimal("-1E14"),
    max_value=Decimal("1E14"),
    places=2,
    allow_nan=False,
    allow_infinity=False,
)
ITEMS = (
    "CE.A.1",
    "CE.A.2",
    "CE.A.3",
    "CE.A.4",
    "CE.A.5",
    "CE.B.6",
    "CE.B.7",
    "CE.B.8",
    "CE.B.9",
    "CE.B.11",
    "CE.B.14",
)
item_values = st.fixed_dictionaries(dict.fromkeys(ITEMS, amount)).filter(lambda x: x["CE.A.1"] > 0)


@given(
    item_values,
    item_values,
    st.sampled_from(["ebitda_reported", "ebitda_core", "ebitda_adjusted"]),
    st.lists(amount, min_size=1, max_size=3),
    st.lists(amount, min_size=1, max_size=3),
)
@settings(max_examples=60)
def test_bridge_residual_is_exactly_zero(
    before: dict, after: dict, variant: str, adj0: list, adj1: list
) -> None:
    a0 = view(
        "a0", 2023, ebitda_metrics(before, variant, adj0 if variant == "ebitda_adjusted" else ())
    )
    a1 = view(
        "a1", 2024, ebitda_metrics(after, variant, adj1 if variant == "ebitda_adjusted" else ())
    )
    rows = bridge_values(a0, a1, {"a0": 0, "a1": 1})
    residual = rows[-1]
    assert residual.result_id == "BRIDGE.RESIDUAL" and residual.value == 0
    total = sum((r.value for r in rows[:-1] if r.value is not None), D(0))
    delta = a1.required("EBITDA") - a0.required("EBITDA")
    assert total == delta


positive = st.decimals(min_value=Decimal("1000.00"), max_value=Decimal("1E12"), places=2)
signed = st.decimals(min_value=Decimal("-1E11"), max_value=Decimal("1E11"), places=2).filter(
    lambda x: x != 0
)


@st.composite
def dupont_year(draw: st.DrawFn) -> list:
    ni, ebt, ebit = draw(signed), draw(signed), draw(signed)
    rev = draw(positive)
    ta = (draw(positive), draw(positive))
    eq = (draw(positive), draw(positive))
    with context():
        roe = ni / ((eq[0] + eq[1]) / 2)
        roa = ebit / ((ta[0] + ta[1]) / 2)
        nm, em = ni / rev, ebit / rev
    return [
        averaged("ROE", roe, ni, eq[1], eq[0]),
        averaged("ROA", roa, ebit, ta[1], ta[0]),
        mr("NET_MARGIN", nm),
        mr("EBIT_MARGIN", em),
        mr("REVENUE", rev),
        mr("NET_INCOME", ni),
        mr("PRE_TAX_INCOME", ebt),
        mr("EBIT", ebit),
        mr("EQUITY", eq[1]),
        mr("TOTAL_ASSETS", ta[1]),
    ]


@given(dupont_year(), dupont_year())
@settings(max_examples=60)
def test_dupont_identities_and_shapley_bound(m0: list, m1: list) -> None:
    series = build_series([view("a0", 2023, m0), view("a1", 2024, m1)])
    values = run_decomposition(series, [Decomposition.DUPONT3, Decomposition.DUPONT5])
    # no InvariantViolation: every CHECK and every Shapley residual is within its bound
    assert all(v.value is not None for v in values)
    assert len(values) == 2 * (4 + 6) + 4 + 6


roe_value = st.decimals(min_value=Decimal("-1"), max_value=Decimal("1"), places=6)


@given(st.lists(roe_value, min_size=2, max_size=6), st.booleans())
@settings(max_examples=40)
def test_trend_determinism(values: list[Decimal], swap_metrics: bool) -> None:
    def build() -> list:
        return [
            view(
                f"a{i}",
                2015 + i,
                [mr("ROE", v), mr("EBIT_MARGIN", v)],
                prior_snapshot=None if i % 2 else f"x{i}",
            )
            for i, v in enumerate(values)
        ]

    metrics = ["ROE", "EBIT_MARGIN"]
    first = run_trend(build_series(build()), metrics)
    second = run_trend(build_series(list(reversed(build()))), metrics)
    assert first == second
    assert results_hash(first) == results_hash(second)
    other = run_trend(build_series(build()), list(reversed(metrics)) if swap_metrics else metrics)
    assert {(v.result_id, v.analysis_id): v for v in other} == {
        (v.result_id, v.analysis_id): v for v in first
    }


POOL = [
    reason(ReasonCode.ANALYSIS_BLOCKED, ["analysis:a1"]),
    reason(ReasonCode.VARIANT_MISMATCH, ["metric:ROE@a0", "metric:ROE@a1"]),
    reason(ReasonCode.INPUT_NOT_COMPUTABLE, ["metric:ROE@a1"]),
    reason(ReasonCode.INPUT_NOT_COMPUTABLE, ["metric:ROA@a0"]),
    reason(ReasonCode.INPUT_NOT_COMPUTABLE, ["metric:ROE@a0"]),
    reason(ReasonCode.ZERO_DENOMINATOR, ["metric:EBIT@a0"]),
    reason(ReasonCode.PARAMETER_DIFFERS, ["metric:ROE@a0", "metric:ROE@a1", "param:vat_rate"]),
    reason(ReasonCode.PRIOR_SNAPSHOT_DIFFERS, ["analysis:a1"]),
    reason(ReasonCode.INPUT_WARNING, ["metric:ROA@a1"]),
    reason(ReasonCode.SIGN_NOT_INTERPRETABLE, ["metric:EBIT@a1"]),
    reason(ReasonCode.SIGN_NOT_INTERPRETABLE, ["metric:EBIT@a0"]),
]
CTX = OrderingContext(("ROE", "ROA", "EBIT"), {"a0": 0, "a1": 1})


@given(st.lists(st.sampled_from(POOL), min_size=1, max_size=15), st.randoms(use_true_random=False))
def test_reason_order_is_independent_of_collection_order(groups: list, rnd: object) -> None:
    shuffled = list(groups)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]
    assert finalize(groups, CTX) == finalize(shuffled, CTX)
