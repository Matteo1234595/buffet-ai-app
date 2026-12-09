"""Output schema of ``intelligence_value`` (RULES §15.1) and its canonical order (§16.6).

Persistence is M2b.4: here the rows are frozen dataclasses with a canonical dict form.
``value_exact`` is the fixed-point text of the Decimal value (no rounding), None when the
status is ``not_computable``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final, Literal

from forge.finance.engine.model import Status
from forge.finance.intelligence._arith import canonical, context, exact_text
from forge.finance.intelligence.lineage import ADJUSTMENTS, BRIDGE_ITEMS
from forge.finance.intelligence.reasons import (
    IntelligenceReason,
    OrderingContext,
    ReasonGroup,
    finalize,
)
from forge.finance.intelligence.view import AnalysisView


class IntelligenceUnit(StrEnum):
    """Units of the engine plus ``count`` (RULES §2.5)."""

    EUR = "eur"
    RATIO = "ratio"
    MULTIPLE = "multiple"
    DAYS = "days"
    MONTHS = "months"
    COUNT = "count"


@dataclass(frozen=True)
class ValueInput:
    """One value read by a result: an engine indicator or a derived value of rs."""

    kind: Literal["metric", "result"]
    analysis_id: str
    ref_id: str  # metric_id or result_id
    value: Decimal | None

    def as_dict(self) -> dict[str, object]:
        key = "metric_id" if self.kind == "metric" else "result_id"
        return {
            "kind": self.kind,
            "analysis_id": self.analysis_id,
            key: self.ref_id,
            "value_exact": None if self.value is None else exact_text(self.value),
        }


def metric_input(view: AnalysisView, metric_id: str) -> ValueInput:
    return ValueInput("metric", view.analysis_id, metric_id, view.metric(metric_id).value)


@dataclass(frozen=True)
class IntelligenceValue:
    result_id: str
    entity_id: str
    analysis_id: str
    period_end: date
    status: Status
    value: Decimal | None
    unit: IntelligenceUnit
    reasons: tuple[IntelligenceReason, ...]
    inputs: tuple[ValueInput, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "entity_id": self.entity_id,
            "analysis_id": self.analysis_id,
            "period_end": self.period_end.isoformat(),
            "status": self.status.value,
            "value_exact": None if self.value is None else exact_text(self.value),
            "unit": self.unit.value,
            "reasons": [r.as_dict() for r in self.reasons],
            "inputs": [i.as_dict() for i in self.inputs],
        }


def build_value(  # noqa: PLR0917 - every field of §15.1 has a source
    result_id: str,
    attributed_to: AnalysisView,
    unit: IntelligenceUnit,
    groups: Iterable[ReasonGroup],
    ctx: OrderingContext,
    compute: Callable[[], Decimal],
    inputs: Sequence[ValueInput] = (),
) -> IntelligenceValue:
    """Finalize the reasons; compute the value only when no blocking reason remains."""
    outcome = finalize(groups, ctx)
    value: Decimal | None
    if outcome.blocked:
        status, value = Status.NOT_COMPUTABLE, None
    else:
        with context():
            value = canonical(compute())
        status = Status.WARNING if outcome.reasons else Status.OK
    return IntelligenceValue(
        result_id=result_id,
        entity_id=attributed_to.entity_id,
        analysis_id=attributed_to.analysis_id,
        period_end=attributed_to.period_end,
        status=status,
        value=value,
        unit=unit,
        reasons=outcome.reasons,
        inputs=tuple(inputs),
    )


# --- canonical order of the values (RULES §16.6) -----------------------------------------
FAMILIES: Final = (
    "DELTA_ABS",
    "DELTA_REL",
    "TREND.SLOPE",
    "TREND.WORSENING_RUN",
    "CMP.VALUE",
    "CMP.DIFF_REF",
    "CMP.MEDIAN",
    "DUPONT3",
    "DUPONT5",
    "ROI2",
    "BRIDGE",
    "VOLMARGIN",
    "SHAPLEY.DUPONT3",
    "SHAPLEY.DUPONT5",
    "SHAPLEY.ROI2",
)
COMPONENTS: Final = {
    "DUPONT3": ("NM", "AT", "EM", "CHECK"),
    "DUPONT5": ("TAX_BURDEN", "INTEREST_BURDEN", "EBIT_MARGIN", "AT", "EM", "CHECK"),
    "ROI2": ("ROS", "CIN_TURNOVER", "CHECK"),
    "BRIDGE": (*BRIDGE_ITEMS, ADJUSTMENTS, "RESIDUAL"),
    "VOLMARGIN": ("VOLUME", "MARGIN", "RESIDUAL"),
    "SHAPLEY.DUPONT3": ("NM", "AT", "EM", "RESIDUAL"),
    "SHAPLEY.DUPONT5": ("TAX_BURDEN", "INTEREST_BURDEN", "EBIT_MARGIN", "AT", "EM", "RESIDUAL"),
    "SHAPLEY.ROI2": ("ROS", "CIN_TURNOVER", "RESIDUAL"),
}
_METRIC_FAMILIES: Final = FAMILIES[:7]  # "<family>:<M>" (CMP.VALUE/DIFF_REF: "@<entity>")


def _parse(result_id: str) -> tuple[str, str | None, str | None]:
    """``(family, metric, component)`` of a result id."""
    for family in _METRIC_FAMILIES:
        if result_id.startswith(f"{family}:"):
            metric = result_id.removeprefix(f"{family}:").partition("@")[0]
            return family, metric, None
    if result_id.startswith("BRIDGE:"):
        return "BRIDGE", None, result_id.removeprefix("BRIDGE:")
    family, _, component = result_id.rpartition(".")
    if family in COMPONENTS:
        return family, None, component
    raise ValueError("unknown result id")


def value_sort_key(
    value: IntelligenceValue, metrics: Sequence[str], positions: Mapping[str, int]
) -> tuple[int, int, int, int]:
    """Family, position of ``M`` in the request, component, attributed analysis."""
    family, metric, component = _parse(value.result_id)
    metric_position = metrics.index(metric) if metric is not None else 0
    component_position = COMPONENTS[family].index(component) if component is not None else 0
    return (
        FAMILIES.index(family),
        metric_position,
        component_position,
        positions[value.analysis_id],
    )


def sort_values(
    values: Iterable[IntelligenceValue], metrics: Sequence[str], positions: Mapping[str, int]
) -> tuple[IntelligenceValue, ...]:
    return tuple(sorted(values, key=lambda v: value_sort_key(v, metrics, positions)))


def canonical_json(payload: object) -> bytes:
    """Sorted keys, compact separators, UTF-8 without escaping non-ASCII (RULES §16.6)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def results_hash(
    values: Sequence[IntelligenceValue], evaluations: Sequence[Mapping[str, Any]] = ()
) -> str:
    """SHA-256 of ``{"evaluations": [...], "values": [...]}``; ``values`` already in the
    canonical order, ``evaluations`` in the §15.2 form and order (M2b.2)."""
    payload = {
        "evaluations": [dict(e) for e in evaluations],
        "values": [v.as_dict() for v in values],
    }
    return hashlib.sha256(canonical_json(payload)).hexdigest()
