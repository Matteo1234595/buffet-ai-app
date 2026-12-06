"""Indicators (spec §8). Current period only."""

from __future__ import annotations

from decimal import Decimal
from typing import Final

from forge.finance.engine import reasons as r
from forge.finance.engine._calc import Calc, Formula, NotComputable
from forge.finance.engine._decimal import DAYS_PER_YEAR, MONTHS_PER_YEAR, ONE, ZERO

_AVG_EQUITY = "patrimonio netto medio"
_AVG_CIN = "capitale investito netto medio"
_REVENUE = "i ricavi"
_CURRENT_LIABILITIES = "le passività correnti"
_EQUITY = "il patrimonio netto"


# --- §8.1 Redditività ------------------------------------------------------------------
def roe(c: Calc) -> Decimal:
    flow = c.one("NET_INCOME")
    base = c.avg("EQUITY")
    return c.divide(c.annualize(flow), base, f"il {_AVG_EQUITY}")


def roi(c: Calc) -> Decimal:
    flow = c.one("EBIT")
    base = c.avg("CIN")
    return c.divide(c.annualize(flow), base, f"il {_AVG_CIN}")


def roa(c: Calc) -> Decimal:
    flow = c.one("EBIT")
    base = c.avg("TOTAL_ASSETS")
    return c.divide(c.annualize(flow), base, "il totale attivo medio")


def roic(c: Calc) -> Decimal:
    flow = c.one("NOPAT")
    base = c.avg("CIN")
    return c.divide(c.annualize(flow), base, f"il {_AVG_CIN}")


def _over_revenue(numerator: str) -> Formula:
    def formula(c: Calc) -> Decimal:
        v = c.fetch(numerator, "REVENUE")
        return c.divide(v[numerator], v["REVENUE"], _REVENUE)

    return formula


def asset_turnover(c: Calc) -> Decimal:
    flow = c.one("REVENUE")
    base = c.avg("CIN")
    return c.divide(c.annualize(flow), base, f"il {_AVG_CIN}")


def cash_conversion(c: Calc) -> Decimal:
    v = c.fetch("CF_OPERATING", "EBITDA")
    return c.divide(v["CF_OPERATING"], v["EBITDA"], "l'EBITDA")


# --- §8.2 Liquidità --------------------------------------------------------------------
def current_ratio(c: Calc) -> Decimal:
    v = c.fetch("CURRENT_ASSETS", "CURRENT_LIABILITIES")
    return c.divide(v["CURRENT_ASSETS"], v["CURRENT_LIABILITIES"], _CURRENT_LIABILITIES)


def quick_ratio(c: Calc) -> Decimal:
    v = c.fetch("LIQ_IMMEDIATE", "LIQ_DEFERRED", "CURRENT_LIABILITIES")
    return c.divide(
        v["LIQ_IMMEDIATE"] + v["LIQ_DEFERRED"], v["CURRENT_LIABILITIES"], _CURRENT_LIABILITIES
    )


def cash_ratio(c: Calc) -> Decimal:
    v = c.fetch("LIQ_IMMEDIATE", "CURRENT_LIABILITIES")
    return c.divide(v["LIQ_IMMEDIATE"], v["CURRENT_LIABILITIES"], _CURRENT_LIABILITIES)


def dso(c: Calc) -> Decimal:
    v = c.fetch("TRADE_RECEIVABLES", "REVENUE")
    vat = c.unit_interval("vat_rate", c.params.vat_rate)
    revenue = c.positive(v["REVENUE"], _REVENUE)
    return v["TRADE_RECEIVABLES"] / (revenue * (ONE + vat)) * c.days_factor()


def dpo(c: Calc) -> Decimal:
    v = c.fetch("TRADE_PAYABLES", "CE.B.6", "CE.B.7", "CE.B.8")
    vat = c.unit_interval("vat_rate", c.params.vat_rate)
    purchases = (v["CE.B.6"] + v["CE.B.7"] + v["CE.B.8"]) * (ONE + vat)
    return c.divide(v["TRADE_PAYABLES"], purchases, "gli acquisti") * c.days_factor()


def dio(c: Calc) -> Decimal:
    v = c.fetch("INVENTORIES", "CE.B.6", "CE.B.11")
    consumption = v["CE.B.6"] + v["CE.B.11"]
    return c.divide(v["INVENTORIES"], consumption, "i consumi di materie") * c.days_factor()


