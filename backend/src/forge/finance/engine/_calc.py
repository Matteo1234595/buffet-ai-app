"""Evaluation framework shared by the formula modules.

A formula is a function ``(Calc) -> Decimal``. It fetches its inputs through ``Calc`` (which
records the lineage, spec §9) and raises ``NotComputable`` with stable reasons when a value
cannot be produced. Warnings are attached with ``Calc.warn`` and survive only if a value is
produced. ``InvariantViolation`` signals an engine bug, never a data condition.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from forge.finance.engine import FORMULA_SET
from forge.finance.engine import reasons as r
from forge.finance.engine._decimal import DAYS_PER_YEAR, ONE, TWO, ZERO
from forge.finance.engine.chart import NODES
from forge.finance.engine.model import (
    AnalysisParameters,
    InputRef,
    MetricResult,
    Reason,
    Statement,
    Status,
)
from forge.finance.engine.registry import REGISTRY
from forge.finance.engine.resolve import Resolver

Period = Literal["current", "prior"]


class InvariantViolation(RuntimeError):  # noqa: N818 - domain name, not a recoverable error
    """An internal invariant of the engine does not hold: this is a bug."""


class NotComputable(Exception):  # noqa: N818 - control flow, carries the reasons
    def __init__(self, *reasons: Reason) -> None:
        super().__init__(*(reason.code for reason in reasons))
        self.reasons = reasons


@dataclass
class Context:
    params: AnalysisParameters
    resolvers: Mapping[Period, Resolver]
    results: dict[Period, dict[str, MetricResult]] = field(
        default_factory=lambda: {"current": {}, "prior": {}}
    )

    @property
    def has_prior(self) -> bool:
        return "prior" in self.resolvers

    @property
    def current(self) -> Statement:
        return self.resolvers["current"].statement


def variant_values(params: AnalysisParameters, has_prior: bool) -> dict[str, str]:
    return {
        "pfn": params.pfn_variant,
        "ebitda": params.ebitda_variant,
        "average": "avg_two_point" if has_prior else "closing_only",
        "dscr": params.dscr_variant,
        "c3": "c3_readily_liquid" if params.c3_readily_liquid else "c3_operating",
        "wacc_weights": "book" if params.target_debt_weight is None else "target",
        "cost_of_equity": "capm" if params.cost_of_equity is None else "user_input",
        "runway": "historical_burn",
    }


def variants_for(metric_id: str, params: AnalysisParameters, has_prior: bool) -> dict[str, str]:
    values = variant_values(params, has_prior)
    return {key: values[key] for key in REGISTRY[metric_id].variant_keys}


class Calc:
    """Input access, lineage and reason helpers for one result in one period."""

    def __init__(self, ctx: Context, period: Period) -> None:
        self.ctx = ctx
        self.period: Period = period
        self.inputs: list[InputRef] = []
        self.warnings: list[Reason] = []
        self._seen: set[tuple[str, str]] = set()

    @property
    def params(self) -> AnalysisParameters:
        return self.ctx.params

    # --- lineage ------------------------------------------------------------------------
    def _record(self, ref: str, period: Period, value: Decimal | None) -> None:
        if (ref, period) not in self._seen:
            self._seen.add((ref, period))
            self.inputs.append(InputRef(ref, period, value))

    def _lookup(self, ref: str, period: Period) -> Decimal | None:
        if ref in NODES:
            return self.ctx.resolvers[period].resolve(ref)
        return self.ctx.results[period][ref].value

    def fetch(self, *refs: str, period: Period | None = None) -> dict[str, Decimal]:
        """Canonical codes or result ids; raises ``missing_input`` if any is unavailable."""
        when: Period = period or self.period
        values: dict[str, Decimal] = {}
        missing: list[Reason] = []
        for ref in refs:
            value = self._lookup(ref, when)
            self._record(ref, when, value)
            if value is None:
                missing.append(r.missing_input(ref, when))
            else:
                values[ref] = value
        if missing:
            raise NotComputable(*missing)
        return values

    def one(self, ref: str, period: Period | None = None) -> Decimal:
        return self.fetch(ref, period=period)[ref]

    def param(self, name: str, value: Decimal | None) -> Decimal:
        self._record(f"param:{name}", "current", value)
        if value is None:
            raise NotComputable(r.missing_parameter(name))
        return value

    def unit_interval(self, name: str, value: Decimal | None) -> Decimal:
        """A parameter that must lie in [0, 1]."""
        checked = self.param(name, value)
        if checked < ZERO or checked > ONE:
            raise NotComputable(r.invalid_parameter(name, "deve essere compreso tra 0 e 1"))
        return checked

    # --- periods ------------------------------------------------------------------------
    def require_prior(self) -> None:
        if not self.ctx.has_prior:
            raise NotComputable(r.requires_prior_period())

    def delta(self, *refs: str) -> dict[str, Decimal]:
        """``X_current - X_prior`` for each ref (spec §7)."""
        self.require_prior()
        current = self.fetch(*refs, period="current")
        prior = self.fetch(*refs, period="prior")
        return {ref: current[ref] - prior[ref] for ref in refs}

    def avg(self, ref: str) -> Decimal:
        """Two-point average with a prior statement, else closing value (spec §1.7)."""
        current = self.one(ref, "current")
        if not self.ctx.has_prior:
            return current
        prior = self._lookup(ref, "prior")
        self._record(ref, "prior", prior)
        if prior is None:
            raise NotComputable(r.missing_prior_value(ref))
        return (prior + current) / TWO

    def annualize(self, flow: Decimal) -> Decimal:
        """Spec §1.6: flow * 365 / period_days for a period other than 12 months."""
        current = self.ctx.current
        if current.is_twelve_months:
            return flow
        self.warn(r.annualized())
        return flow * DAYS_PER_YEAR / Decimal(current.period_days)

    def days_factor(self) -> Decimal:
        current = self.ctx.current
        return DAYS_PER_YEAR if current.is_twelve_months else Decimal(current.period_days)

    # --- denominators and reasons -------------------------------------------------------
    @staticmethod
    def positive(value: Decimal, what: str) -> Decimal:
        """Spec §1.9: a quantity that must be > 0 (zero or negative: not computable)."""
        if value == ZERO:
            raise NotComputable(r.zero_denominator(what))
        if value < ZERO:
            raise NotComputable(r.non_positive_denominator(what))
        return value

    def divide(self, numerator: Decimal, denominator: Decimal, what: str) -> Decimal:
        return numerator / self.positive(denominator, what)

    def warn(self, reason: Reason) -> None:
        self.warnings.append(reason)

    # --- user parameters valid for the current period only -----------------------------
    def lease_debt(self) -> Decimal:
        if self.period == "prior":
            raise NotComputable(r.current_period_only("lease_debt"))
        value = self.param("lease_debt", self.params.lease_debt)
        if value < ZERO:
            raise NotComputable(r.invalid_parameter("lease_debt", "non può essere negativo"))
        return value

    def intragroup_debt(self) -> Decimal:
        if self.period == "prior":
            raise NotComputable(r.current_period_only("intragroup_financial_debt"))
        value = self.param("intragroup_financial_debt", self.params.intragroup_financial_debt)
        group = self.fetch("SP.P.D.9", "SP.P.D.10", "SP.P.D.11", "SP.P.D.11bis")
        if value < ZERO or value > sum(group.values(), ZERO):
            raise NotComputable(
                r.invalid_parameter(
                    "intragroup_financial_debt",
                    "deve essere compreso tra zero e il totale dei debiti verso imprese "
                    "del gruppo (D.9 - D.11-bis)",
                )
            )
        return value

    def ebitda_adjustments(self) -> Decimal:
        if self.period == "prior":
            raise NotComputable(r.current_period_only("ebitda_adjustments"))
        adjustments = self.params.ebitda_adjustments
        total = sum((a.amount for a in adjustments), ZERO) if adjustments else None
        return self.param("ebitda_adjustments", total)


Formula = Callable[[Calc], Decimal]


def total(values: Mapping[str, Decimal]) -> Decimal:
    return sum(values.values(), ZERO)


def evaluate(ctx: Context, metric_id: str, period: Period, formula: Formula) -> MetricResult:
    calc = Calc(ctx, period)
    value: Decimal | None
    try:
        value = formula(calc) + ZERO  # + ZERO canonicalises a negative zero
        reasons = tuple(calc.warnings)
        status = Status.WARNING if reasons else Status.OK
    except NotComputable as exc:
        value, reasons, status = None, exc.reasons, Status.NOT_COMPUTABLE
    return MetricResult(
        metric_id=metric_id,
        status=status,
        value=value,
        unit=REGISTRY[metric_id].unit,
        variants=variants_for(metric_id, ctx.params, ctx.has_prior),
        reasons=reasons,
        inputs=tuple(calc.inputs),
        formula_set=FORMULA_SET,
    )


def blocked(metric_id: str, params: AnalysisParameters, has_prior: bool) -> MetricResult:
    """Result when validation has at least one error (spec §3)."""
    return MetricResult(
        metric_id=metric_id,
        status=Status.NOT_COMPUTABLE,
        value=None,
        unit=REGISTRY[metric_id].unit,
        variants=variants_for(metric_id, params, has_prior),
        reasons=(r.validation_failed(),),
        inputs=(),
        formula_set=FORMULA_SET,
    )
