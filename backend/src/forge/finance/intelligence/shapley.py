"""Shapley attribution of the change of a decomposed indicator (RULES §10).

``V = x_1 x ... x x_n``; ``x0`` are the factors of ``t-1``, ``x1`` those of ``t``. For each
factor ``i`` (normative Decimal computation, §10.2):

- ``acc = 0``; for ``mask = 0 ... 2^n - 1`` without bit ``i``:
  ``acc = acc + c(|S|) x (v(S u {i}) - v(S))`` with ``c(s) = s! (n - s - 1)!`` exact;
- ``phi_i = acc / n!`` (one division), canonicalised.

``RESIDUAL = (V_t - V_{t-1}) - (phi_1 + ... + phi_n)`` with the engine values of ``V``;
``|RESIDUAL| <= TOL(M) + |CHECK_{t-1}| + |CHECK_t|``, ``M = max(|V_{t-1}|, |V_t|,
max_S |v(S)|)``, else ``InvariantViolation`` (§10.3.5, review R-17).

Reasons (§10.2): blocking = union of the blocking reasons of the factors in both years and
``variant_mismatch`` of the base indicators; every ``phi_i`` carries the pair warnings
(``parameter_differs`` of the base indicators, ``prior_snapshot_differs``) and the warnings
of factor ``i`` in both years; ``RESIDUAL`` carries only the pair warnings.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Final

from forge.finance.intelligence._arith import ZERO, canonical, context, tolerance
from forge.finance.intelligence.comparability import (
    parameter_groups,
    prior_snapshot_groups,
    variant_groups,
)
from forge.finance.intelligence.decomposition import RESIDUAL, FactorSet
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.output import (
    IntelligenceUnit,
    IntelligenceValue,
    build_value,
    metric_input,
)
from forge.finance.intelligence.reasons import OrderingContext, ReasonGroup

BASE_INDICATORS: Final = {
    "DUPONT3": ("ROE", "ROA"),
    "DUPONT5": ("ROE", "ROA"),
    "ROI2": ("ROI", "ROS", "ASSET_TURNOVER"),
}


def factorial(n: int) -> int:
    """Exact integer factorial (no ``math``: the package imports no numeric library)."""
    result = 1
    for k in range(2, n + 1):
        result *= k
    return result


def coalition_value(x0: Sequence[Decimal], x1: Sequence[Decimal], mask: int) -> Decimal:
    """``v(S)``: product, in the declared order, of ``x1_j`` for ``j`` in ``S``, else ``x0_j``."""
    factors = [x1[j] if mask >> j & 1 else x0[j] for j in range(len(x0))]
    result = factors[0]
    for value in factors[1:]:
        result = result * value
    return result


def shapley(x0: Sequence[Decimal], x1: Sequence[Decimal]) -> tuple[Decimal, ...]:
    """Contributions ``phi_i`` of RULES §10.2 (the caller sets the engine context)."""
    n = len(x0)
    if n == 0 or len(x1) != n:
        raise ValueError("two non-empty factor vectors of the same length")
    weights = [factorial(s) * factorial(n - s - 1) for s in range(n)]
    total = Decimal(factorial(n))
    contributions = []
    for i in range(n):
        acc = ZERO
        for mask in range(1 << n):
            if mask >> i & 1:
                continue
            gain = coalition_value(x0, x1, mask | 1 << i) - coalition_value(x0, x1, mask)
            acc = acc + Decimal(weights[mask.bit_count()]) * gain
        contributions.append(canonical(acc / total))
    return tuple(contributions)


def coalition_scale(x0: Sequence[Decimal], x1: Sequence[Decimal]) -> Decimal:
    """``max_S |v(S)|`` over every coalition."""
    return max(abs(coalition_value(x0, x1, mask)) for mask in range(1 << len(x0)))


def shapley_values(
    before: FactorSet, after: FactorSet, positions: Mapping[str, int]
) -> list[IntelligenceValue]:
    """``SHAPLEY.<decomposition>.<factor>`` and ``.RESIDUAL`` for one pair (RULES §10.2)."""
    previous, current = before.view, after.view
    bases = BASE_INDICATORS[after.name]
    blocking: list[ReasonGroup] = [*before.blocking, *after.blocking]
    pair_warnings: list[ReasonGroup] = []
    for base in bases:
        blocking += variant_groups(previous, current, base)
        pair_warnings += parameter_groups(previous, current, base)
    pair_warnings += prior_snapshot_groups(previous, current)
    computed: dict[str, Decimal] = {}
    if not blocking:
        with context():
            x0, x1 = before.factor_values(), after.factor_values()
            for factor, phi in zip(after.factors, shapley(x0, x1), strict=True):
                computed[factor] = phi
            v0, v1 = previous.required(after.target), current.required(after.target)
            total = ZERO
            for factor in after.factors:
                total = total + computed[factor]
            residual = canonical((v1 - v0) - total)
            scale = max(abs(v0), abs(v1), coalition_scale(x0, x1))
            bound = tolerance(scale) + abs(before.values["CHECK"]) + abs(after.values["CHECK"])
            if abs(residual) > bound:
                raise InvariantViolation("Shapley residual outside the tolerance")
            computed[RESIDUAL] = residual
    ctx = OrderingContext(after.declared_inputs, positions)
    unit = IntelligenceUnit(current.metric(after.target).unit.value)
    inputs = (
        metric_input(previous, after.target),
        metric_input(current, after.target),
        *(before.result_input(f) for f in before.factors),
        *(after.result_input(f) for f in after.factors),
    )
    values = []
    for component in (*after.factors, RESIDUAL):
        groups = [*blocking, *pair_warnings]
        if component != RESIDUAL:
            groups += [*before.warnings[component], *after.warnings[component]]

        def read(c: str = component) -> Decimal:
            return computed[c]

        values.append(
            build_value(
                f"SHAPLEY.{after.name}.{component}",
                current,
                unit,
                groups,
                ctx,
                read,
                inputs,
            )
        )
    return values