def cash_conversion_cycle(c: Calc) -> Decimal:
    v = c.fetch("DSO", "DIO", "DPO")
    return v["DSO"] + v["DIO"] - v["DPO"]


def cash_runway(c: Calc) -> Decimal:
    v = c.fetch("LIQ_IMMEDIATE", "CF_OPERATING", "CF_INVESTING")
    if v["LIQ_IMMEDIATE"] <= ZERO:
        raise NotComputable(r.non_positive_cash())
    flow = v["CF_OPERATING"] + v["CF_INVESTING"]
    if flow >= ZERO:
        raise NotComputable(r.not_burning_cash())
    months = c.period_days() * MONTHS_PER_YEAR / DAYS_PER_YEAR
    monthly_burn = (ZERO - flow) / months
    return v["LIQ_IMMEDIATE"] / monthly_burn


# --- §8.3 Solidità ---------------------------------------------------------------------
def _ratio(numerator: str, denominator: str, what: str) -> Formula:
    def formula(c: Calc) -> Decimal:
        v = c.fetch(numerator, denominator)
        return c.divide(v[numerator], v[denominator], what)

    return formula


def equity_ratio(c: Calc) -> Decimal:
    v = c.fetch("EQUITY", "TOTAL_ASSETS")
    value = c.divide(v["EQUITY"], v["TOTAL_ASSETS"], "il totale attivo")
    if v["EQUITY"] < ZERO:
        c.warn(r.negative_equity())
    return value


def pfn_ebitda(c: Calc) -> Decimal:
    v = c.fetch("PFN", "EBITDA")
    if v["EBITDA"] == ZERO:
        raise NotComputable(r.zero_denominator("l'EBITDA"))
    if v["EBITDA"] < ZERO:
        c.warn(r.negative_denominator("L'EBITDA"))
    return v["PFN"] / c.annualize(v["EBITDA"])


def fixed_asset_coverage(c: Calc) -> Decimal:
    v = c.fetch("EQUITY", "NONCURRENT_LIABILITIES", "NET_FIXED_ASSETS")
    return c.divide(
        v["EQUITY"] + v["NONCURRENT_LIABILITIES"], v["NET_FIXED_ASSETS"], "l'attivo immobilizzato"
    )


def dscr(c: Calc) -> Decimal:
    variant = c.params.dscr_variant
    if variant == "dscr_forward_12m_budget":
        raise NotComputable(r.requires_forecast_module())
    service = c.params.debt_service
    if service is None:
        raise NotComputable(r.missing_parameter("debt_service"))
    principal = c.param("debt_service.principal", service.principal)
    interest = c.param("debt_service.interest", service.interest)
    if variant == "dscr_historical":
        v = c.fetch("CF_OPERATING", "CF_INVESTING")
        numerator = v["CF_OPERATING"] + v["CF_INVESTING"]
    else:  # dscr_bank_simplified
        c.require_prior()
        v = c.fetch("EBITDA", "CE.20")
        d_ccno = c.delta("CCNO")["CCNO"]
        capex = c.param("maintenance_capex", c.params.maintenance_capex)
        numerator = v["EBITDA"] - v["CE.20"] - d_ccno - capex
    return c.divide(numerator, principal + interest, "il servizio del debito")


# --- §8.4 Efficienza -------------------------------------------------------------------
def working_capital_turnover(c: Calc) -> Decimal:
    flow = c.one("REVENUE")
    base = c.avg("CCNO")
    return c.divide(c.annualize(flow), base, "il capitale circolante netto operativo medio")


# --- §8.5 Valore -----------------------------------------------------------------------
def cost_of_equity(c: Calc) -> Decimal:
    p = c.params
    if p.cost_of_equity is not None:
        return c.param("cost_of_equity", p.cost_of_equity)
    if p.capm is None:
        raise NotComputable(r.missing_parameter("cost_of_equity (o parametri CAPM)"))
    risk_free = c.param("capm.risk_free", p.capm.risk_free)
    beta = c.param("capm.beta", p.capm.beta)
    premium = c.param("capm.market_risk_premium", p.capm.market_risk_premium)
    additional = c.param("capm.additional_premium", p.capm.additional_premium)
    return risk_free + beta * premium + additional


