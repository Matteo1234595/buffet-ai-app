"""Independent reference implementation of ``docs/FORMULAS_fs-1.1.0.md`` for the golden tests.

Written only from the normative specification and the two contract modules
``forge.finance.engine.chart`` and ``forge.finance.engine.model``; it shares no code with the
engine (CLAUDE.md section 3). Arithmetic is exact (``fractions.Fraction``): nothing is ever
rounded here, so any difference with the engine above 1e-9 is a real discrepancy.

Section numbers in comments refer to the specification. Interpretations of ambiguous
points are listed in ``README.md`` ("Ambiguita della specifica") and marked ``[A-nn]`` below;
``README.md`` also lists which of them fs-1.1.0 resolved (section "fs-1.1.0 changes").
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Any, Literal, cast

from forge.finance.engine.chart import MAY_BE_NEGATIVE, NODES, SCHEMA_LINES, Schema
from forge.finance.engine.model import (
    AnalysisParameters,
    CapmInputs,
    DebtService,
    EbitdaAdjustment,
    Statement,
)

# Spec section 10: every id is always present in the results.
# fmt: off
ALL_IDS: tuple[str, ...] = (
    "REVENUE", "PRODUCTION_VALUE_OPERATING", "EXTERNAL_COSTS", "VALUE_ADDED", "EBITDA", "EBIT",
    "INTEREST_EXPENSE", "PRE_TAX_INCOME", "NET_INCOME", "D_AND_A", "NOPAT", "TOTAL_ASSETS",
    "LIQ_IMMEDIATE", "LIQ_DEFERRED", "INVENTORIES", "CURRENT_ASSETS", "NET_FIXED_ASSETS",
    "CURRENT_LIABILITIES", "NONCURRENT_LIABILITIES", "EQUITY", "CCN", "CASH", "CURRENT_FIN_ASSETS",
    "FIN_DEBT", "PFN", "QUASI_EQUITY", "TRADE_RECEIVABLES", "TRADE_PAYABLES", "OPERATING_PAYABLES",
    "CCNO", "CIN",
    "CF_OPERATING", "CF_INVESTING", "CF_FINANCING", "CF_NET_CHANGE", "CF_CASH_RECONCILIATION_DIFF",
    "ROE", "ROI", "ROA", "ROIC", "ROS", "EBITDA_MARGIN", "EBIT_MARGIN", "NET_MARGIN",
    "ASSET_TURNOVER", "CASH_CONVERSION", "CURRENT_RATIO", "QUICK_RATIO", "CASH_RATIO", "DSO",
    "DPO", "DIO", "CASH_CONVERSION_CYCLE", "CASH_RUNWAY", "LEVERAGE", "DEBT_EQUITY", "DEBT_ASSETS",
    "EQUITY_RATIO", "PFN_EBITDA", "PFN_EQUITY", "ICR", "EBITDA_INTEREST_COVER",
    "FIXED_ASSET_COVERAGE", "DSCR", "WORKING_CAPITAL_TURNOVER", "VALUE_ADDED_PER_PERSONNEL_COST",
    "COST_OF_EQUITY", "WACC", "ROIC_WACC_SPREAD", "EVA", "FCFF", "FCFE",
)
# fmt: on

OK = "ok"
WARNING = "warning"
NOT_COMPUTABLE = "not_computable"

ZERO = Fraction(0)
DAYS_PER_YEAR = 365


@dataclass(frozen=True)
class RefResult:
    status: str
    value: Fraction | None
    # warning: the set of warning reason codes; not_computable: the single cause found first
    # (informational only, spec section 12 does not compare them); ok: empty.
    reasons: frozenset[str]


@dataclass(frozen=True)
class RefValidation:
    code: str
    severity: str
    statement: str


@dataclass(frozen=True)
class RefAnalysis:
    validation: tuple[RefValidation, ...]
    results: dict[str, RefResult]


class NotComputableError(Exception):
    """Raised inside a formula: the result is not_computable with this reason code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Warned:
    """A computed value carrying warning reason codes (empty set means status ok)."""

    value: Fraction
    codes: frozenset[str]


# --------------------------------------------------------------------------------------
# Periods (spec 1.5)
# --------------------------------------------------------------------------------------


def period_days(st: Statement) -> int:
    return (st.period_end - st.period_start).days + 1


def is_twelve_months(st: Statement) -> bool:
    """A fiscal year of 12 months ends the day before the anniversary of its start."""
    start = st.period_start
    if (start.month, start.day) == (2, 29):
        anniversary = date(start.year + 1, 3, 1)
    else:
        anniversary = date(start.year + 1, start.month, start.day)
    return st.period_end == anniversary - timedelta(days=1)


# --------------------------------------------------------------------------------------
# Resolution (spec section 2)
# --------------------------------------------------------------------------------------


