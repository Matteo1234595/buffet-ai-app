"""Year-over-year deltas (RULES §6, FR-INT-01).

For every requested indicator ``M`` and ``t = 1 ... T-1``:

- ``DELTA_ABS:M = V_t - V_{t-1}`` (unit of ``M``);
- ``DELTA_REL:M = (V_t - V_{t-1}) / V_{t-1}`` (``ratio``), ``non_positive_base`` if
  ``V_{t-1} <= 0``.

Reasons per pair (§4.7): ``analysis_blocked`` per blocked analysis; ``variant_mismatch`` and
``period_length_differs`` on ``[m(a_{t-1}), m(a_t)]``; ``input_not_computable``,
``input_not_interpretable`` and ``input_warning`` per analysis; ``parameter_differs`` with the
differing ``param:`` tokens; ``prior_snapshot_differs`` on ``[analysis:a_t]``. Results are
attributed to the entity and to ``a_t``.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise

from forge.finance.engine.registry import REGISTRY
from forge.finance.intelligence._arith import ZERO
from forge.finance.intelligence.comparability import pair_groups
from forge.finance.intelligence.output import (
    IntelligenceUnit,
    IntelligenceValue,
    build_value,
    metric_input,
)
from forge.finance.intelligence.reasons import (
    OrderingContext,
    ReasonCode,
    ReasonGroup,
    metric_token,
    reason,
)
from forge.finance.intelligence.request import Series
from forge.finance.intelligence.view import AnalysisView


def metric_unit(metric_id: str) -> IntelligenceUnit:
    return IntelligenceUnit(REGISTRY[metric_id].unit.value)


def delta_groups(
    previous: AnalysisView, current: AnalysisView, metric_id: str
) -> list[ReasonGroup]:
    """Reasons of ``DELTA_ABS:M`` for one pair, before the precedence filter."""
    return pair_groups(previous, current, (metric_id,))


def delta_values(series: Series, metrics: Sequence[str]) -> list[IntelligenceValue]:
    values: list[IntelligenceValue] = []
    views = series.views
    for metric_id in metrics:
        ctx = OrderingContext((metric_id,), series.positions)
        for previous, current in pairwise(views):
            groups = delta_groups(previous, current, metric_id)
            inputs = (metric_input(previous, metric_id), metric_input(current, metric_id))

            def absolute(
                p: AnalysisView = previous, c: AnalysisView = current, m: str = metric_id
            ) -> Decimal:
                return c.required(m) - p.required(m)

            values.append(
                build_value(
                    f"DELTA_ABS:{metric_id}",
                    current,
                    metric_unit(metric_id),
                    groups,
                    ctx,
                    absolute,
                    inputs,
                )
            )
            base = previous.usable(metric_id)
            relative_groups = list(groups)
            if base is not None and base <= ZERO:
                relative_groups.append(
                    reason(
                        ReasonCode.NON_POSITIVE_BASE,
                        [metric_token(metric_id, previous.analysis_id)],
                    )
                )

            def relative(
                p: AnalysisView = previous, c: AnalysisView = current, m: str = metric_id
            ) -> Decimal:
                return (c.required(m) - p.required(m)) / p.required(m)

            values.append(
                build_value(
                    f"DELTA_REL:{metric_id}",
                    current,
                    IntelligenceUnit.RATIO,
                    relative_groups,
                    ctx,
                    relative,
                    inputs,
                )
            )
    return values
