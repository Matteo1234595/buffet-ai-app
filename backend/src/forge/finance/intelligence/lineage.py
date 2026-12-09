"""Lineage contract of fs-1.1.0 read by rs-1.0.0 (RULES §3.4).

For ``ROE`` and ``ROA`` in state ``ok`` or ``warning`` the ``inputs`` are exactly, in order:
the flow (``NET_INCOME`` or ``EBIT``, current), the stock (``EQUITY`` or ``TOTAL_ASSETS``,
current), the stock (prior) only with ``average = avg_two_point``, ``param:period_days``
(current); every value is not null. The aggregates behind EBITDA list the resolved values of
their items for the current period. A usable indicator that breaks the contract raises
``InvariantViolation``: a bug or an incompatible formula set, never ``not_computable``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from forge.finance.engine.model import MetricResult, Status
from forge.finance.intelligence._arith import TWO, ZERO
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.view import AnalysisView

AVG_TWO_POINT: Final = "avg_two_point"
CLOSING_ONLY: Final = "closing_only"
PERIOD_DAYS: Final = "param:period_days"
ANNUALIZED: Final = "annualized"
ADJUSTMENT_PREFIX: Final = "param:ebitda_adjustments["

AVERAGED: Final = {"ROE": ("NET_INCOME", "EQUITY"), "ROA": ("EBIT", "TOTAL_ASSETS")}


@dataclass(frozen=True)
class AverageBase:
    """Base of an averaged indicator read from its lineage (RULES §9.1)."""

    average: Decimal  # (prior + current) / 2 with avg_two_point, else current
    annualized: bool
    period_days: Decimal


def _usable(result: MetricResult) -> None:
    if result.status is Status.NOT_COMPUTABLE:
        raise InvariantViolation("lineage requested for a non-computable result")


def _values(result: MetricResult, expected: list[tuple[str, str]]) -> list[Decimal]:
    shape = [(i.ref, i.period) for i in result.inputs]
    if shape != expected:
        raise InvariantViolation("lineage does not match the fs-1.1.0 contract")
    values = [i.value for i in result.inputs]
    present = [v for v in values if v is not None]
    if len(present) != len(values):
        raise InvariantViolation("lineage value missing in a usable result")
    return present


def average_base(view: AnalysisView, metric_id: str) -> AverageBase:
    """``avg(E)`` from ``ROE`` or ``avg(TA)`` from ``ROA``, with the annualization flag."""
    flow, stock = AVERAGED[metric_id]
    result = view.metric(metric_id)
    _usable(result)
    average_variant = result.variants.get("average")
    if average_variant not in {AVG_TWO_POINT, CLOSING_ONLY}:
        raise InvariantViolation("unknown average variant")
    expected = [(flow, "current"), (stock, "current")]
    if average_variant == AVG_TWO_POINT:
        expected.append((stock, "prior"))
    expected.append((PERIOD_DAYS, "current"))
    values = _values(result, expected)
    current = values[1]
    average = (values[2] + current) / TWO if average_variant == AVG_TWO_POINT else current
    annualized = any(reason.code == ANNUALIZED for reason in result.reasons)
    return AverageBase(average, annualized, values[-1])


BRIDGE_PLUS: Final = ("CE.A.1", "CE.A.2", "CE.A.3", "CE.A.4", "CE.A.5")
BRIDGE_MINUS: Final = ("CE.B.6", "CE.B.7", "CE.B.8", "CE.B.9", "CE.B.11", "CE.B.14")
CORE_EXCLUDED: Final = ("CE.A.5", "CE.B.14")
ADJUSTMENTS: Final = "ADJUSTMENTS"
BRIDGE_ITEMS: Final = (*BRIDGE_PLUS, *BRIDGE_MINUS)
"""Order of the weight table of RULES §9.4 (+1 items, then -1 items)."""

_AGGREGATE_INPUTS: Final = {
    "PRODUCTION_VALUE_OPERATING": ("CE.A.1", "CE.A.2", "CE.A.3", "CE.A.4"),
    "EXTERNAL_COSTS": ("CE.B.6", "CE.B.11", "CE.B.7", "CE.B.8"),
    "VALUE_ADDED": ("PRODUCTION_VALUE_OPERATING", "CE.A.5", "EXTERNAL_COSTS", "CE.B.14"),
}
SOURCE_AGGREGATE: Final = {
    **dict.fromkeys(_AGGREGATE_INPUTS["PRODUCTION_VALUE_OPERATING"], "PRODUCTION_VALUE_OPERATING"),
    **dict.fromkeys(_AGGREGATE_INPUTS["EXTERNAL_COSTS"], "EXTERNAL_COSTS"),
    "CE.A.5": "VALUE_ADDED",
    "CE.B.14": "VALUE_ADDED",
    "CE.B.9": "EBITDA",
    ADJUSTMENTS: "EBITDA",
}
"""The aggregate whose lineage holds each item of the bridge."""


@dataclass(frozen=True)
class BridgeItems:
    variant: str
    weights: tuple[tuple[str, int], ...]  # (item, +1/-1) in the order of the weight table
    values: dict[str, Decimal]  # items and, for ebitda_adjusted, ADJUSTMENTS
    ebitda: Decimal


def bridge_weights(variant: str) -> tuple[tuple[str, int], ...]:
    """Weights of RULES §9.4 for an EBITDA variant (ADJUSTMENTS is not an item)."""
    if variant == "ebitda_core":
        return tuple(
            (item, 1 if item in BRIDGE_PLUS else -1)
            for item in BRIDGE_ITEMS
            if item not in CORE_EXCLUDED
        )
    if variant in {"ebitda_reported", "ebitda_adjusted"}:
        return tuple((item, 1 if item in BRIDGE_PLUS else -1) for item in BRIDGE_ITEMS)
    raise InvariantViolation("unknown EBITDA variant")


def ebitda_items(view: AnalysisView) -> BridgeItems:
    """Items of the EBITDA bridge from the lineage of the four aggregates (RULES §9.4)."""
    values: dict[str, Decimal] = {}
    for aggregate, item_refs in _AGGREGATE_INPUTS.items():
        aggregate_result = view.metric(aggregate)
        _usable(aggregate_result)
        item_values = _values(aggregate_result, [(ref, "current") for ref in item_refs])
        for ref, value in zip(item_refs, item_values, strict=True):
            if not ref.startswith("CE."):
                continue
            values[ref] = value
    result = view.metric("EBITDA")
    _usable(result)
    variant = result.variants.get("ebitda", "")
    weights = bridge_weights(variant)
    refs: list[str] = ["VALUE_ADDED", "CE.B.9"]
    if variant == "ebitda_core":
        refs += ["CE.A.5", "CE.B.14"]
    adjustments = list(result.inputs[len(refs) :]) if variant == "ebitda_adjusted" else []
    expected = [(ref, "current") for ref in refs]
    expected += [(f"{ADJUSTMENT_PREFIX}{n}]", "current") for n in range(len(adjustments))]
    if variant == "ebitda_adjusted" and not adjustments:
        raise InvariantViolation("adjusted EBITDA without adjustments")
    read = _values(result, expected)
    values["CE.B.9"] = read[1]
    if variant == "ebitda_adjusted":
        total = ZERO
        for amount in read[len(refs) :]:  # increasing index
            total = total + amount
        values[ADJUSTMENTS] = total
    if result.value is None:  # pragma: no cover - excluded by _usable
        raise InvariantViolation("usable EBITDA without value")
    return BridgeItems(variant, weights, values, result.value)