class Resolver:
    def __init__(self, st: Statement) -> None:
        self.values: dict[str, Fraction] = {c: Fraction(v) for c, v in st.values.items()}
        self.schema_lines = SCHEMA_LINES[st.schema]
        self.complete = st.complete
        self._memo: dict[str, Fraction | None] = {}

    def resolve(self, code: str) -> Fraction | None:
        """None means UNKNOWN (never zero)."""
        if code not in self._memo:
            self._memo[code] = self._resolve(code)
        return self._memo[code]

    def _resolve(self, code: str) -> Fraction | None:
        # rule 1: provided value
        if code in self.values:
            return self.values[code]
        # rule 2: weighted sum of the children, if all of them are resolvable
        children_sum = self.children_sum(code)
        if children_sum is not None:
            return children_sum
        # rule 3: a line of the schema absent from a complete statement is zero
        if self.complete and code in self.schema_lines:
            return ZERO
        # rule 4: unknown
        return None

    def children_sum(self, code: str) -> Fraction | None:
        children = NODES[code].children
        if not children:
            return None
        total = ZERO
        for child, weight in children:
            value = self.resolve(child)
            if value is None:
                return None
            total += weight * value
        return total


# --------------------------------------------------------------------------------------
# Validations (spec section 3)
# --------------------------------------------------------------------------------------


# TOL = 0 for every source kind (fs-1.1.0, section 3; art. 2423 c. 6 c.c.): every comparison
# below is exact. fs-1.0.0 accepted 1 EUR for PDF sources [A-01, resolved].


def validate_statement(st: Statement, label: str) -> list[RefValidation]:
    """V-01, V-02, V-03, V-04, V-05, V-07 and V-08(a) on one statement (current or prior).

    All of these run before the calculation and regardless of blocking errors."""
    res = Resolver(st)
    items: list[RefValidation] = []

    def add(code: str, severity: str) -> None:
        items.append(RefValidation(code, severity, label))

    total_assets = res.resolve("SP.TOT_ATTIVO")
    total_liabilities = res.resolve("SP.TOT_PASSIVO")
    if total_assets is None or total_liabilities is None or total_assets != total_liabilities:
        add("V-01", "error")

    # V-02 [A-03]: only nodes that have children; leaves are not checked.
    for code in sorted(res.values):
        if code == "CE.AB" or not NODES[code].children:
            continue
        children_sum = res.children_sum(code)
        if children_sum is not None and res.values[code] != children_sum:
            add("V-02", "error")

    profit_sp = res.resolve("SP.P.A.IX")
    profit_ce = res.resolve("CE.21")
    if profit_sp is not None and profit_ce is not None and profit_sp != profit_ce:
        add("V-03", "error")

    if "CE.AB" in res.values:  # [A-04] skipped when CE.A or CE.B is unknown
        prod_value = res.resolve("CE.A")
        prod_costs = res.resolve("CE.B")
        if (
            prod_value is not None
            and prod_costs is not None
            and res.values["CE.AB"] != prod_value - prod_costs
        ):
            add("V-04", "error")

    for code in sorted(res.values):
        if code not in MAY_BE_NEGATIVE and res.values[code] < 0:
            add("V-05", "warning")

    if not is_twelve_months(st):
        add("V-07", "warning")

    # V-08(a): negative cash on the resolved SP.C.IV, on both statements, even when other
    # validations block (it adds to a V-05 on a negative leaf) [A-06, resolved] [A-25].
    cash = res.resolve("SP.C.IV")
    if cash is not None and cash < 0:
        add("V-08", "warning")
    return items


def validate_pair(current: Statement, prior: Statement) -> list[RefValidation]:
    """V-06 and V-09, attributed to the current statement (section 3) [A-05]."""
    items: list[RefValidation] = []
    if current.comparative:
        prior_res = Resolver(prior)
        differing = [
            code
            for code, value in current.comparative.items()
            if (p := prior_res.resolve(code)) is not None and p != Fraction(value)
        ]
        if differing:
            items.append(RefValidation("V-06", "warning", "current"))
    if prior.period_end + timedelta(days=1) != current.period_start:
        items.append(RefValidation("V-09", "error", "current"))
    return items


# --------------------------------------------------------------------------------------
# Formula machinery
# --------------------------------------------------------------------------------------

Formula = Callable[["Calc"], "Fraction | Warned"]
FORMULAS: dict[str, Formula] = {}


def formula(metric_id: str) -> Callable[[Formula], Formula]:
    def register(fn: Formula) -> Formula:
        if metric_id in FORMULAS:
            raise ValueError(f"duplicate formula {metric_id}")
        FORMULAS[metric_id] = fn
        return fn

    return register


def positive(den: Fraction) -> Fraction:
    """Denominator with rule 'den <= 0 -> nc' (spec 1.9)."""
    if den == 0:
        raise NotComputableError("zero_denominator")
    if den < 0:
        raise NotComputableError("non_positive_denominator")
    return den


def nonzero(den: Fraction) -> Fraction:
    if den == 0:
        raise NotComputableError("zero_denominator")
    return den


def unit_interval(value: Decimal | None) -> Fraction:
    """A parameter that must be present and within [0, 1]."""
    if value is None:
        raise NotComputableError("missing_parameter")
    rate = Fraction(value)
    if rate < 0 or rate > 1:
        raise NotComputableError("invalid_parameter")
    return rate


