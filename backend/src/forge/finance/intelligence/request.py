"""Run requests (RULES §5.5), series and groups (§5.1, §8) and their errors (§5.6).

``parse_request`` checks the shape of a request (fields per ``kind``, counts, metrics,
decompositions, reference entity, policy reference); ``build_series`` and ``build_group``
check what needs the loaded views (formula set, entities, periods). Access checks (404/403)
and the policy lookup belong to the persistence and API layers (M2b.4).

Readings of the spec: RULES §21 is the only normative list.
"""

from __future__ import annotations

import hashlib
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from itertools import pairwise
from typing import Final

from forge.finance.engine.registry import REGISTRY
from forge.finance.intelligence.errors import RequestError, RequestErrorCode
from forge.finance.intelligence.output import canonical_json
from forge.finance.intelligence.view import (
    UUID_PATTERN,
    AnalysisView,
    canonical_id,
    check_compatible,
)

_E = RequestErrorCode


class Kind(StrEnum):
    TREND = "trend"
    DECOMPOSITION = "decomposition"
    ENTITY_COMPARISON = "entity_comparison"
    ALERT_EVALUATION = "alert_evaluation"


class Decomposition(StrEnum):
    """In the fixed order of RULES §5.5 (canonical order of ``decompositions``)."""

    DUPONT3 = "DUPONT3"
    DUPONT5 = "DUPONT5"
    ROI2 = "ROI2"
    BRIDGE = "BRIDGE"
    VOLMARGIN = "VOLMARGIN"


ILLUSTRATIVE_POLICY_KEY: Final = "forge-illustrative@rs-1.0.0"
MAX_SERIES: Final = 10
MAX_GROUP: Final = 20
MAX_ID_LENGTH: Final = 128
"""Longest accepted identifier, in code points (a UUID has 36; fixture ids are short)."""
MAX_POLICY_VERSION: Final = 2**31 - 1
"""Policy versions are positive and fit a signed 32-bit integer (review M2b.1 P-01)."""
_SEPARATORS: Final = frozenset("\u2028\u2029")

_FIELDS: Final = {
    Kind.TREND: ("analysis_ids", "metrics"),
    Kind.DECOMPOSITION: ("analysis_ids", "decompositions"),
    Kind.ENTITY_COMPARISON: ("analysis_ids", "metrics", "reference_entity_id"),
    Kind.ALERT_EVALUATION: ("analysis_ids", "policy"),
}
_LIMITS: Final = {  # kind -> (minimum, error below the minimum, maximum)
    Kind.TREND: (2, _E.INSUFFICIENT_PERIODS, MAX_SERIES),
    Kind.DECOMPOSITION: (1, _E.INSUFFICIENT_PERIODS, MAX_SERIES),
    Kind.ALERT_EVALUATION: (1, _E.INSUFFICIENT_PERIODS, MAX_SERIES),
    Kind.ENTITY_COMPARISON: (2, _E.GROUP_TOO_SMALL, MAX_GROUP),
}


@dataclass(frozen=True)
class PolicyRef:
    """``{"id": "<uuid>", "version": <int>}`` or ``{"key": "forge-illustrative@rs-1.0.0"}``.

    Existence, visibility and rule set are checked by M2b.2 / M2b.4."""

    policy_id: str | None = None
    version: int | None = None
    key: str | None = None

    def as_dict(self) -> dict[str, object]:
        if self.key is not None:
            return {"key": self.key}
        return {"id": self.policy_id, "version": self.version}


@dataclass(frozen=True)
class IntelligenceRequest:
    kind: Kind
    analysis_ids: tuple[str, ...]  # canonical ids, in request order
    metrics: tuple[str, ...] = ()
    decompositions: tuple[Decomposition, ...] = ()  # canonical (fixed) order
    reference_entity_id: str | None = None
    policy: PolicyRef | None = None


def _is_identifier(value: object) -> bool:
    """A bounded identifier: a UUID or a fixture string (RULES §5.5, review M2b.1 P-01).

    Non-empty, at most ``MAX_ID_LENGTH`` code points, and none of the characters refused for
    free text by RULES §12.2: control or format characters (Unicode C*, bidirectional
    controls included), line and paragraph separators. Ids are compared exactly, so no
    normalisation is applied."""
    if not isinstance(value, str) or not 0 < len(value) <= MAX_ID_LENGTH:
        return False
    return not any(unicodedata.category(char)[0] == "C" or char in _SEPARATORS for char in value)


