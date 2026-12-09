"""Normative tables of rs-1.0.0 used by comparisons and decompositions.

- compatible formula sets with their registry digest (RULES §3.3, V-16);
- metric classes (§5.2) and method parameters (§5.4);
- declared inputs per result family, for the ordering of reasons (§4.6);
- reading directions (§11): a declared reading convention, not a judgement (AR-02).
"""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType
from typing import Final

from forge.finance.engine.registry import REGISTRY

COMPATIBLE_FORMULA_SETS: Final = MappingProxyType(
    {"fs-1.1.0": "1fbb1c84be6c23c9ee82f308166e9308c5aa95ab3218790a3a1ef9bf7d189dbf"}
)
"""Formula set label -> registry digest frozen by rs-1.0.0 (RULES §3.3).

Written here on purpose and not read from the engine: a change of the engine registry must
make analyses incompatible until a new rule set declares the new digest (RULES §16)."""


class MetricClass(StrEnum):
    FLOW = "flow"
    STOCK = "stock"
    NORMALIZED = "normalized"


FLOW_METRICS: Final = (
    "REVENUE",
    "PRODUCTION_VALUE_OPERATING",
    "EXTERNAL_COSTS",
    "VALUE_ADDED",
    "EBITDA",
    "EBIT",
    "INTEREST_EXPENSE",
    "PRE_TAX_INCOME",
    "NET_INCOME",
    "D_AND_A",
    "NOPAT",
    "CF_OPERATING",
    "CF_INVESTING",
    "CF_FINANCING",
    "CF_NET_CHANGE",
    "CF_CASH_RECONCILIATION_DIFF",
    "FCFF",
    "FCFE",
)
STOCK_METRICS: Final = (
    "TOTAL_ASSETS",
    "LIQ_IMMEDIATE",
    "LIQ_DEFERRED",
    "INVENTORIES",
    "CURRENT_ASSETS",
    "NET_FIXED_ASSETS",
    "CURRENT_LIABILITIES",
    "NONCURRENT_LIABILITIES",
    "EQUITY",
    "CCN",
    "CASH",
    "CURRENT_FIN_ASSETS",
    "FIN_DEBT",
    "PFN",
    "QUASI_EQUITY",
    "TRADE_RECEIVABLES",
    "TRADE_PAYABLES",
    "OPERATING_PAYABLES",
    "CCNO",
    "CIN",
)


def metric_class(metric_id: str) -> MetricClass:
    """RULES §5.2: flow, stock (EUR ids of fs-1.1.0 §5 - §6) or normalized (all others)."""
    if metric_id in FLOW_METRICS:
        return MetricClass.FLOW
    if metric_id in STOCK_METRICS:
        return MetricClass.STOCK
    return MetricClass.NORMALIZED


METHOD_PARAMS: Final = frozenset(
    {
        "vat_rate",
        "nopat_tax_rate",
        "cost_of_equity",
        "capm.risk_free",
        "capm.beta",
        "capm.market_risk_premium",
        "capm.additional_premium",
        "cost_of_debt",
        "wacc_tax_rate",
        "target_debt_weight",
    }
)
"""Method parameters compared by ``parameter_differs`` (RULES §5.4)."""


class Direction(StrEnum):
    HIGHER_IS_FAVOURABLE = "higher_is_favourable"
    LOWER_IS_FAVOURABLE = "lower_is_favourable"


_HIGHER: Final = (
    "ROE",
    "ROI",
    "ROA",
    "ROIC",
    "ROS",
    "EBITDA_MARGIN",
    "EBIT_MARGIN",
    "NET_MARGIN",
    "CURRENT_RATIO",
    "QUICK_RATIO",
    "CASH_RATIO",
    "EQUITY_RATIO",
    "ICR",
    "EBITDA_INTEREST_COVER",
    "DSCR",
    "CASH_RUNWAY",
    "REVENUE",
    "VALUE_ADDED",
    "EBITDA",
    "EBIT",
    "EQUITY",
)
_LOWER: Final = (
    "PFN_EBITDA",
    "PFN_EQUITY",
    "LEVERAGE",
    "DEBT_EQUITY",
    "DSO",
    "DIO",
    "CASH_CONVERSION_CYCLE",
    "FIN_DEBT",
    "PFN",
)
DIRECTIONS: Final = MappingProxyType(
    {
        **dict.fromkeys(_HIGHER, Direction.HIGHER_IS_FAVOURABLE),
        **dict.fromkeys(_LOWER, Direction.LOWER_IS_FAVOURABLE),
    }
)
"""RULES §11: reading direction; metrics not listed have none (DPO excluded, AR-02)."""

DUPONT3_INPUTS: Final = ("ROE", "ROA", "NET_MARGIN", "REVENUE")
DUPONT5_INPUTS: Final = (*DUPONT3_INPUTS, "PRE_TAX_INCOME", "EBIT", "EBIT_MARGIN")
ROI2_INPUTS: Final = ("ROI", "ROS", "ASSET_TURNOVER")
BRIDGE_INPUTS: Final = ("EBITDA",)
VOLMARGIN_INPUTS: Final = ("EBITDA", "REVENUE", "EBITDA_MARGIN")
"""Declared inputs per result family (RULES §4.6); ``DELTA_*``, ``TREND.*``, ``CMP.*`` use
``(M,)``."""

if not set(FLOW_METRICS) | set(STOCK_METRICS) | set(DIRECTIONS) <= set(REGISTRY):
    raise RuntimeError("rs-1.0.0 tables name an id outside the formula set")  # pragma: no cover