def required(value: Decimal | None) -> Fraction:
    if value is None:
        raise NotComputableError("missing_parameter")
    return Fraction(value)


class Calc:
    """All results of one statement. ``prior`` is the Calc of the previous fiscal year or
    None; ``is_prior`` marks the Calc of the previous year itself, which uses the point-in-time
    parameters ``prior_lease_debt`` and ``prior_intragroup_financial_debt`` instead of the
    current ones (section 6, R-06) [A-08, resolved]."""

    def __init__(
        self,
        st: Statement,
        prior: Calc | None,
        params: AnalysisParameters,
        *,
        is_prior: bool = False,
    ) -> None:
        self.st = st
        self.is_prior = is_prior
        self.res = Resolver(st)
        self.prior = prior
        self.p = params
        self.days = period_days(st)
        self.twelve = is_twelve_months(st)
        self._memo: dict[str, RefResult] = {}

    # -- results ---------------------------------------------------------------------
    def result(self, metric_id: str) -> RefResult:
        if metric_id not in self._memo:
            try:
                out = FORMULAS[metric_id](self)
            except NotComputableError as exc:
                self._memo[metric_id] = RefResult(NOT_COMPUTABLE, None, frozenset({exc.reason}))
            else:
                if isinstance(out, Warned):
                    status = WARNING if out.codes else OK
                    self._memo[metric_id] = RefResult(status, out.value, out.codes)
                else:
                    self._memo[metric_id] = RefResult(OK, out, frozenset())
        return self._memo[metric_id]

    def m(self, metric_id: str) -> Fraction:
        """Value of another result of this period; nc propagates as missing_input (1.8)."""
        value = self.result(metric_id).value
        if value is None:
            raise NotComputableError("missing_input")
        return value

    def c(self, code: str) -> Fraction:
        """Resolved canonical code; unknown -> missing_input."""
        value = self.res.resolve(code)
        if value is None:
            raise NotComputableError("missing_input")
        return value

    def csum(self, *codes: str) -> Fraction:
        return sum((self.c(code) for code in codes), ZERO)

    # -- prior period ------------------------------------------------------------------
    def require_prior(self) -> Calc:
        if self.prior is None:
            raise NotComputableError("requires_prior_period")
        return self.prior

    def delta(self, *codes: str) -> Fraction:
        """Delta(X) = X_current - X_prior for a sum of canonical codes (section 7)."""
        prior = self.require_prior()
        return self.csum(*codes) - prior.csum(*codes)

    def delta_m(self, metric_id: str) -> Fraction:
        prior = self.require_prior()
        return self.m(metric_id) - prior.m(metric_id)

    def avg(self, metric_id: str) -> Fraction:
        """Spec 1.7: two-point average with a prior year, closing value otherwise."""
        current = self.m(metric_id)
        if self.prior is None:
            return current
        prior_value = self.prior.result(metric_id).value
        if prior_value is None:
            raise NotComputableError("missing_prior_value")
        return (prior_value + current) / 2

    # -- annualization and days (1.5, 1.6) --------------------------------------------
    def ann(self, flow: Fraction) -> Fraction:
        return flow if self.twelve else flow * DAYS_PER_YEAR / self.days

    def annualized(self, value: Fraction) -> Warned:
        return Warned(value, frozenset() if self.twelve else frozenset({"annualized"}))

    def days_factor(self) -> Fraction:
        return Fraction(DAYS_PER_YEAR if self.twelve else self.days)

    # -- PFN variant indicators (section 6) ---------------------------------------------
    @property
    def sh(self) -> bool:
        return self.p.pfn_variant == "pfn_incl_shareholder_loans"

    @property
    def c3(self) -> bool:
        return self.p.c3_readily_liquid

    def lease_term(self) -> Fraction:
        """LS x lease_debt, validating the parameter only when the variant uses it [A-09].

        The prior statement uses prior_lease_debt; the current balance is never reused."""
        if self.p.pfn_variant != "pfn_incl_leases":
            return ZERO
        lease = required(self.p.prior_lease_debt if self.is_prior else self.p.lease_debt)
        if lease < 0:
            raise NotComputableError("invalid_parameter")
        return lease

    def intragroup_term(self) -> Fraction:
        """IG x intragroup_financial_debt, bounded by D.9 + D.10 + D.11 + D.11bis of the same
        statement. The prior statement uses prior_intragroup_financial_debt."""
        if self.p.pfn_variant != "pfn_incl_intragroup":
            return ZERO
        intragroup = required(
            self.p.prior_intragroup_financial_debt
            if self.is_prior
            else self.p.intragroup_financial_debt
        )
        if intragroup < 0:
            raise NotComputableError("invalid_parameter")
        if intragroup > self.csum("SP.P.D.9", "SP.P.D.10", "SP.P.D.11", "SP.P.D.11bis"):
            raise NotComputableError("invalid_parameter")
        return intragroup


# --------------------------------------------------------------------------------------
# Section 4: income statement aggregates
# --------------------------------------------------------------------------------------