def _analysis_ids(raw: object, kind: Kind) -> tuple[str, ...]:
    if not isinstance(raw, list):
        raise RequestError(_E.MISSING_FIELD)
    minimum, too_few, maximum = _LIMITS[kind]
    if len(raw) > maximum:
        raise RequestError(_E.TOO_MANY_ANALYSES)
    if not all(_is_identifier(item) for item in raw):
        raise RequestError(_E.MISSING_FIELD)
    if len(raw) < minimum:
        raise RequestError(too_few)
    return tuple(canonical_id(item) for item in raw)


def _metrics(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list) or not 0 < len(raw) <= len(REGISTRY):
        raise RequestError(_E.METRIC_NOT_ALLOWED)
    if not all(isinstance(m, str) and m in REGISTRY for m in raw) or len(set(raw)) != len(raw):
        raise RequestError(_E.METRIC_NOT_ALLOWED)
    return tuple(raw)


def _decompositions(raw: object) -> tuple[Decomposition, ...]:
    allowed = {d.value for d in Decomposition}
    if not isinstance(raw, list) or not 0 < len(raw) <= len(allowed):
        raise RequestError(_E.DECOMPOSITION_NOT_ALLOWED)
    if not all(isinstance(d, str) and d in allowed for d in raw) or len(set(raw)) != len(raw):
        raise RequestError(_E.DECOMPOSITION_NOT_ALLOWED)
    return tuple(d for d in Decomposition if d.value in raw)


def _policy(raw: object) -> PolicyRef:
    """Shape errors are 422 (``policy_required``); only a well-formed reference to a policy
    that does not exist is 404 ``policy_not_found`` (review M2b.1 P-03)."""
    if not isinstance(raw, Mapping):
        raise RequestError(_E.POLICY_REQUIRED)
    keys = set(raw)
    if "key" in keys:
        if keys != {"key"}:
            raise RequestError(_E.UNEXPECTED_FIELD)
        key = raw["key"]
        if not _is_identifier(key):
            raise RequestError(_E.POLICY_REQUIRED)
        if key != ILLUSTRATIVE_POLICY_KEY:
            raise RequestError(_E.POLICY_NOT_FOUND)
        return PolicyRef(key=key)
    if not keys <= {"id", "version"}:
        raise RequestError(_E.UNEXPECTED_FIELD)
    if keys != {"id", "version"}:
        raise RequestError(_E.MISSING_FIELD)
    policy_id, version = raw["id"], raw["version"]
    if not isinstance(policy_id, str) or not UUID_PATTERN.fullmatch(policy_id):
        raise RequestError(_E.POLICY_REQUIRED)
    if isinstance(version, bool) or not isinstance(version, int):
        raise RequestError(_E.POLICY_REQUIRED)
    if not 1 <= version <= MAX_POLICY_VERSION:
        raise RequestError(_E.POLICY_REQUIRED)
    return PolicyRef(policy_id=canonical_id(policy_id), version=version)


def parse_request(raw: object) -> IntelligenceRequest:
    """Shape checks of RULES §5.5 - §5.6 that need no data.

    ``raw`` is the decoded JSON body, of any type: anything that is not an object, or has no
    string ``kind``, is ``unknown_kind`` (422), never an unhandled exception (P-01)."""
    if not isinstance(raw, Mapping) or not isinstance(raw.get("kind"), str):
        raise RequestError(_E.UNKNOWN_KIND)
    try:
        kind = Kind(raw["kind"])
    except ValueError:
        raise RequestError(_E.UNKNOWN_KIND) from None
    allowed = {"kind", *_FIELDS[kind]}
    if set(raw) - allowed:
        raise RequestError(_E.UNEXPECTED_FIELD)
    for name in _FIELDS[kind]:
        if name not in raw:
            raise RequestError(_E.POLICY_REQUIRED if name == "policy" else _E.MISSING_FIELD)
    analysis_ids = _analysis_ids(raw["analysis_ids"], kind)
    metrics = _metrics(raw["metrics"]) if "metrics" in _FIELDS[kind] else ()
    decompositions = _decompositions(raw["decompositions"]) if kind is Kind.DECOMPOSITION else ()
    reference = None
    if kind is Kind.ENTITY_COMPARISON:
        value = raw["reference_entity_id"]
        if not _is_identifier(value):
            raise RequestError(_E.REFERENCE_ENTITY_INVALID)
        reference = canonical_id(value)
    policy = _policy(raw["policy"]) if kind is Kind.ALERT_EVALUATION else None
    return IntelligenceRequest(kind, analysis_ids, metrics, decompositions, reference, policy)


