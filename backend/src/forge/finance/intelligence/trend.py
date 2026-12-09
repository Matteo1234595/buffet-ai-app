"""Trend over a series (RULES §7, FR-INT-02).

- ``TREND.SLOPE:M``: least-squares slope ``b = 6 x sum_t (2t - T + 1) x V_t / (T x (T^2 - 1))``,
  sum for increasing ``t``, the product ``6 x sum`` before the single division by the
  integer ``T x (T^2 - 1)``; unit of ``M`` (per year).
- ``TREND.WORSENING_RUN:M`` (only for the ``M`` of §11): consecutive deltas, backwards from
  ``t = T-1``, that are worsening in the declared reading direction; stops at the first
  delta that is not; unit ``count``.

With ``T = 2`` both are ``not_computable`` [``insufficient_history`` on ``analysis:a_1``]
while the deltas of §6 are still computed. With ``T >= 3`` the reasons are the union of the
reasons of ``DELTA_ABS:M`` of every pair, filtered, de-duplicated and ordered (§4.4, §4.7).
Results are attributed to the last analysis ``a_{T-1}`` (V-03). No projection: the slope
describes the past only (§17).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise

from forge.finance.intelligence._arith import ZERO
from forge.finance.intelligence.deltas import delta_groups, metric_unit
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
    analysis_token,
    reason,
)
from forge.finance.intelligence.request import Series
from forge.finance.intelligence.tables import DIRECTIONS, Direction

MIN_TREND = 3


def slope(values: Sequence[Decimal]) -> Decimal:
    """RULES §7: OLS slope of ``V_t`` on ``t = 0 ... T-1`` (caller sets the context)."""
    count = len(values)
    total = ZERO
    for t, value in enumerate(values):
        total = total + Decimal(2 * t - count + 1) * value
    return Decimal(6) * total / Decimal(count * (count * count - 1))


def is_worsening(delta: Decimal, direction: Direction) -> bool:
    """RULES §11: ``delta < 0`` for higher-is-favourable, ``delta > 0`` otherwise."""
    if direction is Direction.HIGHER_IS_FAVOURABLE:
        return delta < ZERO
    return delta > ZERO


def worsening_run(values: Sequence[Decimal], direction: Direction) -> int:
    run = 0
    for t in range(len(values) - 1, 0, -1):
        if not is_worsening(values[t] - values[t - 1], direction):
            break
        run += 1
    return run


def trend_values(series: Series, metrics: Sequence[str]) -> list[IntelligenceValue]:
    views = series.views
    last = views[-1]
    values: list[IntelligenceValue] = []
    for metric_id in metrics:
        ctx = OrderingContext((metric_id,), series.positions)
        groups: list[ReasonGroup]
        if len(views) < MIN_TREND:
            groups = [reason(ReasonCode.INSUFFICIENT_HISTORY, [analysis_token(last.analysis_id)])]
        else:
            groups = [
                g
                for previous, current in pairwise(views)
                for g in delta_groups(previous, current, metric_id)
            ]
        inputs = tuple(metric_input(v, metric_id) for v in views)

        def compute_slope(m: str = metric_id) -> Decimal:
            return slope([v.required(m) for v in views])

        values.append(
            build_value(
                f"TREND.SLOPE:{metric_id}",
                last,
                metric_unit(metric_id),
                groups,
                ctx,
                compute_slope,
                inputs,
            )
        )
        direction = DIRECTIONS.get(metric_id)
        if direction is not None:

            def compute_run(m: str = metric_id, d: Direction = direction) -> Decimal:
                return Decimal(worsening_run([v.required(m) for v in views], d))

            values.append(
                build_value(
                    f"TREND.WORSENING_RUN:{metric_id}",
                    last,
                    IntelligenceUnit.COUNT,
                    groups,
                    ctx,
                    compute_run,
                    inputs,
                )
            )
    return values