@formula("REVENUE")
def _revenue(k: Calc) -> Fraction:
    return k.c("CE.A.1")


@formula("PRODUCTION_VALUE_OPERATING")
def _production_value_operating(k: Calc) -> Fraction:
    return k.csum("CE.A.1", "CE.A.2", "CE.A.3", "CE.A.4")


@formula("EXTERNAL_COSTS")
def _external_costs(k: Calc) -> Fraction:
    return k.csum("CE.B.6", "CE.B.11", "CE.B.7", "CE.B.8")


@formula("VALUE_ADDED")
def _value_added(k: Calc) -> Fraction:
    return (
        k.m("PRODUCTION_VALUE_OPERATING") + k.c("CE.A.5") - k.m("EXTERNAL_COSTS") - k.c("CE.B.14")
    )


@formula("EBITDA")
def _ebitda(k: Calc) -> Fraction:
    variant = k.p.ebitda_variant
    if variant == "ebitda_adjusted" and not k.p.ebitda_adjustments:
        raise NotComputableError("missing_parameter")
    reported = k.m("VALUE_ADDED") - k.c("CE.B.9")  # [A-02] primary definition
    if variant == "ebitda_reported":
        return reported
    if variant == "ebitda_core":
        return reported - k.c("CE.A.5") + k.c("CE.B.14")
    if variant == "ebitda_adjusted":
        return reported + sum((Fraction(a.amount) for a in k.p.ebitda_adjustments), ZERO)
    raise ValueError(f"unknown EBITDA variant {variant}")


@formula("EBIT")
def _ebit(k: Calc) -> Fraction:
    return k.c("CE.AB")


@formula("INTEREST_EXPENSE")
def _interest_expense(k: Calc) -> Fraction:
    return k.c("CE.C.17")


@formula("PRE_TAX_INCOME")
def _pre_tax_income(k: Calc) -> Fraction:
    return k.c("CE.PRE_TAX")


@formula("NET_INCOME")
def _net_income(k: Calc) -> Fraction:
    return k.c("CE.21")


@formula("D_AND_A")
def _d_and_a(k: Calc) -> Fraction:
    return k.c("CE.B.10") - k.c("CE.B.10.d")


@formula("NOPAT")
def _nopat(k: Calc) -> Fraction:
    tax = unit_interval(k.p.nopat_tax_rate)
    return k.m("EBIT") * (1 - tax)


# --------------------------------------------------------------------------------------
# Section 5: balance sheet, financial criterion
# --------------------------------------------------------------------------------------


def _cii_entro(k: Calc) -> Fraction:
    return k.c("SP.C.II") - k.c("SP.C.II.OLTRE")


def _d_entro(k: Calc) -> Fraction:
    return k.c("SP.P.D") - k.c("SP.P.D.OLTRE")


@formula("TOTAL_ASSETS")
def _total_assets(k: Calc) -> Fraction:
    return k.c("SP.TOT_ATTIVO")


@formula("LIQ_IMMEDIATE")
def _liq_immediate(k: Calc) -> Fraction:
    return k.c("SP.C.IV")


@formula("LIQ_DEFERRED")
def _liq_deferred(k: Calc) -> Fraction:
    return _cii_entro(k) + k.c("SP.C.III") + k.c("SP.D")


@formula("INVENTORIES")
def _inventories(k: Calc) -> Fraction:
    return k.c("SP.C.I")


@formula("CURRENT_ASSETS")
def _current_assets(k: Calc) -> Fraction:
    return k.m("LIQ_IMMEDIATE") + k.m("LIQ_DEFERRED") + k.m("INVENTORIES")


@formula("NET_FIXED_ASSETS")
def _net_fixed_assets(k: Calc) -> Fraction:
    return k.c("SP.B") + k.c("SP.C.II.OLTRE") + k.c("SP.A")


@formula("CURRENT_LIABILITIES")
def _current_liabilities(k: Calc) -> Fraction:
    return _d_entro(k) + k.c("SP.P.E")


@formula("NONCURRENT_LIABILITIES")
def _noncurrent_liabilities(k: Calc) -> Fraction:
    return k.c("SP.P.D.OLTRE") + k.c("SP.P.B") + k.c("SP.P.C")


@formula("EQUITY")
def _equity(k: Calc) -> Fraction:
    return k.c("SP.P.A")


@formula("CCN")
def _ccn(k: Calc) -> Fraction:
    return k.m("CURRENT_ASSETS") - k.m("CURRENT_LIABILITIES")


# --------------------------------------------------------------------------------------
# Section 6: functional balance sheet and PFN
# Terms with a zero variant coefficient are not inputs [A-07].
# --------------------------------------------------------------------------------------

OPERATING_PAYABLE_CODES = (
    "SP.P.D.6",
    "SP.P.D.7",
    "SP.P.D.8",
    "SP.P.D.9",
    "SP.P.D.10",
    "SP.P.D.11",
    "SP.P.D.11bis",
    "SP.P.D.12",
    "SP.P.D.13",
    "SP.P.D.14",
)