# --- series and groups (RULES §5.1, §8) ----------------------------------------------------
@dataclass(frozen=True)
class Series:
    """Analyses of one entity, in increasing ``period_end``, consecutive (RULES §5.1)."""

    views: tuple[AnalysisView, ...]

    @property
    def positions(self) -> dict[str, int]:
        return {v.analysis_id: i for i, v in enumerate(self.views)}


@dataclass(frozen=True)
class Group:
    """Analyses of distinct entities in request order, with the reference ``r`` (§8)."""

    views: tuple[AnalysisView, ...]
    reference: AnalysisView

    @property
    def positions(self) -> dict[str, int]:
        return {v.analysis_id: i for i, v in enumerate(self.views)}

    @property
    def entity_positions(self) -> dict[str, int]:
        return {v.entity_id: i for i, v in enumerate(self.views)}


def lookup(analysis_ids: Sequence[str], views: Mapping[str, AnalysisView]) -> list[AnalysisView]:
    found = []
    for analysis_id in analysis_ids:
        view = views.get(canonical_id(analysis_id))
        if view is None:
            raise RequestError(_E.ANALYSIS_NOT_FOUND)
        found.append(view)
    return found


def build_series(views: Sequence[AnalysisView]) -> Series:
    """Formula set, single entity, distinct and consecutive periods (RULES §3.3, §5.1)."""
    if not views:
        raise RequestError(_E.INSUFFICIENT_PERIODS)
    if len(views) > MAX_SERIES:
        raise RequestError(_E.TOO_MANY_ANALYSES)
    for view in views:
        check_compatible(view)
    if len({v.entity_id for v in views}) != 1:
        raise RequestError(_E.MIXED_ENTITIES)
    ordered = sorted(views, key=lambda v: v.period_end)
    if len({v.period_end for v in ordered}) != len(ordered):
        raise RequestError(_E.DUPLICATE_PERIOD)
    for previous, current in pairwise(ordered):
        if previous.period_end + timedelta(days=1) != current.period_start:
            raise RequestError(_E.NON_CONSECUTIVE_PERIODS)
    return Series(tuple(ordered))


def build_group(views: Sequence[AnalysisView], reference_entity_id: str) -> Group:
    """Formula set, distinct entities, reference in the group (RULES §3.3, §8)."""
    if len(views) < 2:
        raise RequestError(_E.GROUP_TOO_SMALL)
    if len(views) > MAX_GROUP:
        raise RequestError(_E.TOO_MANY_ANALYSES)
    for view in views:
        check_compatible(view)
    if len({v.entity_id for v in views}) != len(views):
        raise RequestError(_E.DUPLICATE_ENTITY)
    reference_id = canonical_id(reference_entity_id)
    for view in views:
        if view.entity_id == reference_id:
            return Group(tuple(views), view)
    raise RequestError(_E.REFERENCE_ENTITY_INVALID)


# --- canonical form (RULES §5.5) -----------------------------------------------------------
def canonical_request(
    request: IntelligenceRequest,
    ordered_analysis_ids: Sequence[str],
    disabled_rules: Sequence[str] | None = None,
) -> dict[str, object]:
    """``analysis_ids`` in series order (``period_end``) or request order (comparison);
    ``metrics`` in request order; ``decompositions`` in the fixed order; for
    ``alert_evaluation`` the ``disabled_rules`` computed from the policy (M2b.2)."""
    payload: dict[str, object] = {
        "kind": request.kind.value,
        "analysis_ids": list(ordered_analysis_ids),
    }
    if request.kind in {Kind.TREND, Kind.ENTITY_COMPARISON}:
        payload["metrics"] = list(request.metrics)
    if request.kind is Kind.DECOMPOSITION:
        payload["decompositions"] = [d.value for d in request.decompositions]
    if request.kind is Kind.ENTITY_COMPARISON:
        payload["reference_entity_id"] = request.reference_entity_id
    if request.kind is Kind.ALERT_EVALUATION and request.policy is not None:
        payload["policy"] = request.policy.as_dict()
        payload["disabled_rules"] = list(disabled_rules or ())
    return payload


def request_hash(payload: Mapping[str, object]) -> str:
    return hashlib.sha256(canonical_json(dict(payload))).hexdigest()
