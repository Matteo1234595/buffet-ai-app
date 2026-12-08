"""Request/response models for API v1."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ATECO_PATTERN = r"^[0-9]{2}(\.[0-9]{1,2}){0,3}$"
# MM-DD of a calendar date that exists every year (R-14): 02-29 is refused, the end of
# February is expressed as 02-28. Same expression as the database CHECK (migration 0004).
FY_END_PATTERN = (
    r"^((01|03|05|07|08|10|12)-(0[1-9]|[12][0-9]|3[01])"
    r"|(04|06|09|11)-(0[1-9]|[12][0-9]|30)"
    r"|02-(0[1-9]|1[0-9]|2[0-8]))$"
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MembershipOut(BaseModel):
    tenant_id: UUID
    tenant_name: str
    role: str


class MeOut(BaseModel):
    user_id: UUID
    memberships: list[MembershipOut]


class TenantCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)


class TenantOut(BaseModel):
    id: UUID
    name: str
    plan: str
    status: str
    data_region: str
    created_at: datetime


class EntityCreate(StrictModel):
    legal_name: str = Field(min_length=1, max_length=300)
    tax_code: str | None = Field(default=None, min_length=1, max_length=32)
    legal_form: str | None = Field(default=None, min_length=1, max_length=50)
    ateco_code: str | None = Field(default=None, pattern=ATECO_PATTERN)
    # Mandatory, no default: the fiscal year end drives every period computation, so it
    # is never assumed (CLAUDE.md §2.2). Format MM-DD.
    fiscal_year_end: str = Field(pattern=FY_END_PATTERN)


class EntityUpdate(StrictModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=300)
    tax_code: str | None = Field(default=None, min_length=1, max_length=32)
    legal_form: str | None = Field(default=None, min_length=1, max_length=50)
    ateco_code: str | None = Field(default=None, pattern=ATECO_PATTERN)
    fiscal_year_end: str | None = Field(default=None, pattern=FY_END_PATTERN)


class EntityOut(BaseModel):
    id: UUID
    legal_name: str
    tax_code: str | None
    legal_form: str | None
    ateco_code: str | None
    fiscal_year_end: str
    created_at: datetime
    updated_at: datetime
    access_level: Literal["read", "write"]


class EntityPage(BaseModel):
    items: list[EntityOut]
    next_cursor: UUID | None


class EntityAccessSet(StrictModel):
    access_level: Literal["read", "write"]


class AuditEventOut(BaseModel):
    seq: int
    occurred_at: datetime
    actor_type: str
    actor_id: str
    action: str
    target_type: str | None
    target_id: str | None
    request_id: str | None
    payload: dict[str, object]


class AuditPage(BaseModel):
    items: list[AuditEventOut]
    next_cursor: int | None


class ChainVerificationOut(BaseModel):
    valid: bool
    events_checked: int
    first_invalid_seq: int | None


# --- Statements and analyses (M3.1) -------------------------------------------------------

# Amounts and rates are decimal strings: JSON numbers would go through float.
MONEY_PATTERN = r"^-?(0|[1-9][0-9]{0,17})(\.[0-9]{1,2})?$"
RATE_PATTERN = r"^-?(0|[1-9][0-9]?)(\.[0-9]{1,12})?$"
CANONICAL_CODE_PATTERN = r"^(SP|CE)\.[A-Za-z0-9_.]{1,60}$"
MAX_LINES = 1000
# No control characters (NUL cannot be stored in jsonb; the others are never wanted).
PRINTABLE_PATTERN = r"^[^\x00-\x1f\x7f]+$"

Money = Annotated[str, Field(pattern=MONEY_PATTERN)]
Rate = Annotated[str, Field(pattern=RATE_PATTERN)]
CanonicalCode = Annotated[str, Field(pattern=CANONICAL_CODE_PATTERN)]


class ManualStatementCreate(StrictModel):
    """Structured input for development and tests only (M3_PROPOSAL §9.1, M3.1)."""

    period_start: date
    period_end: date
    schema_: Literal["ordinario", "abbreviato", "micro"] = Field(alias="schema")
    complete: bool
    values: dict[CanonicalCode, Money] = Field(max_length=MAX_LINES)
    comparative: dict[CanonicalCode, Money] | None = Field(default=None, max_length=MAX_LINES)


class SnapshotOut(BaseModel):
    id: UUID
    entity_id: UUID
    period_start: date
    period_end: date
    version: int
    schema_: str = Field(serialization_alias="schema")
    complete: bool
    source_kind: str
    content_hash: str
    confirmed_by: UUID
    confirmed_at: datetime


class SnapshotDetailOut(SnapshotOut):
    values: dict[str, str]
    comparative: dict[str, str] | None
    # "<column>:<code>" → lineage: document, extraction run, and the cell or concept of
    # the extracted value or the correction that set it (M3.4). Empty for manual input.
    sources: dict[str, dict[str, str]] = Field(default_factory=dict)


class EbitdaAdjustmentIn(StrictModel):
    label: str = Field(min_length=1, max_length=200, pattern=PRINTABLE_PATTERN)
    amount: Money
    note: str = Field(min_length=1, max_length=500, pattern=PRINTABLE_PATTERN)


class DebtServiceIn(StrictModel):
    principal: Money
    interest: Money


class CapmIn(StrictModel):
    risk_free: Rate
    beta: Rate
    market_risk_premium: Rate
    additional_premium: Rate


class AnalysisParametersIn(StrictModel):
    """Mirror of ``AnalysisParameters``; omitted fields take the engine's named defaults,
    which are stored with the run and reported with every result."""

    pfn_variant: Literal[
        "pfn_bank_practice", "pfn_incl_shareholder_loans", "pfn_incl_leases", "pfn_incl_intragroup"
    ] = "pfn_bank_practice"
    c3_readily_liquid: bool = False
    lease_debt: Money | None = None
    intragroup_financial_debt: Money | None = None
    prior_lease_debt: Money | None = None
    prior_intragroup_financial_debt: Money | None = None
    ebitda_variant: Literal["ebitda_reported", "ebitda_core", "ebitda_adjusted"] = "ebitda_reported"
    ebitda_adjustments: list[EbitdaAdjustmentIn] = Field(default_factory=list, max_length=50)
    vat_rate: Rate | None = None
    nopat_tax_rate: Rate | None = None
    cost_of_equity: Rate | None = None
    capm: CapmIn | None = None
    cost_of_debt: Rate | None = None
    wacc_tax_rate: Rate | None = None
    target_debt_weight: Rate | None = None
    dscr_variant: Literal["dscr_historical", "dscr_bank_simplified", "dscr_forward_12m_budget"] = (
        "dscr_historical"
    )
    debt_service: DebtServiceIn | None = None
    maintenance_capex: Money | None = None


class AnalysisCreate(StrictModel):
    current_snapshot_id: UUID
    prior_snapshot_id: UUID | None = None
    parameters: AnalysisParametersIn = Field(default_factory=AnalysisParametersIn)


class ReasonOut(BaseModel):
    code: str
    message: str


class InputOut(BaseModel):
    ref: str
    period: str
    value: str | None


class MetricOut(BaseModel):
    metric_id: str
    name: str
    formula: str
    status: str
    value: str | None
    unit: str
    variants: dict[str, str]
    reasons: list[ReasonOut]
    inputs: list[InputOut]


class ValidationOut(BaseModel):
    code: str
    severity: str
    statement: str
    message: str
    refs: list[str]


class AnalysisSummaryOut(BaseModel):
    id: UUID
    entity_id: UUID
    current_snapshot_id: UUID
    prior_snapshot_id: UUID | None
    formula_set: str
    formula_set_digest: str
    engine_sources_sha256: str
    parameters_hash: str
    blocked: bool
    created_by: UUID
    created_at: datetime


class AnalysisOut(AnalysisSummaryOut):
    parameters: dict[str, object]
    validation: list[ValidationOut]
    results: list[MetricOut]


# --- documents (M3.2) ---------------------------------------------------------------------


class DocumentOut(BaseModel):
    id: UUID
    entity_id: UUID
    kind: str
    original_name: str
    sha256: str
    size_bytes: int
    status: str
    malware_scan_status: str
    uploaded_by: UUID
    uploaded_at: datetime
    updated_at: datetime


class ExtractedItemOut(BaseModel):
    column: str
    code: str
    value: str
    source_ref: dict[str, str]
    label: str | None


class ExtractionIssueOut(BaseModel):
    code: str
    severity: str
    location: str


class ExtractionOut(BaseModel):
    id: UUID
    method: str
    parser_version: str
    outcome: str
    error_code: str | None
    issues: list[ExtractionIssueOut]
    validation: list[ValidationOut]
    period_start: date | None
    period_end: date | None
    schema_: str | None = Field(serialization_alias="schema")
    complete: bool | None
    started_at: datetime
    finished_at: datetime
    items: list[ExtractedItemOut]


class ReviewLineOut(BaseModel):
    column: str
    code: str
    label: str
    value: str
    extracted_value: str | None  # None: added by a correction
    corrected: bool
    correction_id: UUID | None
    source_ref: dict[str, str] | None
    total: bool  # a node of the chart with components (shown with a double rule)


class CorrectionOut(BaseModel):
    id: UUID
    column: str
    code: str
    value: str | None  # None: the line was removed
    reason: str
    created_by: UUID
    created_at: datetime


class ReviewOut(BaseModel):
    """The statement under review: extracted values with the corrections applied, and the
    engine validation of that statement (the anomaly report)."""

    lines: list[ReviewLineOut]
    removed: list[str]  # "<column>:<code>" of extracted lines removed by a correction
    corrections: list[CorrectionOut]
    validation: list[ValidationOut]
    blocking: bool
    # Digest of this review: /confirm requires it, so a confirmation is bound to what the
    # user saw (review M3.4 F-01).
    token: str


class DocumentDetailOut(DocumentOut):
    extraction: ExtractionOut | None
    review: ReviewOut | None = None
    snapshot_id: UUID | None = None


Reason = Annotated[str, Field(min_length=3, max_length=500, pattern=PRINTABLE_PATTERN)]


class CorrectionCreate(StrictModel):
    column: Literal["current", "comparative"]
    code: CanonicalCode
    value: Money | None  # null removes the line
    reason: Reason


class RejectCreate(StrictModel):
    reason: Reason


class ConfirmCreate(StrictModel):
    review_token: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConfirmOut(BaseModel):
    document: DocumentOut
    snapshot: SnapshotOut