@formula("CASH")
def _cash(k: Calc) -> Fraction:
    return k.c("SP.C.IV")


@formula("CURRENT_FIN_ASSETS")
def _current_fin_assets(k: Calc) -> Fraction:
    return k.c("SP.C.III") if k.c3 else ZERO


@formula("FIN_DEBT")
def _fin_debt(k: Calc) -> Fraction:
    lease = k.lease_term()
    intragroup = k.intragroup_term()
    debt = k.csum("SP.P.D.1", "SP.P.D.2", "SP.P.D.4", "SP.P.D.5")
    if k.sh:
        debt += k.c("SP.P.D.3")
    return debt + lease + intragroup


@formula("PFN")
def _pfn(k: Calc) -> Fraction:
    k.lease_term()
    k.intragroup_term()
    return k.m("FIN_DEBT") - k.m("CASH") - k.m("CURRENT_FIN_ASSETS")


@formula("QUASI_EQUITY")
def _quasi_equity(k: Calc) -> Fraction:
    """(1 - SH) x D.3: shareholder loans outside PFN, shown among the sources (R-01)."""
    return ZERO if k.sh else k.c("SP.P.D.3")


@formula("TRADE_RECEIVABLES")
def _trade_receivables(k: Calc) -> Fraction:
    return k.c("SP.C.II.1")


@formula("TRADE_PAYABLES")
def _trade_payables(k: Calc) -> Fraction:
    return k.c("SP.P.D.7")


@formula("OPERATING_PAYABLES")
def _operating_payables(k: Calc) -> Fraction:
    intragroup = k.intragroup_term()
    return k.csum(*OPERATING_PAYABLE_CODES) - intragroup


@formula("CCNO")
def _ccno(k: Calc) -> Fraction:
    k.intragroup_term()
    return k.csum("SP.C.I", "SP.C.II", "SP.D") - k.m("OPERATING_PAYABLES") - k.c("SP.P.E")


@formula("CIN")
def _cin(k: Calc) -> Fraction:
    lease = k.lease_term()
    k.intragroup_term()
    cin = k.csum("SP.A", "SP.B") + k.m("CCNO") - k.csum("SP.P.B", "SP.P.C")
    if not k.c3:
        cin += k.c("SP.C.III")
    # fs-1.1.0: D.3 is no longer deducted from CIN with the default variant (R-01).
    return cin + lease


# --------------------------------------------------------------------------------------
# Section 7: reconstructed indirect cash flow statement
# --------------------------------------------------------------------------------------

D_FIN_CODES = ("SP.P.D.1", "SP.P.D.2", "SP.P.D.3", "SP.P.D.4", "SP.P.D.5")


def _financial_adjustments(k: Calc) -> Fraction:
    return k.c("CE.D.19") - k.c("CE.D.18")


@formula("CF_OPERATING")
def _cf_operating(k: Calc) -> Fraction:
    k.require_prior()
    delta_d_fin = k.delta(*D_FIN_CODES)
    delta_d_nonfin = k.delta("SP.P.D") - delta_d_fin
    return (
        k.c("CE.21")
        + k.m("D_AND_A")
        + _financial_adjustments(k)
        + k.delta("SP.P.B")
        + k.delta("SP.P.C")
        - k.delta("SP.C.I")
        - k.delta("SP.C.II")
        - k.delta("SP.D")
        + delta_d_nonfin
        + k.delta("SP.P.E")
    )


@formula("CF_INVESTING")
def _cf_investing(k: Calc) -> Fraction:
    k.require_prior()
    return -k.delta("SP.B") - k.m("D_AND_A") - _financial_adjustments(k) - k.delta("SP.C.III")


@formula("CF_FINANCING")
def _cf_financing(k: Calc) -> Fraction:
    k.require_prior()
    return k.delta(*D_FIN_CODES) + (k.delta("SP.P.A") - k.c("CE.21")) - k.delta("SP.A")


@formula("CF_NET_CHANGE")
def _cf_net_change(k: Calc) -> Fraction:
    k.require_prior()
    return k.m("CF_OPERATING") + k.m("CF_INVESTING") + k.m("CF_FINANCING")


@formula("CF_CASH_RECONCILIATION_DIFF")
def _cf_cash_reconciliation_diff(k: Calc) -> Fraction:
    k.require_prior()
    return k.delta("SP.C.IV") - k.m("CF_NET_CHANGE")


# --------------------------------------------------------------------------------------
# Section 8.1: profitability
# --------------------------------------------------------------------------------------


@formula("ROE")
def _roe(k: Calc) -> Warned:
    den = positive(k.avg("EQUITY"))
    return k.annualized(k.ann(k.m("NET_INCOME")) / den)


@formula("ROI")
def _roi(k: Calc) -> Warned:
    den = positive(k.avg("CIN"))
    return k.annualized(k.ann(k.m("EBIT")) / den)


@formula("ROA")
def _roa(k: Calc) -> Warned:
    den = positive(k.avg("TOTAL_ASSETS"))
    return k.annualized(k.ann(k.m("EBIT")) / den)


