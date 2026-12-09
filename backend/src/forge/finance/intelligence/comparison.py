"""Entity comparison (RULES §8, §4.7, FR-INT-03).

For each requested indicator ``M`` and the group in request order, with reference ``r``:

- ``CMP.VALUE:M@<entity_id>``: copy of the engine value, status and reasons (``source =
  engine``, ``ref = [metric:M@<a_e>]``), without an introducing rs reason (the only
  exception to §4.4.5);
- ``CMP.DIFF_REF:M@<entity_id>`` for every ``e != r``: ``V_e - V_r``;
- ``CMP.MEDIAN:M``: median of the available values, ``r`` included, attributed to ``r``.

No score, no ranking, no ordering of entities: the output follows the request order.

Median (§4.7): blocked, not computable or not interpretable members are excluded and appear
only in ``members_excluded``; if ``r`` is blocked the median is ``not_computable`` with the
sole ``analysis_blocked`` on ``r``. ``variant_mismatch`` is checked for every non-blocked
member ``x != r`` (excluded ones too); the duration class (``period_length_differs`` for
``flow``) for every member ``x != r``, blocked ones too: §4.7 exempts only the variants of
blocked members (RULES §21 C-02, C-07).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from forge.finance.engine.model import Status
from forge.finance.intelligence._arith import TWO
from forge.finance.intelligence.comparability import (
    blocked_groups,
    durations_differ,
    input_groups,
    parameter_groups,
    variants_differ,
)
from forge.finance.intelligence.deltas import metric_unit
from forge.finance.intelligence.output import (
    IntelligenceUnit,
    IntelligenceValue,
    build_value,
    metric_input,
)
from forge.finance.intelligence.reasons import (
    IntelligenceReason,
    OrderingContext,
    ReasonCode,
    ReasonGroup,
    analysis_token,
    entity_token,
    metric_token,
    reason,
)
from forge.finance.intelligence.request import Group
from forge.finance.intelligence.view import AnalysisView


def median(values: Sequence[Decimal]) -> Decimal:
    """``x_{(m+1)/2}`` for odd ``m``, ``(x_{m/2} + x_{m/2+1}) / 2`` for even ``m``."""
    ordered = sorted(values)
    count = len(ordered)
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / TWO


def _in_request_order(group: Group, *views: AnalysisView) -> list[AnalysisView]:
    positions = group.positions
    return sorted(views, key=lambda v: positions[v.analysis_id])


def _value_copy(group: Group, view: AnalysisView, metric_id: str) -> IntelligenceValue:
    result = view.metric(metric_id)
    ref = (metric_token(metric_id, view.analysis_id),)
    return IntelligenceValue(
        result_id=f"CMP.VALUE:{metric_id}@{view.entity_id}",
        entity_id=view.entity_id,
        analysis_id=view.analysis_id,
        period_end=view.period_end,
        status=result.status,
        value=result.value,
        unit=IntelligenceUnit(result.unit.value),
        reasons=tuple(IntelligenceReason(r.code, "engine", ref, r.message) for r in result.reasons),
        inputs=(metric_input(view, metric_id),),
    )


def _diff_groups(group: Group, member: AnalysisView, metric_id: str) -> list[ReasonGroup]:
    reference = group.reference
    first, second = _in_request_order(group, member, reference)
    groups = blocked_groups(first, second)
    tokens = [
        metric_token(metric_id, first.analysis_id),
        metric_token(metric_id, second.analysis_id),
    ]
    if variants_differ(first, second, metric_id):
        groups.append(reason(ReasonCode.VARIANT_MISMATCH, tokens))
    if durations_differ(first, second, metric_id):
        groups.append(reason(ReasonCode.PERIOD_LENGTH_DIFFERS, tokens))
    groups += input_groups(first, metric_id) + input_groups(second, metric_id)
    groups += parameter_groups(first, second, metric_id)
    if first.period_end != second.period_end:
        groups.append(
            reason(
                ReasonCode.PERIOD_DIFFERS,
                [entity_token(first.entity_id), entity_token(second.entity_id)],
            )
        )
    return groups


def _median_groups(group: Group, metric_id: str) -> tuple[list[ReasonGroup], list[AnalysisView]]:
    """Reasons of ``CMP.MEDIAN:M`` and the included members, in request order."""
    reference = group.reference
    if reference.blocked:
        return [reason(ReasonCode.ANALYSIS_BLOCKED, [analysis_token(reference.analysis_id)])], []
    groups: list[ReasonGroup] = []
    included: list[AnalysisView] = []
    excluded: list[AnalysisView] = []
    for member in group.views:
        usable = not member.blocked and member.usable(metric_id) is not None
        (included if usable else excluded).append(member)
        if member is reference:
            continue
        first, second = _in_request_order(group, member, reference)
        tokens = [
            metric_token(metric_id, first.analysis_id),
            metric_token(metric_id, second.analysis_id),
        ]
        if not member.blocked and variants_differ(member, reference, metric_id):
            groups.append(reason(ReasonCode.VARIANT_MISMATCH, tokens))
        if durations_differ(member, reference, metric_id):
            groups.append(reason(ReasonCode.PERIOD_LENGTH_DIFFERS, tokens))
        if usable:
            groups += parameter_groups(first, second, metric_id)
    if len(included) < 2:
        groups.append(reason(ReasonCode.INSUFFICIENT_MEMBERS, []))
    if excluded:
        tokens = [entity_token(v.entity_id) for v in excluded]
        groups.append(reason(ReasonCode.MEMBERS_EXCLUDED, tokens))
    for member in included:
        if member.metric(metric_id).status is Status.WARNING:
            groups += input_groups(member, metric_id)
    if len({v.period_end for v in group.views}) > 1:
        tokens = [entity_token(v.entity_id) for v in group.views]
        groups.append(reason(ReasonCode.PERIOD_DIFFERS, tokens))
    return groups, included


def comparison_values(group: Group, metrics: Sequence[str]) -> list[IntelligenceValue]:
    values: list[IntelligenceValue] = []
    reference = group.reference
    for metric_id in metrics:
        ctx = OrderingContext((metric_id,), group.positions, group.entity_positions)
        values += [_value_copy(group, view, metric_id) for view in group.views]
        for member in group.views:
            if member is reference:
                continue

            def difference(e: AnalysisView = member, m: str = metric_id) -> Decimal:
                return e.required(m) - reference.required(m)

            values.append(
                build_value(
                    f"CMP.DIFF_REF:{metric_id}@{member.entity_id}",
                    member,
                    metric_unit(metric_id),
                    _diff_groups(group, member, metric_id),
                    ctx,
                    difference,
                    (metric_input(member, metric_id), metric_input(reference, metric_id)),
                )
            )
        groups, included = _median_groups(group, metric_id)

        def middle(members: list[AnalysisView] = included, m: str = metric_id) -> Decimal:
            return median([v.required(m) for v in members])

        values.append(
            build_value(
                f"CMP.MEDIAN:{metric_id}",
                reference,
                metric_unit(metric_id),
                groups,
                ctx,
                middle,
                tuple(metric_input(v, metric_id) for v in included),
            )
        )
    return values
