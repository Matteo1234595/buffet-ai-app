"""Request/response models for API v1."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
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
