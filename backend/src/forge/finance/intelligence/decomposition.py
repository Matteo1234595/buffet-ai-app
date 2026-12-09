"""Decompositions (RULES §9, FR-INT-04): DuPont 3 and 5 factors, ROI, EBITDA bridges.

The factors are ``intelligence_value`` results, not new engine indicators (D-M2b-4).

- DuPont (§9.1 - §9.2) per analysis: bases ``avg(E)`` and ``avg(TA)`` read from the lineage
  of ``ROE`` and ``ROA`` (§3.4); annualization from ``ROA`` (``ROE`` must agree, else
  ``InvariantViolation``). ``CHECK = product of the factors - ROE`` within ``TOL(|ROE|)``.
- ROI (§9.3): ``ROS x ASSET_TURNOVER - ROI`` within ``TOL(|ROI|)``.
- EBITDA bridge by item (§9.4) per pair: items read from the lineage of the aggregates,
  weights per variant, residual exactly zero (else ``InvariantViolation``); rows of a
  non-computable pair follow the EBITDA variant of ``a_t`` (RULES §21 C-04).
- Volume/margin bridge (§9.5) per pair: closed-form two-factor Shapley of ``R x m``,
  residual within ``TOL(M)``.

Reasons per factor follow the normative table of §9.1; a blocking reason of the analysis
(``analysis_blocked``, ``input_not_computable`` ..., ``zero_denominator``) applies to every
factor and to ``CHECK``. Bridges carry the pair reasons of ``comparability.pair_groups``
for each declared input (RULES §21 C-04, C-05, C-09).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from forge.finance.intelligence._arith import (
    DAYS_PER_YEAR,
    TWO,
    ZERO,
    canonical,
    context,
    tolerance,
)
from forge.finance.intelligence.comparability import (
    blocked_groups,
    blocking_inputs,
    pair_groups,
    warning_inputs,
)
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.lineage import (
    ADJUSTMENTS,
    SOURCE_AGGREGATE,
    average_base,
    bridge_weights,
    ebitda_items,
)
from forge.finance.intelligence.output import (
    IntelligenceUnit,
    IntelligenceValue,
    ValueInput,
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
from forge.finance.intelligence.tables import (
    BRIDGE_INPUTS,
    DUPONT3_INPUTS,
    DUPONT5_INPUTS,
    ROI2_INPUTS,
    VOLMARGIN_INPUTS,
)
from forge.finance.intelligence.view import AnalysisView

CHECK: Final = "CHECK"
RESIDUAL: Final = "RESIDUAL"
_R, _X = IntelligenceUnit.RATIO, IntelligenceUnit.MULTIPLE


@dataclass(frozen=True)
class FactorSet:
    """One decomposition of one analysis: factors, ``CHECK``, reasons and inputs."""

    name: str  # DUPONT3, DUPONT5, ROI2
    view: AnalysisView
    target: str  # the engine indicator decomposed: ROE or ROI
    factors: tuple[str, ...]
    units: Mapping[str, IntelligenceUnit]
    declared_inputs: tuple[str, ...]
    blocking: tuple[ReasonGroup, ...]
    warnings: Mapping[str, tuple[ReasonGroup, ...]]
    values: Mapping[str, Decimal] = field(default_factory=lambda: MappingProxyType({}))
    metric_inputs: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    @property
    def computable(self) -> bool:
        return not self.blocking

    @property
    def components(self) -> tuple[str, ...]:
        return (*self.factors, CHECK)

    def factor_values(self) -> tuple[Decimal, ...]:
        return tuple(self.values[f] for f in self.factors)

    def result_input(self, component: str) -> ValueInput:
        return ValueInput(
            "result", self.view.analysis_id, f"{self.name}.{component}", self.values.get(component)
        )

    def inputs(self, component: str) -> tuple[ValueInput, ...]:
        if component == CHECK:
            return (
                *(self.result_input(f) for f in self.factors),
                metric_input(self.view, self.target),
            )
        return tuple(metric_input(self.view, m) for m in self.metric_inputs[component])


def _check_identity(check: Decimal, target: Decimal) -> None:
    if abs(check) > tolerance(abs(target)):
        raise InvariantViolation("decomposition identity outside the tolerance")


def _bases(view: AnalysisView) -> tuple[Decimal, Decimal, bool, Decimal]:
    """``avg(E)``, ``avg(TA)``, annualization flag and days (from ``ROA``, review R-04)."""
    roe = average_base(view, "ROE")
    roa = average_base(view, "ROA")
    if (roe.annualized, roe.period_days) != (roa.annualized, roa.period_days):
        raise InvariantViolation("ROE and ROA disagree on the annualization")
    return roe.average, roa.average, roa.annualized, roa.period_days


def _asset_turnover(
    view: AnalysisView, avg_ta: Decimal, annualized: bool, days: Decimal
) -> Decimal:
    revenue = view.required("REVENUE")
    if annualized:
        return revenue * DAYS_PER_YEAR / days / avg_ta
    return revenue / avg_ta


def _product(values: Sequence[Decimal]) -> Decimal:
    result = values[0]
    for value in values[1:]:
        result = result * value
    return result


def _warnings(
    view: AnalysisView, table: Mapping[str, Sequence[str]]
) -> dict[str, tuple[ReasonGroup, ...]]:
    return {component: tuple(warning_inputs(view, ms)) for component, ms in table.items()}


_DUPONT3_INPUTS: Final = {"NM": ("NET_MARGIN",), "AT": ("REVENUE", "ROA"), "EM": ("ROA", "ROE")}
_DUPONT3_UNITS: Final = {"NM": _R, "AT": _X, "EM": _X, CHECK: _R}


def dupont3(view: AnalysisView) -> FactorSet:
    """RULES §9.1: ``NM x AT x EM = ROE``."""
    blocking = tuple(blocked_groups(view) + blocking_inputs(view, DUPONT3_INPUTS))
    warnings = _warnings(view, {"NM": ("NET_MARGIN",), "AT": ("ROA",), "EM": (), CHECK: ("ROE",)})
    values: dict[str, Decimal] = {}
    if not blocking:
        with context():
            avg_e, avg_ta, annualized, days = _bases(view)
            values["NM"] = canonical(view.required("NET_MARGIN"))
            values["AT"] = canonical(_asset_turnover(view, avg_ta, annualized, days))
            values["EM"] = canonical(avg_ta / avg_e)
            roe = view.required("ROE")
            values[CHECK] = canonical(_product([values["NM"], values["AT"], values["EM"]]) - roe)
            _check_identity(values[CHECK], roe)
    return FactorSet(
        "DUPONT3",
        view,
        "ROE",
        ("NM", "AT", "EM"),
        _DUPONT3_UNITS,
        DUPONT3_INPUTS,
        blocking,
        warnings,
        MappingProxyType(values),
        _DUPONT3_INPUTS,
    )


_DUPONT5_FACTORS: Final = ("TAX_BURDEN", "INTEREST_BURDEN", "EBIT_MARGIN", "AT", "EM")
_DUPONT5_INPUTS: Final = {
    "TAX_BURDEN": ("NET_INCOME", "PRE_TAX_INCOME"),
    "INTEREST_BURDEN": ("PRE_TAX_INCOME", "EBIT"),
    "EBIT_MARGIN": ("EBIT_MARGIN",),
    "AT": ("REVENUE", "ROA"),
    "EM": ("ROA", "ROE"),
}
_DUPONT5_UNITS: Final = {
    "TAX_BURDEN": _R,
    "INTEREST_BURDEN": _R,
    "EBIT_MARGIN": _R,
    "AT": _X,
    "EM": _X,
    CHECK: _R,
}


def _sign(view: AnalysisView, metric_id: str) -> list[ReasonGroup]:
    value = view.usable(metric_id)
    if value is not None and value < ZERO:
        token = metric_token(metric_id, view.analysis_id)
        return [reason(ReasonCode.SIGN_NOT_INTERPRETABLE, [token])]
    return []


def dupont5(view: AnalysisView) -> FactorSet:
    """RULES §9.2: ``TB x IB x EBIT_MARGIN x AT x EM = ROE``."""
    blocking = blocked_groups(view) + blocking_inputs(view, DUPONT5_INPUTS)
    for metric_id in ("PRE_TAX_INCOME", "EBIT"):
        value = view.usable(metric_id)
        if value is not None and value == ZERO:
            token = metric_token(metric_id, view.analysis_id)
            blocking.append(reason(ReasonCode.ZERO_DENOMINATOR, [token]))
    warnings = _warnings(
        view,
        {"EBIT_MARGIN": ("EBIT_MARGIN",), "AT": ("ROA",), "EM": (), CHECK: ("ROE",)},
    )
    warnings["TAX_BURDEN"] = tuple(_sign(view, "PRE_TAX_INCOME"))
    warnings["INTEREST_BURDEN"] = tuple(_sign(view, "PRE_TAX_INCOME") + _sign(view, "EBIT"))
    values: dict[str, Decimal] = {}
    if not blocking:
        with context():
            avg_e, avg_ta, annualized, days = _bases(view)
            ebt, ebit = view.required("PRE_TAX_INCOME"), view.required("EBIT")
            values["TAX_BURDEN"] = canonical(view.required("NET_INCOME") / ebt)
            values["INTEREST_BURDEN"] = canonical(ebt / ebit)
            values["EBIT_MARGIN"] = canonical(view.required("EBIT_MARGIN"))
            values["AT"] = canonical(_asset_turnover(view, avg_ta, annualized, days))
            values["EM"] = canonical(avg_ta / avg_e)
            roe = view.required("ROE")
            factors = [values[f] for f in _DUPONT5_FACTORS]
            values[CHECK] = canonical(_product(factors) - roe)
            _check_identity(values[CHECK], roe)
    return FactorSet(
        "DUPONT5",
        view,
        "ROE",
        _DUPONT5_FACTORS,
        _DUPONT5_UNITS,
        DUPONT5_INPUTS,
        tuple(blocking),
        warnings,
        MappingProxyType(values),
        _DUPONT5_INPUTS,
    )


_ROI2_INPUTS: Final = {"ROS": ("ROS",), "CIN_TURNOVER": ("ASSET_TURNOVER",)}
_ROI2_UNITS: Final = {"ROS": _R, "CIN_TURNOVER": _X, CHECK: _R}


def roi2(view: AnalysisView) -> FactorSet:
    """RULES §9.3: ``ROS x ASSET_TURNOVER = ROI``."""
    blocking = tuple(blocked_groups(view) + blocking_inputs(view, ROI2_INPUTS))
    warnings = _warnings(view, {"ROS": (), "CIN_TURNOVER": ("ASSET_TURNOVER",), CHECK: ("ROI",)})
    values: dict[str, Decimal] = {}
    if not blocking:
        with context():
            values["ROS"] = canonical(view.required("ROS"))
            values["CIN_TURNOVER"] = canonical(view.required("ASSET_TURNOVER"))
            roi = view.required("ROI")
            values[CHECK] = canonical(values["ROS"] * values["CIN_TURNOVER"] - roi)
            _check_identity(values[CHECK], roi)
    return FactorSet(
        "ROI2",
        view,
        "ROI",
        ("ROS", "CIN_TURNOVER"),
        _ROI2_UNITS,
        ROI2_INPUTS,
        blocking,
        warnings,
        MappingProxyType(values),
        _ROI2_INPUTS,
    )


def factor_values(factor_set: FactorSet, positions: Mapping[str, int]) -> list[IntelligenceValue]:
    """The ``intelligence_value`` rows of one decomposition of one analysis."""
    ctx = OrderingContext(factor_set.declared_inputs, positions)
    rows = []
    for component in factor_set.components:

        def read(c: str = component) -> Decimal:
            return factor_set.values[c]

        rows.append(
            build_value(
                f"{factor_set.name}.{component}",
                factor_set.view,
                factor_set.units[component],
                (*factor_set.blocking, *factor_set.warnings[component]),
                ctx,
                read,
                factor_set.inputs(component),
            )
        )
    return rows


# --- bridges (RULES §9.4, §9.5) ------------------------------------------------------------
def _pair_inputs(
    previous: AnalysisView, current: AnalysisView, *metric_ids: str
) -> list[ValueInput]:
    return [metric_input(v, m) for m in metric_ids for v in (previous, current)]


def bridge_values(
    previous: AnalysisView, current: AnalysisView, positions: Mapping[str, int]
) -> list[IntelligenceValue]:
    """``BRIDGE:<item>``, ``BRIDGE:ADJUSTMENTS`` and ``BRIDGE.RESIDUAL`` for one pair."""
    ctx = OrderingContext(BRIDGE_INPUTS, positions)
    groups = pair_groups(previous, current, BRIDGE_INPUTS)
    variant = current.metric("EBITDA").variants.get("ebitda", "")
    rows = [item for item, _ in bridge_weights(variant)]
    if variant == "ebitda_adjusted":
        rows.append(ADJUSTMENTS)
    computed: dict[str, Decimal] = {}
    if not any(g.blocking for g in groups):
        with context():
            before, after = ebitda_items(previous), ebitda_items(current)
            for item, weight in after.weights:
                computed[item] = canonical(
                    Decimal(weight) * (after.values[item] - before.values[item])
                )
            if variant == "ebitda_adjusted":
                computed[ADJUSTMENTS] = canonical(
                    after.values[ADJUSTMENTS] - before.values[ADJUSTMENTS]
                )
            total = ZERO
            for row in rows:
                total = total + computed[row]
            computed[RESIDUAL] = canonical((after.ebitda - before.ebitda) - total)
            if computed[RESIDUAL] != ZERO:
                raise InvariantViolation("EBITDA bridge residual is not exactly zero")
    values = []
    for row in [*rows, RESIDUAL]:

        def read(r: str = row) -> Decimal:
            return computed[r]

        source = "EBITDA" if row == RESIDUAL else SOURCE_AGGREGATE[row]
        values.append(
            build_value(
                "BRIDGE.RESIDUAL" if row == RESIDUAL else f"BRIDGE:{row}",
                current,
                IntelligenceUnit.EUR,
                groups,
                ctx,
                read,
                _pair_inputs(previous, current, source),
            )
        )
    return values


VOLMARGIN_COMPONENTS: Final = ("VOLUME", "MARGIN", RESIDUAL)


def volume_margin(r0: Decimal, r1: Decimal, m0: Decimal, m1: Decimal) -> tuple[Decimal, Decimal]:
    """RULES §9.5 (caller sets the context): ``(R1 - R0) x (m0 + m1) / 2`` and
    ``(m1 - m0) x (R0 + R1) / 2``."""
    volume = (r1 - r0) * (m0 + m1) / TWO
    margin = (m1 - m0) * (r0 + r1) / TWO
    return canonical(volume), canonical(margin)


def volmargin_values(
    previous: AnalysisView, current: AnalysisView, positions: Mapping[str, int]
) -> list[IntelligenceValue]:
    ctx = OrderingContext(VOLMARGIN_INPUTS, positions)
    groups = pair_groups(previous, current, VOLMARGIN_INPUTS)
    computed: dict[str, Decimal] = {}
    if not any(g.blocking for g in groups):
        with context():
            r0, r1 = previous.required("REVENUE"), current.required("REVENUE")
            m0, m1 = previous.required("EBITDA_MARGIN"), current.required("EBITDA_MARGIN")
            e0, e1 = previous.required("EBITDA"), current.required("EBITDA")
            computed["VOLUME"], computed["MARGIN"] = volume_margin(r0, r1, m0, m1)
            residual = canonical((e1 - e0) - (computed["VOLUME"] + computed["MARGIN"]))
            scale = max(abs(e0), abs(e1), abs(r1 * m0), abs(r0 * m1))
            if abs(residual) > tolerance(scale):
                raise InvariantViolation("volume/margin bridge outside the tolerance")
            computed[RESIDUAL] = residual
    shared = _pair_inputs(previous, current, "REVENUE", "EBITDA_MARGIN")
    values = []
    for component in VOLMARGIN_COMPONENTS:

        def read(c: str = component) -> Decimal:
            return computed[c]

        inputs = shared
        if component == RESIDUAL:
            inputs = [
                *_pair_inputs(previous, current, "EBITDA"),
                *(
                    ValueInput("result", current.analysis_id, f"VOLMARGIN.{c}", computed.get(c))
                    for c in ("VOLUME", "MARGIN")
                ),
            ]
        values.append(
            build_value(
                f"VOLMARGIN.{component}",
                current,
                IntelligenceUnit.EUR,
                groups,
                ctx,
                read,
                inputs,
            )
        )
    return values