@formula("ROIC")
def _roic(k: Calc) -> Warned:
    den = positive(k.avg("CIN"))
    return k.annualized(k.ann(k.m("NOPAT")) / den)


@formula("ROS")
def _ros(k: Calc) -> Fraction:
    return k.m("EBIT") / positive(k.m("REVENUE"))


@formula("EBITDA_MARGIN")
def _ebitda_margin(k: Calc) -> Fraction:
    return k.m("EBITDA") / positive(k.m("REVENUE"))


@formula("EBIT_MARGIN")
def _ebit_margin(k: Calc) -> Fraction:
    return k.m("EBIT") / positive(k.m("REVENUE"))


@formula("NET_MARGIN")
def _net_margin(k: Calc) -> Fraction:
    return k.m("NET_INCOME") / positive(k.m("REVENUE"))


@formula("ASSET_TURNOVER")
def _asset_turnover(k: Calc) -> Warned:
    den = positive(k.avg("CIN"))
    return k.annualized(k.ann(k.m("REVENUE")) / den)


@formula("CASH_CONVERSION")
def _cash_conversion(k: Calc) -> Fraction:
    return k.m("CF_OPERATING") / positive(k.m("EBITDA"))


# --------------------------------------------------------------------------------------
# Section 8.2: liquidity and working capital
# --------------------------------------------------------------------------------------


@formula("CURRENT_RATIO")
def _current_ratio(k: Calc) -> Fraction:
    return k.m("CURRENT_ASSETS") / positive(k.m("CURRENT_LIABILITIES"))


@formula("QUICK_RATIO")
def _quick_ratio(k: Calc) -> Fraction:
    num = k.m("LIQ_IMMEDIATE") + k.m("LIQ_DEFERRED")
    return num / positive(k.m("CURRENT_LIABILITIES"))


@formula("CASH_RATIO")
def _cash_ratio(k: Calc) -> Fraction:
    return k.m("LIQ_IMMEDIATE") / positive(k.m("CURRENT_LIABILITIES"))


@formula("DSO")
def _dso(k: Calc) -> Fraction:
    vat = unit_interval(k.p.vat_rate)
    revenue = positive(k.m("REVENUE"))
    return k.m("TRADE_RECEIVABLES") / (revenue * (1 + vat)) * k.days_factor()


@formula("DPO")
def _dpo(k: Calc) -> Fraction:
    vat = unit_interval(k.p.vat_rate)
    den = positive(k.csum("CE.B.6", "CE.B.7", "CE.B.8") * (1 + vat))
    return k.m("TRADE_PAYABLES") / den * k.days_factor()


@formula("DIO")
def _dio(k: Calc) -> Fraction:
    den = positive(k.csum("CE.B.6", "CE.B.11"))
    return k.m("INVENTORIES") / den * k.days_factor()


@formula("CASH_CONVERSION_CYCLE")
def _cash_conversion_cycle(k: Calc) -> Fraction:
    return k.m("DSO") + k.m("DIO") - k.m("DPO")


@formula("CASH_RUNWAY")
def _cash_runway(k: Calc) -> Fraction:
    cash = k.m("LIQ_IMMEDIATE")
    if cash <= 0:  # fs-1.1.0 (R-09) [A-19, resolved]; checked before the flow [A-27]
        raise NotComputableError("non_positive_cash")
    flow = k.m("CF_OPERATING") + k.m("CF_INVESTING")
    if flow >= 0:
        raise NotComputableError("not_burning_cash")
    monthly_burn = -flow / (Fraction(k.days * 12) / DAYS_PER_YEAR)
    return cash / monthly_burn


# --------------------------------------------------------------------------------------
# Section 8.3: solidity, solvency and debt service
# --------------------------------------------------------------------------------------


@formula("LEVERAGE")
def _leverage(k: Calc) -> Fraction:
    return k.m("TOTAL_ASSETS") / positive(k.m("EQUITY"))


@formula("DEBT_EQUITY")
def _debt_equity(k: Calc) -> Fraction:
    return k.m("FIN_DEBT") / positive(k.m("EQUITY"))


@formula("DEBT_ASSETS")
def _debt_assets(k: Calc) -> Fraction:
    return k.m("FIN_DEBT") / positive(k.m("TOTAL_ASSETS"))


@formula("EQUITY_RATIO")
def _equity_ratio(k: Calc) -> Warned:
    den = positive(k.m("TOTAL_ASSETS"))
    equity = k.m("EQUITY")
    codes = frozenset({"negative_equity"}) if equity < 0 else frozenset()
    return Warned(equity / den, codes)


@formula("PFN_EBITDA")
def _pfn_ebitda(k: Calc) -> Warned:
    """PFN / EBITDA_ann (fs-1.1.0: annualized, R-05); negative EBITDA is a warning [A-24]."""
    ebitda = nonzero(k.m("EBITDA"))
    pfn = k.m("PFN")
    codes = set() if k.twelve else {"annualized"}
    if ebitda < 0:
        codes.add("negative_denominator")
    return Warned(pfn / k.ann(ebitda), frozenset(codes))


