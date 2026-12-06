"""Income statement and balance sheet aggregates (spec §4, §5, §6).

These formulas are evaluated for the current and, if provided, the prior statement (the
prior values feed averages and deltas). The CIN identity (spec §6) is checked here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Final

from forge.finance.engine._calc import Calc, Context, Formula, InvariantViolation, Period, total
from forge.finance.engine._decimal import ONE, ZERO
from forge.finance.engine.chart import D_ITEMS
from forge.finance.engine.resolve import tolerance

SHAREHOLDER_LOANS = "pfn_incl_shareholder_loans"
LEASES = "pfn_incl_leases"
INTRAGROUP = "pfn_incl_intragroup"

FIN_DEBT_CODES: Final = ("SP.P.D.1", "SP.P.D.2", "SP.P.D.4", "SP.P.D.5")
OPERATING_PAYABLE_CODES: Final = tuple(
    f"SP.P.D.{s}" for s in ("6", "7", "8", "9", "10", "11", "11bis", "12", "13", "14")
)
ASSET_COMPONENTS: Final = ("SP.A", "SP.B", "SP.C.I", "SP.C.II", "SP.C.III", "SP.C.IV", "SP.D")
PAYABLE_LINES: Final = tuple(f"SP.P.D.{s}" for s, _ in D_ITEMS)


def _code(code: str) -> Formula:
    def formula(c: Calc) -> Decimal:
        return c.one(code)

    return formula


# --- §4 Conto economico ---------------------------------------------------------------
def production_value_operating(c: Calc) -> Decimal:
    return total(c.fetch("CE.A.1", "CE.A.2", "CE.A.3", "CE.A.4"))


def external_costs(c: Calc) -> Decimal:
    return total(c.fetch("CE.B.6", "CE.B.11", "CE.B.7", "CE.B.8"))


def value_added(c: Calc) -> Decimal:
    v = c.fetch("PRODUCTION_VALUE_OPERATING", "CE.A.5", "EXTERNAL_COSTS", "CE.B.14")
    return v["PRODUCTION_VALUE_OPERATING"] + v["CE.A.5"] - v["EXTERNAL_COSTS"] - v["CE.B.14"]


def ebitda(c: Calc) -> Decimal:
    v = c.fetch("VALUE_ADDED", "CE.B.9")
    reported = v["VALUE_ADDED"] - v["CE.B.9"]
    variant = c.params.ebitda_variant
    if variant == "ebitda_core":
        w = c.fetch("CE.A.5", "CE.B.14")
        return reported - w["CE.A.5"] + w["CE.B.14"]
    if variant == "ebitda_adjusted":
        return reported + c.ebitda_adjustments()
    return reported


def d_and_a(c: Calc) -> Decimal:
    v = c.fetch("CE.B.10", "CE.B.10.d")
    return v["CE.B.10"] - v["CE.B.10.d"]


def nopat(c: Calc) -> Decimal:
    ebit = c.one("EBIT")
    rate = c.unit_interval("nopat_tax_rate", c.params.nopat_tax_rate)
    return ebit * (ONE - rate)


# --- §5 Criterio finanziario -----------------------------------------------------------
def liq_deferred(c: Calc) -> Decimal:
    v = c.fetch("SP.C.II", "SP.C.II.OLTRE", "SP.C.III", "SP.D")
    return (v["SP.C.II"] - v["SP.C.II.OLTRE"]) + v["SP.C.III"] + v["SP.D"]


def current_assets(c: Calc) -> Decimal:
    return total(c.fetch("LIQ_IMMEDIATE", "LIQ_DEFERRED", "INVENTORIES"))


def net_fixed_assets(c: Calc) -> Decimal:
    return total(c.fetch("SP.B", "SP.C.II.OLTRE", "SP.A"))


def current_liabilities(c: Calc) -> Decimal:
    v = c.fetch("SP.P.D", "SP.P.D.OLTRE", "SP.P.E")
    return (v["SP.P.D"] - v["SP.P.D.OLTRE"]) + v["SP.P.E"]


def noncurrent_liabilities(c: Calc) -> Decimal:
    return total(c.fetch("SP.P.D.OLTRE", "SP.P.B", "SP.P.C"))


def ccn(c: Calc) -> Decimal:
    v = c.fetch("CURRENT_ASSETS", "CURRENT_LIABILITIES")
    return v["CURRENT_ASSETS"] - v["CURRENT_LIABILITIES"]


# --- §6 Criterio funzionale e PFN -------------------------------------------------------
def current_fin_assets(c: Calc) -> Decimal:
    # C3 = 0: the term vanishes and SP.C.III is not an input.
    return c.one("SP.C.III") if c.params.c3_readily_liquid else ZERO


def fin_debt(c: Calc) -> Decimal:
    variant = c.params.pfn_variant
    codes = FIN_DEBT_CODES + (("SP.P.D.3",) if variant == SHAREHOLDER_LOANS else ())
    debt = total(c.fetch(*codes))
    if variant == LEASES:
        debt += c.lease_debt()
    elif variant == INTRAGROUP:
        debt += c.intragroup_debt()
    return debt


def pfn(c: Calc) -> Decimal:
    v = c.fetch("FIN_DEBT", "CASH", "CURRENT_FIN_ASSETS")
    return v["FIN_DEBT"] - v["CASH"] - v["CURRENT_FIN_ASSETS"]


def operating_payables(c: Calc) -> Decimal:
    payables = total(c.fetch(*OPERATING_PAYABLE_CODES))
    if c.params.pfn_variant == INTRAGROUP:
        payables -= c.intragroup_debt()
    return payables


def ccno(c: Calc) -> Decimal:
    v = c.fetch("SP.C.I", "SP.C.II", "SP.D", "OPERATING_PAYABLES", "SP.P.E")
    return v["SP.C.I"] + v["SP.C.II"] + v["SP.D"] - v["OPERATING_PAYABLES"] - v["SP.P.E"]


def cin(c: Calc) -> Decimal:
    p = c.params
    c3 = p.c3_readily_liquid
    sh = p.pfn_variant == SHAREHOLDER_LOANS
    codes: tuple[str, ...] = ("SP.A", "SP.B", "CCNO", "SP.P.B", "SP.P.C")
    codes += () if c3 else ("SP.C.III",)
    codes += () if sh else ("SP.P.D.3",)
    v = c.fetch(*codes)
    value = v["SP.A"] + v["SP.B"] + v["CCNO"] - v["SP.P.B"] - v["SP.P.C"]
    if not c3:
        value += v["SP.C.III"]
    if not sh:
        value -= v["SP.P.D.3"]
    if p.pfn_variant == LEASES:
        value += c.lease_debt()
    return value


FORMULAS: Final[dict[str, Formula]] = {
    "REVENUE": _code("CE.A.1"),
    "PRODUCTION_VALUE_OPERATING": production_value_operating,
    "EXTERNAL_COSTS": external_costs,
    "VALUE_ADDED": value_added,
    "EBITDA": ebitda,
    "EBIT": _code("CE.AB"),
    "INTEREST_EXPENSE": _code("CE.C.17"),
    "PRE_TAX_INCOME": _code("CE.PRE_TAX"),
    "NET_INCOME": _code("CE.21"),
    "D_AND_A": d_and_a,
    "NOPAT": nopat,
    "TOTAL_ASSETS": _code("SP.TOT_ATTIVO"),
    "LIQ_IMMEDIATE": _code("SP.C.IV"),
    "LIQ_DEFERRED": liq_deferred,
    "INVENTORIES": _code("SP.C.I"),
    "CURRENT_ASSETS": current_assets,
    "NET_FIXED_ASSETS": net_fixed_assets,
    "CURRENT_LIABILITIES": current_liabilities,
    "NONCURRENT_LIABILITIES": noncurrent_liabilities,
    "EQUITY": _code("SP.P.A"),
    "CCN": ccn,
    "CASH": _code("SP.C.IV"),
    "CURRENT_FIN_ASSETS": current_fin_assets,
    "FIN_DEBT": fin_debt,
    "PFN": pfn,
    "TRADE_RECEIVABLES": _code("SP.C.II.1"),
    "TRADE_PAYABLES": _code("SP.P.D.7"),
    "OPERATING_PAYABLES": operating_payables,
    "CCNO": ccno,
    "CIN": cin,
}


def check_cin_identity(ctx: Context, period: Period) -> None:
    """Spec §6: CIN = EQUITY + PFN, exactly.

    Algebraically ``CIN - (EQUITY + PFN)`` equals the balance-sheet residual
    ``(A + B + C.I + C.II + C.III + C.IV + D) - (P.A + P.B + P.C + P.E + sum of D.x)``,
    which V-01/V-02 force to zero for sources with zero tolerance. For PDF sources the
    validations admit a residual of a few euros of rounding: the engine then checks that
    the gap equals exactly that residual (a different gap is an engine bug).
    """
    results = ctx.results[period]
    values = [results[m].value for m in ("CIN", "EQUITY", "PFN")]
    cin_value, equity, pfn_value = values
    if cin_value is None or equity is None or pfn_value is None:
        return
    res = ctx.resolvers[period]
    assets = [res.resolve(code) for code in ASSET_COMPONENTS]
    sources = [res.resolve(code) for code in ("SP.P.A", "SP.P.B", "SP.P.C", "SP.P.E")]
    sources += [res.resolve(code) for code in PAYABLE_LINES]
    known_assets = [v for v in assets if v is not None]
    known_sources = [v for v in sources if v is not None]
    if len(known_assets) != len(assets) or len(known_sources) != len(sources):
        raise InvariantViolation("CIN identity: balance-sheet components not resolvable")
    residual = sum(known_assets, ZERO) - sum(known_sources, ZERO)
    gap = cin_value - (equity + pfn_value)
    if gap != residual or (residual != ZERO and tolerance(res.statement) == ZERO):
        raise InvariantViolation(f"CIN identity violated ({period})")
