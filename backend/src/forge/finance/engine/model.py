"""Engine contract types for fs-1.1.0 (see docs/FORMULAS_fs-1.1.0.md).

These types are the stable interface between ingestion, the engine, persistence and the
golden test harness. Changing a field is a contract change: update the spec first.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Literal

from forge.finance.engine.chart import NODES, Schema

_MAX_AMOUNT = Decimal(10) ** 18  # numeric(20,2)
_MAX_RATE = Decimal(10)
# Explicit context: the checks must not depend on the caller's decimal context.
_CHECK_CONTEXT = Context(prec=40, rounding=ROUND_HALF_EVEN)


def _check_amount(name: str, value: object) -> None:
    """Spec §1.11: finite Decimal, at most 2 decimal places, |v| < 10^18."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise TypeError(f"{name}: values must be finite Decimal")
    # copy_abs() and comparisons are exact and context-free: no Overflow on huge exponents.
    if value.copy_abs() >= _MAX_AMOUNT:
        raise ValueError(f"{name}: amount out of range")
    if value != value.quantize(Decimal("0.01"), context=_CHECK_CONTEXT):
        raise ValueError(f"{name}: at most 2 decimal places")


def _check_rate(name: str, value: object) -> None:
    """Spec §1.11: finite Decimal with |v| <= 10 (domain checks are in the formulas)."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise TypeError(f"{name}: parameters must be finite Decimal")
    if value.copy_abs() > _MAX_RATE:
        raise ValueError(f"{name}: rate out of range")


SourceKind = Literal["xbrl", "excel", "pdf", "manual"]
PfnVariant = Literal[
    "pfn_bank_practice", "pfn_incl_shareholder_loans", "pfn_incl_leases", "pfn_incl_intragroup"
]
EbitdaVariant = Literal["ebitda_reported", "ebitda_core", "ebitda_adjusted"]
DscrVariant = Literal["dscr_historical", "dscr_bank_simplified", "dscr_forward_12m_budget"]


class Status(StrEnum):
    OK = "ok"
    WARNING = "warning"  # value computed, reading needs care (reasons say why)
    NOT_COMPUTABLE = "not_computable"  # value is None, reasons say why


class Unit(StrEnum):
    EUR = "eur"
    RATIO = "ratio"  # fraction: 0.1234 means 12.34 %
    MULTIPLE = "multiple"  # times, e.g. 2.5x
    DAYS = "days"
    MONTHS = "months"


@dataclass(frozen=True)
class SourceRef:
    """Where a statement value comes from (lineage to the source document)."""

    document_id: str | None
    locator: str  # page/line, sheet!cell, or XBRL concept
    note: str | None = None


@dataclass(frozen=True)
class Statement:
    """One fiscal period of a company's financial statements, canonical codes only.

    ``values`` may hold leaves or aggregate nodes. Resolution rules are in the spec §2.
    ``complete=True`` means every line of the schema that is absent is zero
    (art. 2423-ter c.c.); lines outside the schema that are absent are unknown.
    """

    entity_ref: str
    period_start: date
    period_end: date
    schema: Schema
    source_kind: SourceKind
    complete: bool
    values: Mapping[str, Decimal]
    sources: Mapping[str, SourceRef] = field(default_factory=lambda: MappingProxyType({}))
    comparative: Mapping[str, Decimal] | None = None  # N-1 column as published in year N
    currency: Literal["EUR"] = "EUR"

    def __post_init__(self) -> None:
        if self.period_end < self.period_start:
            raise ValueError("period_end precedes period_start")
        for mapping in (self.values, self.comparative or {}):
            for code, value in mapping.items():
                if code not in NODES:
                    raise ValueError(f"unknown canonical code {code}")
                _check_amount(code, value)
        for code in self.sources:
            if code not in NODES:
                raise ValueError(f"unknown canonical code {code}")
        # Defensive copies: later changes to the caller's dicts must not alter the statement.
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))
        object.__setattr__(self, "sources", MappingProxyType(dict(self.sources)))
        if self.comparative is not None:
            object.__setattr__(self, "comparative", MappingProxyType(dict(self.comparative)))

    @property
    def period_days(self) -> int:
        return (self.period_end - self.period_start).days + 1

    @property
    def is_twelve_months(self) -> bool:
        start = self.period_start
        try:
            anniversary = start.replace(year=start.year + 1)
        except ValueError:  # 29 February
            anniversary = start.replace(year=start.year + 1, day=28) + timedelta(days=1)
        return self.period_end == anniversary - timedelta(days=1)


@dataclass(frozen=True)
class EbitdaAdjustment:
    label: str
    amount: Decimal  # added to EBITDA: positive = non-recurring cost added back
    note: str

    def __post_init__(self) -> None:
        _check_amount("ebitda_adjustment", self.amount)


@dataclass(frozen=True)
class DebtService:
    """Debt service due in the analysed period (from the loan amortisation schedules)."""

    principal: Decimal
    interest: Decimal

    def __post_init__(self) -> None:
        _check_amount("debt_service.principal", self.principal)
        _check_amount("debt_service.interest", self.interest)


@dataclass(frozen=True)
class CapmInputs:
    risk_free: Decimal
    beta: Decimal
    market_risk_premium: Decimal
    additional_premium: Decimal  # size/specific premium: required, zero must be declared

    def __post_init__(self) -> None:
        for name in ("risk_free", "beta", "market_risk_premium", "additional_premium"):
            _check_rate(f"capm.{name}", getattr(self, name))


@dataclass(frozen=True)
class AnalysisParameters:
    """Every policy choice and user input the formulas need. No hidden defaults:
    each default here is a named, documented variant reported with every result."""

    pfn_variant: PfnVariant = "pfn_bank_practice"
    c3_readily_liquid: bool = False
    lease_debt: Decimal | None = None
    intragroup_financial_debt: Decimal | None = None
    prior_lease_debt: Decimal | None = None  # used for the prior statement only (spec §6)
    prior_intragroup_financial_debt: Decimal | None = None
    ebitda_variant: EbitdaVariant = "ebitda_reported"
    ebitda_adjustments: tuple[EbitdaAdjustment, ...] = ()
    vat_rate: Decimal | None = None
    nopat_tax_rate: Decimal | None = None
    cost_of_equity: Decimal | None = None
    capm: CapmInputs | None = None
    cost_of_debt: Decimal | None = None  # pre-tax
    wacc_tax_rate: Decimal | None = None
    target_debt_weight: Decimal | None = None  # D/(D+E); None = book weights
    dscr_variant: DscrVariant = "dscr_historical"
    debt_service: DebtService | None = None
    maintenance_capex: Decimal | None = None

    def __post_init__(self) -> None:
        for name in (
            "lease_debt",
            "intragroup_financial_debt",
            "prior_lease_debt",
            "prior_intragroup_financial_debt",
            "maintenance_capex",
        ):
            value = getattr(self, name)
            if value is not None:
                _check_amount(name, value)
        for name in (
            "vat_rate",
            "nopat_tax_rate",
            "cost_of_equity",
            "cost_of_debt",
            "wacc_tax_rate",
            "target_debt_weight",
        ):
            value = getattr(self, name)
            if value is not None:
                _check_rate(name, value)


@dataclass(frozen=True)
class Reason:
    code: str  # stable machine code, e.g. "non_positive_denominator"
    message: str  # Italian, user-facing, no C4 data


@dataclass(frozen=True)
class InputRef:
    """A value a result was computed from: a canonical code or another result id."""

    ref: str
    period: Literal["current", "prior"]
    value: Decimal | None


@dataclass(frozen=True)
class MetricResult:
    metric_id: str
    status: Status
    value: Decimal | None
    unit: Unit
    variants: Mapping[str, str]
    reasons: tuple[Reason, ...]
    inputs: tuple[InputRef, ...]
    formula_set: str


@dataclass(frozen=True)
class ValidationItem:
    code: str  # V-01 … V-09
    severity: Literal["error", "warning"]
    statement: Literal["current", "prior"]
    message: str
    refs: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidationReport:
    items: tuple[ValidationItem, ...]

    @property
    def blocking(self) -> bool:
        return any(i.severity == "error" for i in self.items)


@dataclass(frozen=True)
class Analysis:
    formula_set: str
    formula_set_digest: str
    validation: ValidationReport
    results: Mapping[str, MetricResult]  # every id of the registry, always present