@formula("PFN_EQUITY")
def _pfn_equity(k: Calc) -> Fraction:
    return k.m("PFN") / positive(k.m("EQUITY"))


@formula("ICR")
def _icr(k: Calc) -> Fraction:
    return k.m("EBIT") / positive(k.m("INTEREST_EXPENSE"))


@formula("EBITDA_INTEREST_COVER")
def _ebitda_interest_cover(k: Calc) -> Fraction:
    return k.m("EBITDA") / positive(k.m("INTEREST_EXPENSE"))


@formula("FIXED_ASSET_COVERAGE")
def _fixed_asset_coverage(k: Calc) -> Fraction:
    num = k.m("EQUITY") + k.m("NONCURRENT_LIABILITIES")
    return num / positive(k.m("NET_FIXED_ASSETS"))


@formula("DSCR")
def _dscr(k: Calc) -> Fraction:
    variant = k.p.dscr_variant
    if variant == "dscr_forward_12m_budget":
        raise NotComputableError("requires_forecast_module")
    service = k.p.debt_service
    if service is None:
        raise NotComputableError("missing_parameter")
    den = positive(Fraction(service.principal) + Fraction(service.interest))
    if variant == "dscr_historical":
        num = k.m("CF_OPERATING") + k.m("CF_INVESTING")
    elif variant == "dscr_bank_simplified":
        capex = required(k.p.maintenance_capex)
        num = k.m("EBITDA") - k.c("CE.20") - k.delta_m("CCNO") - capex
    else:
        raise ValueError(f"unknown DSCR variant {variant}")
    return num / den


# --------------------------------------------------------------------------------------
# Section 8.4: efficiency
# --------------------------------------------------------------------------------------


@formula("WORKING_CAPITAL_TURNOVER")
def _working_capital_turnover(k: Calc) -> Warned:
    den = positive(k.avg("CCNO"))
    return k.annualized(k.ann(k.m("REVENUE")) / den)


@formula("VALUE_ADDED_PER_PERSONNEL_COST")
def _value_added_per_personnel_cost(k: Calc) -> Fraction:
    return k.m("VALUE_ADDED") / positive(k.c("CE.B.9"))


# --------------------------------------------------------------------------------------
# Section 8.5: value
# --------------------------------------------------------------------------------------


@formula("COST_OF_EQUITY")
def _cost_of_equity(k: Calc) -> Fraction:
    if k.p.cost_of_equity is not None:  # variant user_input wins over capm [A-12]
        return Fraction(k.p.cost_of_equity)
    capm = k.p.capm
    if capm is None:
        raise NotComputableError("missing_parameter")
    return (
        Fraction(capm.risk_free)
        + Fraction(capm.beta) * Fraction(capm.market_risk_premium)
        + Fraction(capm.additional_premium)
    )


@formula("WACC")
def _wacc(k: Calc) -> Fraction:
    cost_of_debt = required(k.p.cost_of_debt)
    tax = unit_interval(k.p.wacc_tax_rate)
    if k.p.target_debt_weight is not None:
        debt_weight = unit_interval(k.p.target_debt_weight)
    else:  # book weights [A-13]
        fin_debt = k.m("FIN_DEBT")
        equity = k.m("EQUITY")
        if fin_debt < 0:
            raise NotComputableError("invalid_parameter")
        positive(equity)
        debt_weight = fin_debt / positive(fin_debt + equity)
    cost_of_equity = k.m("COST_OF_EQUITY")
    return (1 - debt_weight) * cost_of_equity + debt_weight * cost_of_debt * (1 - tax)


@formula("ROIC_WACC_SPREAD")
def _roic_wacc_spread(k: Calc) -> Warned:
    """Exception to 1.8 (fs-1.1.0, 1.6): inherits ``annualized`` from ROIC [A-11, resolved]."""
    spread = k.m("ROIC") - k.m("WACC")
    inherited = k.result("ROIC").reasons & {"annualized"}
    return Warned(spread, frozenset(inherited))


@formula("EVA")
def _eva(k: Calc) -> Warned:
    avg_cin = positive(k.avg("CIN"))
    return k.annualized(k.ann(k.m("NOPAT")) - k.m("WACC") * avg_cin)


@formula("FCFF")
def _fcff(k: Calc) -> Fraction:
    k.require_prior()
    return k.m("NOPAT") - k.delta_m("CIN")


@formula("FCFE")
def _fcfe(k: Calc) -> Fraction:
    k.require_prior()
    tax = unit_interval(k.p.nopat_tax_rate)
    return k.m("FCFF") - k.m("INTEREST_EXPENSE") * (1 - tax) + k.delta_m("FIN_DEBT")


if set(FORMULAS) != set(ALL_IDS) or len(ALL_IDS) != len(set(ALL_IDS)):
    raise RuntimeError("reference formulas do not match the id set of spec section 10")


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------


