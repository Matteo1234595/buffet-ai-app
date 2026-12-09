"""Entry points: compute the ``intelligence_value`` rows of a run (RULES §1.2, §5 - §10).

``execute(raw_request, views)`` validates the request (§5.5 - §5.6), builds the series or the
group, computes the values and returns them in the canonical order of §16.6 with the
canonical request, ``request_hash`` and ``results_hash``. ``views`` are the analyses loaded by
the persistence layer after the access checks, keyed by ``analysis_id``.

``alert_evaluation`` needs the rule registry and the policies of M2b.2: here it is parsed
(§5.5) but not executed (``NotImplementedError``, declared, never a silent empty result).
Readings of the spec: RULES §21 is the only normative list.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

from forge.finance.intelligence.comparison import comparison_values
from forge.finance.intelligence.decomposition import (
    FactorSet,
    bridge_values,
    dupont3,
    dupont5,
    factor_values,
    roi2,
    volmargin_values,
)
from forge.finance.intelligence.deltas import delta_values
from forge.finance.intelligence.output import (
    IntelligenceValue,
    results_hash,
    sort_values,
)
from forge.finance.intelligence.request import (
    Decomposition,
    Group,
    IntelligenceRequest,
    Kind,
    Series,
    build_group,
    build_series,
    canonical_request,
    lookup,
    parse_request,
    request_hash,
)
from forge.finance.intelligence.shapley import shapley_values
from forge.finance.intelligence.trend import trend_values
from forge.finance.intelligence.view import AnalysisView

_FACTOR_SETS = {
    Decomposition.DUPONT3: dupont3,
    Decomposition.DUPONT5: dupont5,
    Decomposition.ROI2: roi2,
}


def run_trend(series: Series, metrics: Sequence[str]) -> tuple[IntelligenceValue, ...]:
    """§6 deltas (``T >= 2``) and §7 trend (``T >= 3``, else ``insufficient_history``)."""
    values = delta_values(series, metrics) + trend_values(series, metrics)
    return sort_values(values, metrics, series.positions)


def run_decomposition(
    series: Series, decompositions: Sequence[Decomposition]
) -> tuple[IntelligenceValue, ...]:
    """§9 per analysis; bridges and Shapley per consecutive pair (none with ``T = 1``)."""
    positions = series.positions
    values: list[IntelligenceValue] = []
    pairs = list(pairwise(series.views))
    for decomposition in decompositions:
        builder = _FACTOR_SETS.get(decomposition)
        if builder is not None:
            sets: list[FactorSet] = [builder(view) for view in series.views]
            for factor_set in sets:
                values += factor_values(factor_set, positions)
            for before, after in pairwise(sets):
                values += shapley_values(before, after, positions)
        elif decomposition is Decomposition.BRIDGE:
            for previous, current in pairs:
                values += bridge_values(previous, current, positions)
        else:
            for previous, current in pairs:
                values += volmargin_values(previous, current, positions)
    return sort_values(values, (), positions)


def run_comparison(group: Group, metrics: Sequence[str]) -> tuple[IntelligenceValue, ...]:
    """§8 side by side, differences from the reference and median, in request order."""
    return sort_values(comparison_values(group, metrics), metrics, group.positions)


@dataclass(frozen=True)
class RunResult:
    request: IntelligenceRequest
    canonical_request: Mapping[str, object]
    request_hash: str
    values: tuple[IntelligenceValue, ...]
    results_hash: str


def execute(raw_request: object, views: Mapping[str, AnalysisView]) -> RunResult:
    request = parse_request(raw_request)
    loaded = lookup(request.analysis_ids, views)
    values: tuple[IntelligenceValue, ...]
    if request.kind is Kind.ENTITY_COMPARISON:
        if request.reference_entity_id is None:  # pragma: no cover - parse_request guards
            raise RuntimeError("comparison without reference")
        group = build_group(loaded, request.reference_entity_id)
        ordered = [v.analysis_id for v in group.views]
        values = run_comparison(group, request.metrics)
    else:
        series = build_series(loaded)
        ordered = [v.analysis_id for v in series.views]
        if request.kind is Kind.TREND:
            values = run_trend(series, request.metrics)
        elif request.kind is Kind.DECOMPOSITION:
            values = run_decomposition(series, request.decompositions)
        else:
            raise NotImplementedError("alert_evaluation needs the rule registry (M2b.2)")
    canonical = canonical_request(request, ordered)
    return RunResult(
        request=request,
        canonical_request=canonical,
        request_hash=request_hash(canonical),
        values=values,
        results_hash=results_hash(values),
    )