def wacc(c: Calc) -> Decimal:
    p = c.params
    equity_cost = c.one("COST_OF_EQUITY")
    debt_cost = c.param("cost_of_debt", p.cost_of_debt)
    tax = c.unit_interval("wacc_tax_rate", p.wacc_tax_rate)
    if p.target_debt_weight is not None:
        debt_weight = c.unit_interval("target_debt_weight", p.target_debt_weight)
    else:
        v = c.fetch("FIN_DEBT", "EQUITY")
        debt, equity = v["FIN_DEBT"], v["EQUITY"]
        c.positive(equity, _EQUITY)
        capital = c.positive(debt + equity, "la somma di debiti finanziari e patrimonio netto")
        if debt < ZERO:
            raise NotComputable(
                r.invalid_parameter("FIN_DEBT", "i debiti finanziari non possono essere negativi")
            )
        debt_weight = debt / capital
    equity_weight = ONE - debt_weight
    return equity_weight * equity_cost + debt_weight * debt_cost * (ONE - tax)


def roic_wacc_spread(c: Calc) -> Decimal:
    v = c.fetch("ROIC", "WACC")
    c.inherit_annualized("ROIC")  # spec §1.6: exception to §1.8
    return v["ROIC"] - v["WACC"]


def eva(c: Calc) -> Decimal:
    flow = c.one("NOPAT")
    rate = c.one("WACC")
    base = c.positive(c.avg("CIN"), f"il {_AVG_CIN}")
    return c.annualize(flow) - rate * base


def fcff(c: Calc) -> Decimal:
    c.require_prior()
    value = c.one("NOPAT")
    return value - c.delta("CIN")["CIN"]


def fcfe(c: Calc) -> Decimal:
    c.require_prior()
    v = c.fetch("FCFF", "INTEREST_EXPENSE")
    rate = c.unit_interval("nopat_tax_rate", c.params.nopat_tax_rate)
    d_debt = c.delta("FIN_DEBT")["FIN_DEBT"]
    return v["FCFF"] - v["INTEREST_EXPENSE"] * (ONE - rate) + d_debt


FORMULAS: Final[dict[str, Formula]] = {
    "ROE": roe,
    "ROI": roi,
    "ROA": roa,
    "ROIC": roic,
    "ROS": _over_revenue("EBIT"),
    "EBITDA_MARGIN": _over_revenue("EBITDA"),
    "EBIT_MARGIN": _over_revenue("EBIT"),
    "NET_MARGIN": _over_revenue("NET_INCOME"),
    "ASSET_TURNOVER": asset_turnover,
    "CASH_CONVERSION": cash_conversion,
    "CURRENT_RATIO": current_ratio,
    "QUICK_RATIO": quick_ratio,
    "CASH_RATIO": cash_ratio,
    "DSO": dso,
    "DPO": dpo,
    "DIO": dio,
    "CASH_CONVERSION_CYCLE": cash_conversion_cycle,
    "CASH_RUNWAY": cash_runway,
    "LEVERAGE": _ratio("TOTAL_ASSETS", "EQUITY", _EQUITY),
    "DEBT_EQUITY": _ratio("FIN_DEBT", "EQUITY", _EQUITY),
    "DEBT_ASSETS": _ratio("FIN_DEBT", "TOTAL_ASSETS", "il totale attivo"),
    "EQUITY_RATIO": equity_ratio,
    "PFN_EBITDA": pfn_ebitda,
    "PFN_EQUITY": _ratio("PFN", "EQUITY", _EQUITY),
    "ICR": _ratio("EBIT", "INTEREST_EXPENSE", "gli oneri finanziari"),
    "EBITDA_INTEREST_COVER": _ratio("EBITDA", "INTEREST_EXPENSE", "gli oneri finanziari"),
    "FIXED_ASSET_COVERAGE": fixed_asset_coverage,
    "DSCR": dscr,
    "WORKING_CAPITAL_TURNOVER": working_capital_turnover,
    "VALUE_ADDED_PER_PERSONNEL_COST": _ratio("VALUE_ADDED", "CE.B.9", "il costo del personale"),
    "COST_OF_EQUITY": cost_of_equity,
    "WACC": wacc,
    "ROIC_WACC_SPREAD": roic_wacc_spread,
    "EVA": eva,
    "FCFF": fcff,
    "FCFE": fcfe,
}