def analyze(current: Statement, prior: Statement | None, params: AnalysisParameters) -> RefAnalysis:
    items = validate_statement(current, "current")
    if prior is not None:
        items += validate_statement(prior, "prior")
        items += validate_pair(current, prior)

    if any(item.severity == "error" for item in items):
        failed = RefResult(NOT_COMPUTABLE, None, frozenset({"validation_failed"}))
        return RefAnalysis(tuple(items), dict.fromkeys(ALL_IDS, failed))

    prior_calc = Calc(prior, None, params, is_prior=True) if prior is not None else None
    calc = Calc(current, prior_calc, params)
    results = {metric_id: calc.result(metric_id) for metric_id in ALL_IDS}
    _check_identities(calc)
    if prior_calc is not None:
        _check_identities(prior_calc)

    # V-08(b): after the calculation, current statement only, one item per indicator.
    for metric_id in ("DSO", "DPO", "DIO"):
        value = results[metric_id].value
        if value is not None and value > DAYS_PER_YEAR:
            items.append(RefValidation("V-08", "warning", "current"))
    return RefAnalysis(tuple(items), results)


def _check_identities(calc: Calc) -> None:
    """CIN = EQUITY + QUASI_EQUITY + PFN (section 6) and zero cash reconciliation (section 7),
    both exact: with TOL = 0 they hold by construction, so a failure is a reference bug.
    Checked on the prior statement too [A-26]."""
    values = [calc.result(i).value for i in ("CIN", "EQUITY", "QUASI_EQUITY", "PFN")]
    if all(v is not None for v in values):
        cin, equity, quasi, pfn = cast(list[Fraction], values)
        if cin != equity + quasi + pfn:
            raise AssertionError(f"CIN identity broken for {calc.st.entity_ref}")
    diff = calc.result("CF_CASH_RECONCILIATION_DIFF").value
    if diff is not None and diff != 0:
        raise AssertionError(f"cash reconciliation broken for {calc.st.entity_ref}")


# --------------------------------------------------------------------------------------
# JSON datasets -> contract types (shared by generate_expected.py and test_golden.py)
# --------------------------------------------------------------------------------------

SourceKindName = Literal["xbrl", "excel", "pdf", "manual"]

_DECIMAL_PARAMS = (
    "lease_debt",
    "intragroup_financial_debt",
    "prior_lease_debt",
    "prior_intragroup_financial_debt",
    "vat_rate",
    "nopat_tax_rate",
    "cost_of_equity",
    "cost_of_debt",
    "wacc_tax_rate",
    "target_debt_weight",
    "maintenance_capex",
)
_PLAIN_PARAMS = ("pfn_variant", "c3_readily_liquid", "ebitda_variant", "dscr_variant")


def statement_from_json(data: Mapping[str, Any]) -> Statement:
    comparative = data.get("comparative")
    return Statement(
        entity_ref=data["entity_ref"],
        period_start=date.fromisoformat(data["period_start"]),
        period_end=date.fromisoformat(data["period_end"]),
        schema=Schema(data["schema"]),
        source_kind=cast(SourceKindName, data["source_kind"]),
        complete=bool(data["complete"]),
        values={code: Decimal(v) for code, v in data["values"].items()},
        comparative=(
            None if comparative is None else {code: Decimal(v) for code, v in comparative.items()}
        ),
    )


def parameters_from_json(data: Mapping[str, Any]) -> AnalysisParameters:
    known = {*_DECIMAL_PARAMS, *_PLAIN_PARAMS, "ebitda_adjustments", "capm", "debt_service"}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown parameters {sorted(unknown)}")
    kwargs: dict[str, Any] = {k: data[k] for k in _PLAIN_PARAMS if k in data}
    kwargs.update({k: Decimal(data[k]) for k in _DECIMAL_PARAMS if data.get(k) is not None})
    if "ebitda_adjustments" in data:
        kwargs["ebitda_adjustments"] = tuple(
            EbitdaAdjustment(a["label"], Decimal(a["amount"]), a["note"])
            for a in data["ebitda_adjustments"]
        )
    if data.get("capm") is not None:
        capm = data["capm"]
        kwargs["capm"] = CapmInputs(
            risk_free=Decimal(capm["risk_free"]),
            beta=Decimal(capm["beta"]),
            market_risk_premium=Decimal(capm["market_risk_premium"]),
            # required since fs-1.1.0 (R-12): a missing key is a dataset error, never 0
            additional_premium=Decimal(capm["additional_premium"]),
        )
    if data.get("debt_service") is not None:
        service = data["debt_service"]
        kwargs["debt_service"] = DebtService(
            principal=Decimal(service["principal"]), interest=Decimal(service["interest"])
        )
    return AnalysisParameters(**kwargs)


def format_value(value: Fraction) -> str:
    """Exact fraction -> decimal string with 12 places, ROUND_HALF_EVEN (|error| <= 5e-13)."""
    scaled = round(value * 10**12)  # Fraction.__round__ rounds half to even
    sign = "-" if scaled < 0 else ""
    integer, fractional = divmod(abs(scaled), 10**12)
    return f"{sign}{integer}.{fractional:012d}"
