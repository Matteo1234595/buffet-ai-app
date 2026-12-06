"""Property tests: identities, cash reconciliation, determinism and robustness (spec §1.11).

Statement values span the whole contract domain: a dense layer of ordinary amounts plus a
few extreme leaves up to 1e17 EUR (2 decimals), chosen so that every provided value, the
equity plug included, stays within ``|v| < 10^18``. Parameters span ``|rate| <= 10``.
Within these bounds the engine must never raise (no decimal ``Overflow`` or
``InvalidOperation``) and the identities of spec §6 and §7 must hold exactly.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from forge.finance.engine.analysis import analyze
from forge.finance.engine.chart import MAY_BE_NEGATIVE, NODES
from forge.finance.engine.model import (
    Analysis,
    AnalysisParameters,
    CapmInputs,
    DebtService,
    EbitdaAdjustment,
    Status,
)
from forge.finance.engine.registry import REGISTRY

from .builders import Y2024, balanced, stmt

LEAVES = sorted(
    code
    for code, node in NODES.items()
    if node.is_leaf and code not in {"SP.P.A.VIII", "SP.P.A.IX"}
)
GROUP_PAYABLES = ("SP.P.D.9", "SP.P.D.10", "SP.P.D.11", "SP.P.D.11bis")
CASH_LEAVES = ("SP.C.IV.1", "SP.C.IV.2", "SP.C.IV.3")
ORDINARY_CENTS = 10**11  # one billion euro
EXTREME_CENTS = 10**19  # 1e17 euro
MAX_EXTREME_LEAVES = 8  # 8 * 1e17 + ordinary layer < 1e18: the equity plug stays in bounds

D = Decimal


def cents(limit: int, negative: bool) -> st.SearchStrategy[Decimal]:
    return st.integers(-limit if negative else 0, limit).map(lambda c: D(c).scaleb(-2))


def amount(code: str, limit: int = ORDINARY_CENTS) -> st.SearchStrategy[Decimal]:
    return cents(limit, code in MAY_BE_NEGATIVE)


ORDINARY = st.fixed_dictionaries({code: amount(code) for code in LEAVES})
EXTREME = st.lists(
    st.sampled_from(LEAVES).flatmap(lambda c: st.tuples(st.just(c), amount(c, EXTREME_CENTS))),
    max_size=MAX_EXTREME_LEAVES,
).map(dict)


@st.composite
def leaf_values(draw: st.DrawFn) -> dict[str, Decimal]:
    return {**draw(ORDINARY), **draw(EXTREME)}


RATES = st.one_of(
    st.decimals(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False, places=6),
    st.sampled_from(
        [D(0), D("-0"), D(1), D(10), D(-10), D("1E-999999"), D("0E+999999"), D("9.99")]
    ),
)
UNIT_RATES = st.decimals(min_value=0, max_value=1, allow_nan=False, allow_infinity=False)
MONEY = cents(EXTREME_CENTS, negative=True)
SETTINGS = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def group_total(values: dict[str, Decimal]) -> Decimal:
    return sum((values[f"{c}.{s}"] for c in GROUP_PAYABLES for s in ("E", "O")), D(0))


@st.composite
def params_for(
    draw: st.DrawFn, values: dict[str, Decimal], prior: dict[str, Decimal] | None = None
) -> AnalysisParameters:
    """PFN/C3 variants with valid amounts (so that every identity is checkable)."""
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

    def share_of(group: Decimal) -> Decimal:
        share = draw(st.integers(0, 100))
        return (group * share / 100).quantize(D("0.01"), "ROUND_DOWN")

    return AnalysisParameters(
        pfn_variant=variant,
        c3_readily_liquid=draw(st.booleans()),
        lease_debt=draw(amount("lease", EXTREME_CENTS)),
        intragroup_financial_debt=share_of(group_total(values)),
        prior_lease_debt=draw(amount("lease", EXTREME_CENTS)),
        prior_intragroup_financial_debt=None if prior is None else share_of(group_total(prior)),
    )


@st.composite
def any_params(draw: st.DrawFn, values: dict[str, Decimal]) -> AnalysisParameters:
    """Every parameter over the whole contract domain, valid or not for the formulas."""
    base = draw(params_for(values))
    optional_rate = st.none() | RATES
    capm = draw(st.none() | st.builds(CapmInputs, RATES, RATES, RATES, RATES))
    adjustments = draw(
        st.lists(st.builds(EbitdaAdjustment, st.just("FORGE-TEST"), MONEY, st.just("")), max_size=3)
    )
    return AnalysisParameters(
        pfn_variant=base.pfn_variant,
        c3_readily_liquid=base.c3_readily_liquid,
        lease_debt=draw(st.none() | MONEY),
        intragroup_financial_debt=draw(st.none() | MONEY | st.just(base.intragroup_financial_debt)),
        prior_lease_debt=draw(st.none() | MONEY),
        prior_intragroup_financial_debt=draw(st.none() | MONEY),
        ebitda_variant=draw(st.sampled_from(["ebitda_reported", "ebitda_core", "ebitda_adjusted"])),
        ebitda_adjustments=tuple(adjustments),
        vat_rate=draw(st.none() | UNIT_RATES | RATES),
        nopat_tax_rate=draw(st.none() | UNIT_RATES | RATES),
        cost_of_equity=draw(optional_rate),
        capm=capm,
        cost_of_debt=draw(optional_rate),
        wacc_tax_rate=draw(st.none() | UNIT_RATES | RATES),
        target_debt_weight=draw(st.none() | UNIT_RATES | RATES),
        dscr_variant=draw(
            st.sampled_from(["dscr_historical", "dscr_bank_simplified", "dscr_forward_12m_budget"])
        ),
        debt_service=draw(st.none() | st.builds(DebtService, MONEY, MONEY)),
        maintenance_capex=draw(st.none() | MONEY),
    )


@st.composite
def periods(draw: st.DrawFn) -> tuple[tuple[date, date], tuple[date, date]]:
    """Contiguous current and prior periods of 1 to 800 days (short and long years)."""
    start = date(2025, 1, 1)
    end = start + timedelta(days=draw(st.integers(1, 800)) - 1)
    prior_end = start - timedelta(days=1)
    prior_start = prior_end - timedelta(days=draw(st.integers(1, 800)) - 1)
    return (start, end), (prior_start, prior_end)


def cash(values: dict[str, Decimal]) -> Decimal:
    return sum((values[c] for c in CASH_LEAVES), D(0))


def assert_well_formed(a: Analysis) -> None:
    assert list(a.results) == list(REGISTRY)
    for result in a.results.values():
        if result.status is Status.NOT_COMPUTABLE:
            assert result.value is None
            assert result.reasons
        else:
            assert isinstance(result.value, Decimal)
            assert result.value.is_finite()
            assert not result.value.is_signed() or result.value != 0


def assert_identities(a: Analysis, cur: dict[str, Decimal], pri: dict[str, Decimal]) -> None:
    cin, equity, quasi, pfn = (a.results[m] for m in ("CIN", "EQUITY", "QUASI_EQUITY", "PFN"))
    assert cin.status is equity.status is quasi.status is pfn.status is Status.OK
    assert cin.value == equity.value + quasi.value + pfn.value
    diff = a.results["CF_CASH_RECONCILIATION_DIFF"]
    assert diff.status is Status.OK
    assert diff.value == 0
    assert a.results["CF_NET_CHANGE"].value == cash(cur) - cash(pri)


@SETTINGS
@given(leaf_values(), st.data())
def test_cin_equals_equity_plus_quasi_equity_plus_pfn(leaves: dict, data: st.DataObject) -> None:
    values = balanced(leaves)
    params = data.draw(params_for(values))
    a = analyze(stmt(values), None, params)
    assert not a.validation.blocking
    cin, equity, quasi, pfn = (a.results[m] for m in ("CIN", "EQUITY", "QUASI_EQUITY", "PFN"))
    assert cin.status is equity.status is quasi.status is pfn.status is Status.OK
    assert cin.value == equity.value + quasi.value + pfn.value


@SETTINGS
@given(leaf_values(), leaf_values(), st.data())
def test_identities_with_prior_period(current: dict, prior: dict, data: st.DataObject) -> None:
    cur_values, prior_values = balanced(current), balanced(prior)
    params = data.draw(params_for(cur_values, prior_values))
    a = analyze(stmt(cur_values), stmt(prior_values, period=Y2024), params)
    assert not a.validation.blocking
    assert_identities(a, cur_values, prior_values)
    # prior_* parameters are provided: the prior CIN, hence its average, is computable
    assert "missing_prior_value" not in {r.code for r in a.results["ROI"].reasons}


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(leaf_values(), leaf_values(), periods(), st.data())
def test_no_arithmetic_error_within_contract_bounds(
    current: dict, prior: dict, span: tuple, data: st.DataObject
) -> None:
    cur_values, prior_values = balanced(current), balanced(prior)
    params = data.draw(any_params(cur_values))
    cur = stmt(cur_values, period=span[0])
    pri = stmt(prior_values, period=span[1])
    a = analyze(cur, pri, params)  # must not raise: Overflow, InvalidOperation, invariants
    assert not a.validation.blocking
    assert_well_formed(a)
    diff = a.results["CF_CASH_RECONCILIATION_DIFF"]
    assert diff.status is Status.OK
    assert diff.value == 0
    single = analyze(cur, None, params)
    assert_well_formed(single)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(leaf_values(), leaf_values(), st.data())
def test_deterministic(current: dict, prior: dict, data: st.DataObject) -> None:
    cur_values = balanced(current)
    params = data.draw(any_params(cur_values))
    cur, pri = stmt(cur_values), stmt(balanced(prior), period=Y2024)
    first = analyze(cur, pri, params)
    assert first == analyze(cur, pri, params)
    for result in first.results.values():
        assert result.value is None or isinstance(result.value, Decimal)


def test_boundary_values_and_representations() -> None:
    """Largest amounts, zero with extreme exponents and negative zero (spec §1.11)."""
    top = D("999999999999999999.99")
    cases = [
        {"SP.B.II.1": top},
        {"SP.C.IV.1": top, "CE.A.1": D("0.01")},
        {"SP.P.D.4.E": top, "SP.C.III.6": D("0.01")},
        {"CE.A.1": D("0E+999999"), "SP.D": D("0E-999999"), "SP.C.IV.1": D("-0.00")},
        {"CE.B.7": top, "CE.A.1": D("0.01"), "SP.C.IV.1": D("0.01")},
    ]
    capm = CapmInputs(D(10), D(10), D(10), D(-10))
    prior = stmt(balanced({"SP.C.IV.1": D("0.01")}), period=Y2024)
    for values in cases:
        current = stmt(balanced(values))
        for dscr_variant in ("dscr_historical", "dscr_bank_simplified"):
            params = AnalysisParameters(
                vat_rate=D("1E-999999"),
                nopat_tax_rate=D(0),
                capm=capm,
                cost_of_debt=D(10),
                wacc_tax_rate=D("0E+999999"),
                dscr_variant=dscr_variant,
                debt_service=DebtService(D("0.01"), D(0)),
                maintenance_capex=-top,
                ebitda_variant="ebitda_adjusted",
                ebitda_adjustments=(EbitdaAdjustment("FORGE-TEST", -top, ""),),
            )
            for pair in ((current, None), (current, prior)):
                a = analyze(pair[0], pair[1], params)
                assert not a.validation.blocking
                assert_well_formed(a)
