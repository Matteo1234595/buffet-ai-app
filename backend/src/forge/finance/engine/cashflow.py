"""Indirect cash flow statement reconstructed from two balance sheets (spec §7, OIC 10).

Current period only; requires the prior statement. ``D_FIN`` follows the OIC 10
classification (D.1 - D.5), independent of the PFN variant.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Final

from forge.finance.engine._calc import Calc, Context, Formula, InvariantViolation, total
from forge.finance.engine._decimal import ZERO
from forge.finance.engine.resolve import tolerance

D_FIN: Final = ("SP.P.D.1", "SP.P.D.2", "SP.P.D.3", "SP.P.D.4", "SP.P.D.5")
_BALANCE_ASSETS: Final = ("SP.A", "SP.B", "SP.C.I", "SP.C.II", "SP.C.III", "SP.C.IV", "SP.D")
_BALANCE_SOURCES: Final = ("SP.P.A", "SP.P.B", "SP.P.C", "SP.P.D", "SP.P.E")


def cf_operating(c: Calc) -> Decimal:
    c.require_prior()
    v = c.fetch("CE.21", "D_AND_A", "CE.D.19", "CE.D.18")
    d = c.delta("SP.P.B", "SP.P.C", "SP.C.I", "SP.C.II", "SP.D", "SP.P.E", "SP.P.D", *D_FIN)
    d_nonfin = d["SP.P.D"] - sum((d[code] for code in D_FIN), ZERO)
    return (
        v["CE.21"]
        + v["D_AND_A"]
        + (v["CE.D.19"] - v["CE.D.18"])
        + d["SP.P.B"]
        + d["SP.P.C"]
        - d["SP.C.I"]
        - d["SP.C.II"]
        - d["SP.D"]
        + d_nonfin
        + d["SP.P.E"]
    )


def cf_investing(c: Calc) -> Decimal:
    c.require_prior()
    v = c.fetch("D_AND_A", "CE.D.19", "CE.D.18")
    d = c.delta("SP.B", "SP.C.III")
    return ZERO - d["SP.B"] - v["D_AND_A"] - (v["CE.D.19"] - v["CE.D.18"]) - d["SP.C.III"]


def cf_financing(c: Calc) -> Decimal:
    c.require_prior()
    net_income = c.one("CE.21")
    d = c.delta(*D_FIN, "SP.P.A", "SP.A")
    d_fin = sum((d[code] for code in D_FIN), ZERO)
    return d_fin + (d["SP.P.A"] - net_income) - d["SP.A"]


def cf_net_change(c: Calc) -> Decimal:
    c.require_prior()
    return total(c.fetch("CF_OPERATING", "CF_INVESTING", "CF_FINANCING"))


def cf_cash_reconciliation_diff(c: Calc) -> Decimal:
    c.require_prior()
    net_change = c.one("CF_NET_CHANGE")
    return c.delta("SP.C.IV")["SP.C.IV"] - net_change


FORMULAS: Final[dict[str, Formula]] = {
    "CF_OPERATING": cf_operating,
    "CF_INVESTING": cf_investing,
    "CF_FINANCING": cf_financing,
    "CF_NET_CHANGE": cf_net_change,
    "CF_CASH_RECONCILIATION_DIFF": cf_cash_reconciliation_diff,
}


def check_cash_reconciliation(ctx: Context) -> None:
    """Spec §7: the reconstructed cash flow reconciles with the change in cash.

    ``CF_CASH_RECONCILIATION_DIFF`` equals, by construction, the change of the residual
    ``(A + B + C + D) - (P.A + P.B + P.C + P.D + P.E)`` between the two statements; V-01
    forces it to zero when both sources have zero tolerance. A different value is a bug.
    """
    result = ctx.results["current"]["CF_CASH_RECONCILIATION_DIFF"]
    if result.value is None:
        return
    residuals = []
    for period in ("current", "prior"):
        res = ctx.resolvers[period]
        assets = [res.resolve(code) for code in _BALANCE_ASSETS]
        sources = [res.resolve(code) for code in _BALANCE_SOURCES]
        known = [v for v in (*assets, *sources) if v is not None]
        if len(known) != len(assets) + len(sources):
            raise InvariantViolation("cash reconciliation: components not resolvable")
        residuals.append(sum(known[: len(assets)], ZERO) - sum(known[len(assets) :], ZERO))
    expected = residuals[0] - residuals[1]
    exact = all(tolerance(ctx.resolvers[p].statement) == ZERO for p in ("current", "prior"))
    if result.value != expected or (exact and result.value != ZERO):
        raise InvariantViolation("cash reconciliation difference is not zero")
