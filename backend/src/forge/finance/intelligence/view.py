"""Immutable view of a saved analysis (RULES §3.1) and formula set compatibility (§3.3).

``AnalysisView`` holds what the persistence layer loads for one ``analysis_id`` after the
access checks: identifiers, formula set and digest, ``blocked``, the snapshots, the fiscal
period and the engine results (``metric_value``: status, exact value, unit, variants,
reasons, lineage). It has no statement values: line items are reached only through the
lineage saved by the engine (§3.4, ``lineage.py``).

Two constructors: ``from_analysis`` (an engine ``Analysis`` in memory) and ``from_stored``
(rows of ``metric_value`` with ``value_exact`` as text, read with ``Decimal(text)``, which is
exact, RULES §2.2). The ``numeric(28,10)`` column is never used.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Final, Literal

from forge.finance.engine.model import Analysis, InputRef, MetricResult, Reason, Status, Unit
from forge.finance.intelligence.errors import InvariantViolation, RequestError, RequestErrorCode
from forge.finance.intelligence.tables import COMPATIBLE_FORMULA_SETS

UUID_PATTERN: Final = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
TWELVE_MONTHS: Final = "12m"
NEGATIVE_DENOMINATOR: Final = "negative_denominator"


def canonical_id(identifier: str) -> str:
    """UUIDs in lowercase form with hyphens (RULES §4.5, §5.5); fixture ids unchanged."""
    return identifier.lower() if UUID_PATTERN.fullmatch(identifier) else identifier


def _is_twelve_months(start: date, end: date) -> bool:
    """Same rule as ``Statement.is_twelve_months`` of fs-1.1.0 §1.5."""
    try:
        anniversary = start.replace(year=start.year + 1)
    except ValueError:  # 29 February
        anniversary = start.replace(year=start.year + 1, day=28) + timedelta(days=1)
    return end == anniversary - timedelta(days=1)


@dataclass(frozen=True)
class AnalysisView:
    analysis_id: str
    entity_id: str
    formula_set: str
    formula_set_digest: str
    blocked: bool
    current_snapshot_id: str
    prior_snapshot_id: str | None
    period_start: date
    period_end: date
    results: Mapping[str, MetricResult]

    def __post_init__(self) -> None:
        if self.period_end < self.period_start:
            raise ValueError("period_end precedes period_start")
        for metric_id, result in self.results.items():
            if result.metric_id != metric_id:
                raise ValueError("result keyed under another metric id")
            if (result.value is None) != (result.status is Status.NOT_COMPUTABLE):
                raise ValueError("value must be present exactly when the result is computable")
            if result.value is not None and not result.value.is_finite():
                raise ValueError("values must be finite")
            if self.blocked and result.status is not Status.NOT_COMPUTABLE:
                raise ValueError("a blocked analysis has only not_computable results (P-04)")
        object.__setattr__(self, "analysis_id", canonical_id(self.analysis_id))
        object.__setattr__(self, "entity_id", canonical_id(self.entity_id))
        object.__setattr__(self, "current_snapshot_id", canonical_id(self.current_snapshot_id))
        if self.prior_snapshot_id is not None:
            object.__setattr__(self, "prior_snapshot_id", canonical_id(self.prior_snapshot_id))
        object.__setattr__(self, "results", MappingProxyType(dict(self.results)))

    # --- period (RULES §3.1, §5.3) -----------------------------------------------------
    @property
    def period_days(self) -> int:
        return (self.period_end - self.period_start).days + 1

    @property
    def is_twelve_months(self) -> bool:
        return _is_twelve_months(self.period_start, self.period_end)

    @property
    def duration_class(self) -> str:
        """``12m`` for a 12-month period (365 or 366 days, AR-13), else ``d<days>``."""
        return TWELVE_MONTHS if self.is_twelve_months else f"d{self.period_days}"

    # --- engine results --------------------------------------------------------------
    def metric(self, metric_id: str) -> MetricResult:
        try:
            return self.results[metric_id]
        except KeyError:
            raise InvariantViolation("analysis view without a result of the formula set") from None

    def usable(self, metric_id: str) -> Decimal | None:
        """The engine value if it can enter an operation of rs, else None (RULES §4.3).

        A value with the engine warning ``negative_denominator`` is computed but not
        interpretable: it never enters an operation."""
        result = self.metric(metric_id)
        if result.value is None or not_interpretable(result):
            return None
        return result.value

    def required(self, metric_id: str) -> Decimal:
        """A usable value, read after the blocking reasons have been ruled out."""
        value = self.usable(metric_id)
        if value is None:
            raise InvariantViolation("value used after a blocking reason")
        return value

    # --- constructors ----------------------------------------------------------------
    @classmethod
    def from_analysis(
        cls,
        analysis: Analysis,
        *,
        analysis_id: str,
        entity_id: str,
        current_snapshot_id: str,
        prior_snapshot_id: str | None,
        period_start: date,
        period_end: date,
    ) -> AnalysisView:
        return cls(
            analysis_id=analysis_id,
            entity_id=entity_id,
            formula_set=analysis.formula_set,
            formula_set_digest=analysis.formula_set_digest,
            blocked=analysis.validation.blocking,
            current_snapshot_id=current_snapshot_id,
            prior_snapshot_id=prior_snapshot_id,
            period_start=period_start,
            period_end=period_end,
            results=analysis.results,
        )

    @classmethod
    def from_stored(
        cls,
        *,
        analysis_id: str,
        entity_id: str,
        formula_set: str,
        formula_set_digest: str,
        blocked: bool,
        current_snapshot_id: str,
        prior_snapshot_id: str | None,
        period_start: date,
        period_end: date,
        metrics: Iterable[Mapping[str, Any]],
    ) -> AnalysisView:
        """Rows shaped like ``metric_value``: ``metric_id``, ``status``, ``value_exact``
        (text or None), ``unit``, ``variants``, ``reasons`` (``code``, ``message``) and
        ``inputs`` (``ref``, ``period``, ``value`` as text or None)."""
        results = {}
        for row in metrics:
            result = _stored_result(row, formula_set)
            results[result.metric_id] = result
        return cls(
            analysis_id=analysis_id,
            entity_id=entity_id,
            formula_set=formula_set,
            formula_set_digest=formula_set_digest,
            blocked=blocked,
            current_snapshot_id=current_snapshot_id,
            prior_snapshot_id=prior_snapshot_id,
            period_start=period_start,
            period_end=period_end,
            results=results,
        )


def not_interpretable(result: MetricResult) -> bool:
    return any(reason.code == NEGATIVE_DENOMINATOR for reason in result.reasons)


def _exact(text: object) -> Decimal | None:
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError("exact values are stored as text")
    value = Decimal(text)
    if not value.is_finite():
        raise ValueError("values must be finite")
    return value


def _period(value: object) -> Literal["current", "prior"]:
    if value == "current":
        return "current"
    if value == "prior":
        return "prior"
    raise ValueError("unknown lineage period")


def _stored_result(row: Mapping[str, Any], formula_set: str) -> MetricResult:
    variants = row["variants"]
    if not isinstance(variants, Mapping) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in variants.items()
    ):
        raise ValueError("variants must map text to text")
    return MetricResult(
        metric_id=str(row["metric_id"]),
        status=Status(row["status"]),
        value=_exact(row["value_exact"]),
        unit=Unit(row["unit"]),
        variants=MappingProxyType(dict(variants)),
        reasons=tuple(Reason(str(r["code"]), str(r["message"])) for r in row["reasons"]),
        inputs=tuple(
            InputRef(str(i["ref"]), _period(i["period"]), _exact(i["value"])) for i in row["inputs"]
        ),
        formula_set=formula_set,
    )


def check_compatible(view: AnalysisView) -> None:
    """RULES §3.3: label and digest must be the ones registered by rs-1.0.0 (else 422)."""
    if COMPATIBLE_FORMULA_SETS.get(view.formula_set) != view.formula_set_digest:
        raise RequestError(RequestErrorCode.FORMULA_SET_MISMATCH)
