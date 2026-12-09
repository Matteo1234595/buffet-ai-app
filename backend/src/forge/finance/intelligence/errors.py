"""Errors of the intelligence package (RULES §2.8, §5.6).

``InvariantViolation`` is a bug (or an incompatible formula set): nothing is saved.
``RequestError`` is a rejected request with a stable code; the HTTP layer (M2b.4) maps it to
an RFC 9457 problem with the status declared here. No data value is ever put in an error.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class InvariantViolation(RuntimeError):  # noqa: N818 - domain name used by the spec
    """An identity or a lineage contract of RULES does not hold: this is a bug."""


class RequestErrorCode(StrEnum):
    """Error codes of RULES §5.6 (run request and policy creation)."""

    # Run request (POST /intelligence-runs)
    ANALYSIS_NOT_FOUND = "analysis_not_found"
    ENTITY_WRITE_FORBIDDEN = "entity_write_forbidden"
    UNKNOWN_KIND = "unknown_kind"
    UNEXPECTED_FIELD = "unexpected_field"
    MISSING_FIELD = "missing_field"
    FORMULA_SET_MISMATCH = "formula_set_mismatch"
    TOO_MANY_ANALYSES = "too_many_analyses"
    INSUFFICIENT_PERIODS = "insufficient_periods"
    GROUP_TOO_SMALL = "group_too_small"
    DUPLICATE_PERIOD = "duplicate_period"
    MIXED_ENTITIES = "mixed_entities"
    NON_CONSECUTIVE_PERIODS = "non_consecutive_periods"
    DUPLICATE_ENTITY = "duplicate_entity"
    REFERENCE_ENTITY_INVALID = "reference_entity_invalid"
    METRIC_NOT_ALLOWED = "metric_not_allowed"
    DECOMPOSITION_NOT_ALLOWED = "decomposition_not_allowed"
    POLICY_REQUIRED = "policy_required"
    POLICY_NOT_FOUND = "policy_not_found"
    POLICY_ENTITY_MISMATCH = "policy_entity_mismatch"
    RULE_SET_MISMATCH = "rule_set_mismatch"
    # Policy creation (M2b.2 / M2b.4)
    POLICY_FORBIDDEN = "policy_forbidden"
    POLICY_INCOMPLETE = "policy_incomplete"
    UNKNOWN_RULE = "unknown_rule"
    INVALID_SEVERITY = "invalid_severity"
    PARAMETER_OUT_OF_DOMAIN = "parameter_out_of_domain"
    SUBJECT_NOT_ALLOWED = "subject_not_allowed"
    DUPLICATE_SUBJECT = "duplicate_subject"
    PROVENANCE_NOT_ALLOWED = "provenance_not_allowed"
    INVALID_PROVENANCE_SOURCE = "invalid_provenance_source"
    INVALID_SECTOR_LABEL = "invalid_sector_label"
    INVALID_POLICY_NAME = "invalid_policy_name"


_C = RequestErrorCode
ERROR_STATUS: Final[Mapping[RequestErrorCode, int]] = MappingProxyType(
    {
        _C.ANALYSIS_NOT_FOUND: 404,
        _C.ENTITY_WRITE_FORBIDDEN: 403,
        _C.POLICY_NOT_FOUND: 404,
        _C.POLICY_FORBIDDEN: 403,  # 404 without read access on the entity (RULES §12.1.8)
        **{
            code: 422
            for code in _C
            if code
            not in {
                _C.ANALYSIS_NOT_FOUND,
                _C.ENTITY_WRITE_FORBIDDEN,
                _C.POLICY_NOT_FOUND,
                _C.POLICY_FORBIDDEN,
            }
        },
    }
)
"""Status declared by RULES §5.6 for each code (the API layer builds the RFC 9457 body)."""


class RequestError(ValueError):
    """A request rejected before any result is computed (RULES §5.1, §5.5, §5.6)."""

    def __init__(self, code: RequestErrorCode) -> None:
        super().__init__(code.value)
        self.code = code

    @property
    def status(self) -> int:
        return ERROR_STATUS[self.code]
