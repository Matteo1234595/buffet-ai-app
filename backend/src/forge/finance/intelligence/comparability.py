"""Comparability of engine values across analyses (RULES §4.3, §5.3, §5.4).

- duration: two analyses are comparable for ``flow`` indicators only with the same duration
  class (``AnalysisView.duration_class``);
- variants: the ``variants`` map of the indicator must be identical (keys and values);
- method parameters: transitive closure over the current-period lineage, keeping the
  ``param:<name>`` entries of ``METHOD_PARAMS`` with a non-null value (a null value counts
  as absent, V-09); prior-period inputs are not followed (AR-22);
- previous version: ``prior_snapshot_id`` of ``a_t``, when not null, must be the
  ``current_snapshot_id`` of ``a_{t-1}``.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from forge.finance.engine.model import Status
from forge.finance.engine.registry import REGISTRY
from forge.finance.intelligence.reasons import (
    ReasonCode,
    ReasonGroup,
    analysis_token,
    metric_token,
    param_token,
    reason,
)
from forge.finance.intelligence.tables import METHOD_PARAMS, MetricClass, metric_class
from forge.finance.intelligence.view import AnalysisView, not_interpretable

PARAM = "param:"


def method_params(view: AnalysisView, metric_id: str) -> dict[str, Decimal]:
    """Method parameters of ``metric_id`` in ``view`` (RULES §5.4, review R-05)."""
    found: dict[str, Decimal] = {}
    visited = {metric_id}
    pending = [metric_id]
    while pending:
        for item in view.metric(pending.pop()).inputs:
            if item.period != "current":
                continue
            if item.ref.startswith(PARAM):
                name = item.ref.removeprefix(PARAM)
                if name in METHOD_PARAMS and item.value is not None:
                    found[name] = item.value
            elif item.ref in REGISTRY and item.ref not in visited:
                visited.add(item.ref)
                pending.append(item.ref)
    return found


def differing_params(a: AnalysisView, b: AnalysisView, metric_id: str) -> tuple[str, ...]:
    """Names present in one map only or with values not numerically equal, sorted."""
    left, right = method_params(a, metric_id), method_params(b, metric_id)
    names = set(left) | set(right)
    return tuple(sorted(n for n in names if left.get(n) != right.get(n)))


def variants_differ(a: AnalysisView, b: AnalysisView, metric_id: str) -> bool:
    return dict(a.metric(metric_id).variants) != dict(b.metric(metric_id).variants)


def durations_differ(a: AnalysisView, b: AnalysisView, metric_id: str) -> bool:
    """Only ``flow`` indicators need an equivalent duration (RULES §5.2, §5.3)."""
    return metric_class(metric_id) is MetricClass.FLOW and a.duration_class != b.duration_class


def input_groups(view: AnalysisView, metric_id: str) -> list[ReasonGroup]:
    """``input_not_computable``, ``input_not_interpretable`` or ``input_warning``."""
    result = view.metric(metric_id)
    ref = [metric_token(metric_id, view.analysis_id)]
    if result.status is Status.NOT_COMPUTABLE:
        return [reason(ReasonCode.INPUT_NOT_COMPUTABLE, ref, result.reasons)]
    if not_interpretable(result):
        return [reason(ReasonCode.INPUT_NOT_INTERPRETABLE, ref)]
    if result.status is Status.WARNING:
        return [reason(ReasonCode.INPUT_WARNING, ref, result.reasons)]
    return []


def blocking_inputs(view: AnalysisView, metric_ids: Iterable[str]) -> list[ReasonGroup]:
    return [g for m in metric_ids for g in input_groups(view, m) if g.blocking]


def warning_inputs(view: AnalysisView, metric_ids: Iterable[str]) -> list[ReasonGroup]:
    return [g for m in metric_ids for g in input_groups(view, m) if not g.blocking]


def blocked_groups(*views: AnalysisView) -> list[ReasonGroup]:
    return [
        reason(ReasonCode.ANALYSIS_BLOCKED, [analysis_token(v.analysis_id)])
        for v in views
        if v.blocked
    ]


def ordered_pair_tokens(first: AnalysisView, second: AnalysisView, metric_id: str) -> list[str]:
    """``[m(first), m(second)]``: the caller passes the pair in chronological or request
    order (RULES §4.5)."""
    return [metric_token(metric_id, first.analysis_id), metric_token(metric_id, second.analysis_id)]


def variant_groups(first: AnalysisView, second: AnalysisView, metric_id: str) -> list[ReasonGroup]:
    tokens = ordered_pair_tokens(first, second, metric_id)
    groups = []
    if variants_differ(first, second, metric_id):
        groups.append(reason(ReasonCode.VARIANT_MISMATCH, tokens))
    if durations_differ(first, second, metric_id):
        groups.append(reason(ReasonCode.PERIOD_LENGTH_DIFFERS, tokens))
    return groups


def parameter_groups(
    first: AnalysisView, second: AnalysisView, metric_id: str
) -> list[ReasonGroup]:
    names = differing_params(first, second, metric_id)
    if not names:
        return []
    tokens = ordered_pair_tokens(first, second, metric_id) + [param_token(n) for n in names]
    return [reason(ReasonCode.PARAMETER_DIFFERS, tokens)]


def prior_snapshot_groups(previous: AnalysisView, current: AnalysisView) -> list[ReasonGroup]:
    """RULES §5.4: no warning when ``prior_snapshot_id`` is null (review R-15)."""
    prior = current.prior_snapshot_id
    if prior is None or prior == previous.current_snapshot_id:
        return []
    return [reason(ReasonCode.PRIOR_SNAPSHOT_DIFFERS, [analysis_token(current.analysis_id)])]


def pair_groups(
    previous: AnalysisView,
    current: AnalysisView,
    inputs: Iterable[str],
) -> list[ReasonGroup]:
    """Every reason of a pair of consecutive years for a result with declared ``inputs``.

    Blocked analyses; then, for each declared input, variants, duration, availability in both
    years and method parameters (RULES §4.6, §4.7, §21 C-05); then the previous version
    (RULES §6, §9.4, §9.5, §21 C-09). The precedence filter of ``finalize`` keeps what
    applies."""
    groups = blocked_groups(previous, current)
    for metric_id in inputs:
        groups += variant_groups(previous, current, metric_id)
        groups += input_groups(previous, metric_id) + input_groups(current, metric_id)
        groups += parameter_groups(previous, current, metric_id)
    groups += prior_snapshot_groups(previous, current)
    return groups
