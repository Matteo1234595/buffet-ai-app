"""Property tests: CIN identity, cash reconciliation and determinism on random data."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from forge.finance.engine.analysis import analyze
from forge.finance.engine.chart import MAY_BE_NEGATIVE, NODES
from forge.finance.engine.model import AnalysisParameters, Status

from .builders import Y2024, balanced, stmt

LEAVES = sorted(
    code
    for code, node in NODES.items()
    if node.is_leaf and code not in {"SP.P.A.VIII", "SP.P.A.IX"}
)
GROUP_PAYABLES = ("SP.P.D.9", "SP.P.D.10", "SP.P.D.11", "SP.P.D.11bis")
CENTS = 10**11  # up to one billion euro


def amount(code: str) -> st.SearchStrategy[Decimal]:
    low = -CENTS if code in MAY_BE_NEGATIVE else 0
    return st.integers(low, CENTS).map(lambda c: Decimal(c).scaleb(-2))


LEAF_VALUES = st.fixed_dictionaries({code: amount(code) for code in LEAVES})
SETTINGS = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@st.composite
def params_for(draw: st.DrawFn, values: dict) -> AnalysisParameters:
    variant = draw(
        st.sampled_from(
            [
                "pfn_bank_practice",
                "pfn_incl_shareholder_loans",
                "pfn_incl_leases",
                "pfn_incl_intragroup",
            ]
        )
    )
    group = sum(values[f"{c}.{s}"] for c in GROUP_PAYABLES for s in ("E", "O"))
    share = draw(st.integers(0, 100))
    return AnalysisParameters(
        pfn_variant=variant,
        c3_readily_liquid=draw(st.booleans()),
        lease_debt=draw(amount("lease")),
        intragroup_financial_debt=(group * share / 100).quantize(Decimal("0.01"), "ROUND_DOWN"),
    )


@SETTINGS
@given(LEAF_VALUES, st.data())
def test_cin_equals_equity_plus_pfn(leaves: dict, data: st.DataObject) -> None:
    values = balanced(leaves)
    params = data.draw(params_for(values))
    a = analyze(stmt(values), None, params)
    assert not a.validation.blocking
    cin, equity, pfn = (a.results[m] for m in ("CIN", "EQUITY", "PFN"))
    assert cin.status is equity.status is pfn.status is Status.OK
    assert cin.value == equity.value + pfn.value


@SETTINGS
@given(LEAF_VALUES, LEAF_VALUES, st.data())
def test_cash_reconciliation_is_zero(current: dict, prior: dict, data: st.DataObject) -> None:
    cur_values, prior_values = balanced(current), balanced(prior)
    params = data.draw(params_for(cur_values))
    a = analyze(stmt(cur_values), stmt(prior_values, period=Y2024), params)
    assert not a.validation.blocking
    diff = a.results["CF_CASH_RECONCILIATION_DIFF"]
    assert diff.status is Status.OK
    assert diff.value == 0
    net = a.results["CF_NET_CHANGE"].value
    assert net == cur_values["SP.C.IV.1"] + cur_values["SP.C.IV.2"] + cur_values["SP.C.IV.3"] - (
        prior_values["SP.C.IV.1"] + prior_values["SP.C.IV.2"] + prior_values["SP.C.IV.3"]
    )


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(LEAF_VALUES, LEAF_VALUES, st.data())
def test_deterministic(current: dict, prior: dict, data: st.DataObject) -> None:
    cur_values = balanced(current)
    params = data.draw(params_for(cur_values))
    cur, pri = stmt(cur_values), stmt(balanced(prior), period=Y2024)
    first = analyze(cur, pri, params)
    assert first == analyze(cur, pri, params)
    for result in first.results.values():
        assert result.value is None or isinstance(result.value, Decimal)
