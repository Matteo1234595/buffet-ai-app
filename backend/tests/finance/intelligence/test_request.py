"""Request schema (RULES §5.5), series and groups (§5.1, §8) and their errors (§5.6)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from forge.finance.intelligence.errors import (
    ERROR_STATUS,
    RequestError,
    RequestErrorCode,
)
from forge.finance.intelligence.request import (
    Decomposition,
    Kind,
    build_group,
    build_series,
    canonical_request,
    lookup,
    parse_request,
    request_hash,
)
from tests.finance.intelligence.helpers import view

E = RequestErrorCode
U1 = "0190f0a1-aaaa-7bbb-8ccc-000000000001"


def ids(n: int) -> list[str]:
    return [f"a{i}" for i in range(n)]


def _error(raw: dict[str, Any]) -> RequestErrorCode:
    with pytest.raises(RequestError) as caught:
        parse_request(raw)
    return caught.value.code


def test_statuses_follow_the_spec() -> None:
    assert ERROR_STATUS[E.ANALYSIS_NOT_FOUND] == 404
    assert ERROR_STATUS[E.ENTITY_WRITE_FORBIDDEN] == 403
    assert ERROR_STATUS[E.POLICY_NOT_FOUND] == 404
    assert ERROR_STATUS[E.POLICY_FORBIDDEN] == 403
    assert ERROR_STATUS[E.DUPLICATE_PERIOD] == 422
    assert set(ERROR_STATUS) == set(E)
    assert RequestError(E.MIXED_ENTITIES).status == 422
    assert str(RequestError(E.MIXED_ENTITIES)) == "mixed_entities"


def test_valid_requests() -> None:
    trend = parse_request({"kind": "trend", "analysis_ids": [U1.upper(), "a2"], "metrics": ["ROE"]})
    assert trend.kind is Kind.TREND and trend.analysis_ids == (U1, "a2")
    dec = parse_request(
        {"kind": "decomposition", "analysis_ids": ["a"], "decompositions": ["BRIDGE", "DUPONT3"]}
    )
    assert dec.decompositions == (Decomposition.DUPONT3, Decomposition.BRIDGE)
    cmp_ = parse_request(
        {
            "kind": "entity_comparison",
            "analysis_ids": ids(20),
            "metrics": ["ROE", "EBITDA"],
            "reference_entity_id": "beta",
        }
    )
    assert cmp_.reference_entity_id == "beta" and cmp_.metrics == ("ROE", "EBITDA")
    alert = parse_request(
        {
            "kind": "alert_evaluation",
            "analysis_ids": ["a"],
            "policy": {"key": "forge-illustrative@rs-1.0.0"},
        }
    )
    assert alert.policy is not None and alert.policy.as_dict() == {
        "key": "forge-illustrative@rs-1.0.0"
    }
    tenant = parse_request(
        {
            "kind": "alert_evaluation",
            "analysis_ids": ["a"],
            "policy": {"id": U1.upper(), "version": 2},
        }
    )
    assert tenant.policy is not None and tenant.policy.as_dict() == {"id": U1, "version": 2}


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ({"kind": "forecast"}, E.UNKNOWN_KIND),
        ({"analysis_ids": ["a"]}, E.UNKNOWN_KIND),
        (
            {"kind": "trend", "analysis_ids": ids(2), "metrics": ["ROE"], "policy": {}},
            E.UNEXPECTED_FIELD,
        ),
        ({"kind": "trend", "analysis_ids": ids(2)}, E.MISSING_FIELD),
        ({"kind": "alert_evaluation", "analysis_ids": ids(1)}, E.POLICY_REQUIRED),
        ({"kind": "trend", "analysis_ids": "a", "metrics": ["ROE"]}, E.MISSING_FIELD),
        ({"kind": "trend", "analysis_ids": ["a", 3], "metrics": ["ROE"]}, E.MISSING_FIELD),
        ({"kind": "trend", "analysis_ids": ids(1), "metrics": ["ROE"]}, E.INSUFFICIENT_PERIODS),
        ({"kind": "trend", "analysis_ids": ids(11), "metrics": ["ROE"]}, E.TOO_MANY_ANALYSES),
        (
            {"kind": "decomposition", "analysis_ids": [], "decompositions": ["ROI2"]},
            E.INSUFFICIENT_PERIODS,
        ),
        (
            {"kind": "alert_evaluation", "analysis_ids": [], "policy": {"key": "k"}},
            E.INSUFFICIENT_PERIODS,
        ),
        (
            {
                "kind": "entity_comparison",
                "analysis_ids": ids(1),
                "metrics": ["ROE"],
                "reference_entity_id": "e",
            },
            E.GROUP_TOO_SMALL,
        ),
        (
            {
                "kind": "entity_comparison",
                "analysis_ids": ids(21),
                "metrics": ["ROE"],
                "reference_entity_id": "e",
            },
            E.TOO_MANY_ANALYSES,
        ),
        ({"kind": "trend", "analysis_ids": ids(2), "metrics": []}, E.METRIC_NOT_ALLOWED),
        ({"kind": "trend", "analysis_ids": ids(2), "metrics": ["ZSCORE"]}, E.METRIC_NOT_ALLOWED),
        (
            {"kind": "trend", "analysis_ids": ids(2), "metrics": ["ROE", "ROE"]},
            E.METRIC_NOT_ALLOWED,
        ),
        ({"kind": "trend", "analysis_ids": ids(2), "metrics": "ROE"}, E.METRIC_NOT_ALLOWED),
        (
            {"kind": "decomposition", "analysis_ids": ids(1), "decompositions": []},
            E.DECOMPOSITION_NOT_ALLOWED,
        ),
        (
            {"kind": "decomposition", "analysis_ids": ids(1), "decompositions": ["CAGR"]},
            E.DECOMPOSITION_NOT_ALLOWED,
        ),
        (
            {"kind": "decomposition", "analysis_ids": ids(1), "decompositions": ["ROI2", "ROI2"]},
            E.DECOMPOSITION_NOT_ALLOWED,
        ),
        (
            {
                "kind": "entity_comparison",
                "analysis_ids": ids(2),
                "metrics": ["ROE"],
                "reference_entity_id": None,
            },
            E.REFERENCE_ENTITY_INVALID,
        ),
        ({"kind": "alert_evaluation", "analysis_ids": ids(1), "policy": "k"}, E.POLICY_REQUIRED),
        (
            {"kind": "alert_evaluation", "analysis_ids": ids(1), "policy": {"key": "k", "id": "x"}},
            E.UNEXPECTED_FIELD,
        ),
        (
            {"kind": "alert_evaluation", "analysis_ids": ids(1), "policy": {"key": 1}},
            E.POLICY_REQUIRED,
        ),
        (
            {"kind": "alert_evaluation", "analysis_ids": ids(1), "policy": {"id": "x", "other": 1}},
            E.UNEXPECTED_FIELD,
        ),
        (
            {"kind": "alert_evaluation", "analysis_ids": ids(1), "policy": {"id": "x"}},
            E.MISSING_FIELD,
        ),
        (
            {
                "kind": "alert_evaluation",
                "analysis_ids": ids(1),
                "policy": {"id": U1, "version": True},
            },
            E.POLICY_REQUIRED,
        ),
    ],
)
def test_request_errors(raw: dict[str, Any], code: RequestErrorCode) -> None:
    assert _error(raw) is code


def _series_error(views: list) -> RequestErrorCode:
    with pytest.raises(RequestError) as caught:
        build_series(views)
    return caught.value.code


def test_series_errors_and_order() -> None:
    a = [view(f"a{y}", y, []) for y in (2024, 2022, 2023)]
    assert [v.analysis_id for v in build_series(a).views] == ["a2022", "a2023", "a2024"]
    assert _series_error([]) is E.INSUFFICIENT_PERIODS
    assert _series_error([view(f"a{y}", y, []) for y in range(2000, 2011)]) is E.TOO_MANY_ANALYSES
    assert _series_error([a[0], view("b", 2023, [], entity="other")]) is E.MIXED_ENTITIES
    assert _series_error([a[0], view("b", 2024, [])]) is E.DUPLICATE_PERIOD
    assert _series_error([a[0], a[1]]) is E.NON_CONSECUTIVE_PERIODS
    gap = view("g", 2023, [], period=(date(2023, 1, 2), date(2023, 12, 31)))
    assert _series_error([a[1], gap]) is E.NON_CONSECUTIVE_PERIODS
    wrong = replace(a[0], formula_set_digest="0" * 64)
    assert _series_error([wrong, a[2]]) is E.FORMULA_SET_MISMATCH


def test_group_errors() -> None:
    members = [view(f"a_{e}", 2024, [], entity=e) for e in ("alfa", "beta")]
    group = build_group(members, "beta")
    assert group.reference.entity_id == "beta" and group.positions == {"a_alfa": 0, "a_beta": 1}
    for views, ref, code in (
        (members[:1], "beta", E.GROUP_TOO_SMALL),
        ([view(f"a{i}", 2024, [], entity=f"e{i}") for i in range(21)], "e0", E.TOO_MANY_ANALYSES),
        ([members[0], view("x", 2023, [], entity="alfa")], "alfa", E.DUPLICATE_ENTITY),
        (members, "gamma", E.REFERENCE_ENTITY_INVALID),
        ([members[0], replace(members[1], formula_set="fs-1.0.0")], "beta", E.FORMULA_SET_MISMATCH),
    ):
        with pytest.raises(RequestError) as caught:
            build_group(views, ref)
        assert caught.value.code is code


def test_lookup() -> None:
    v = view(U1, 2024, [])
    assert lookup([U1.upper()], {v.analysis_id: v}) == [v]
    with pytest.raises(RequestError) as caught:
        lookup(["missing"], {v.analysis_id: v})
    assert caught.value.code is E.ANALYSIS_NOT_FOUND


def test_canonical_request_and_hash() -> None:
    raw = {"metrics": ["ROE", "EBITDA_MARGIN"], "analysis_ids": ["a3", "a1"], "kind": "trend"}
    request = parse_request(raw)
    canonical = canonical_request(request, ["a1", "a3"])
    assert canonical == {
        "kind": "trend",
        "analysis_ids": ["a1", "a3"],
        "metrics": ["ROE", "EBITDA_MARGIN"],
    }
    same = canonical_request(parse_request(dict(reversed(list(raw.items())))), ["a1", "a3"])
    assert request_hash(canonical) == request_hash(same)
    assert len(request_hash(canonical)) == 64
    dec = parse_request(
        {"kind": "decomposition", "analysis_ids": ["a"], "decompositions": ["VOLMARGIN", "DUPONT5"]}
    )
    assert canonical_request(dec, ["a"])["decompositions"] == ["DUPONT5", "VOLMARGIN"]
    cmp_ = parse_request(
        {
            "kind": "entity_comparison",
            "analysis_ids": ["b", "a"],
            "metrics": ["ROE"],
            "reference_entity_id": U1.upper(),
        }
    )
    assert canonical_request(cmp_, ["b", "a"])["reference_entity_id"] == U1
    alert = parse_request(
        {
            "kind": "alert_evaluation",
            "analysis_ids": ["a"],
            "policy": {"key": "forge-illustrative@rs-1.0.0"},
        }
    )
    assert canonical_request(alert, ["a"], ["COE-05"])["disabled_rules"] == ["COE-05"]
    assert canonical_request(alert, ["a"])["disabled_rules"] == []


# --- hostile bodies (review M2b.1 P-01, P-03) ----------------------------------------------
TREND: dict[str, Any] = {"kind": "trend", "analysis_ids": ["a", "b"], "metrics": ["ROE"]}
ALERT: dict[str, Any] = {"kind": "alert_evaluation", "analysis_ids": ["a"]}
COMPARISON: dict[str, Any] = {
    "kind": "entity_comparison",
    "analysis_ids": ["a", "b"],
    "metrics": ["ROE"],
    "reference_entity_id": "beta",
}
BAD_IDS = [
    "",
    "a\x00b",
    "\u202eabc",
    "ab\u2066c",
    "a\u200bb",
    "a\u2028b",
    "a\u2029b",
    "a\nb",
    "\ue000",
    "x" * 129,
    "x" * 10_000_000,
    3,
    None,
    ["a"],
    {"a": 1},
]


@pytest.mark.parametrize("body", [None, [], ["kind", "trend"], "trend", 3, 2.5, True, b"{}"])
def test_non_object_body_is_a_request_error(body: object) -> None:
    with pytest.raises(RequestError) as caught:
        parse_request(body)
    assert caught.value.code is E.UNKNOWN_KIND and caught.value.status == 422


@pytest.mark.parametrize("kind", [None, 3, ["trend"], {"trend": 1}, "TREND", ""])
def test_kind_must_be_a_known_string(kind: object) -> None:
    assert _error({**TREND, "kind": kind}) is E.UNKNOWN_KIND


@pytest.mark.parametrize("bad", BAD_IDS)
def test_malformed_analysis_id_is_422(bad: object) -> None:
    code = _error({**TREND, "analysis_ids": ["a", bad]})
    assert code is E.MISSING_FIELD and ERROR_STATUS[code] == 422


@pytest.mark.parametrize("bad", BAD_IDS)
def test_malformed_reference_entity_is_422(bad: object) -> None:
    code = _error({**COMPARISON, "reference_entity_id": bad})
    assert code is E.REFERENCE_ENTITY_INVALID and ERROR_STATUS[code] == 422


def test_identifier_bounds() -> None:
    longest = "x" * 128
    assert parse_request({**TREND, "analysis_ids": [longest, "b"]}).analysis_ids[0] == longest
    accented = parse_request({**COMPARISON, "reference_entity_id": "FORGE-TEST-Società"})
    assert accented.reference_entity_id == "FORGE-TEST-Società"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("analysis_ids", ["a"] * 1_000_000, E.TOO_MANY_ANALYSES),
        ("analysis_ids", [["a"]] * 11, E.TOO_MANY_ANALYSES),
        ("metrics", ["ROE"] * 1_000_000, E.METRIC_NOT_ALLOWED),
        ("metrics", [["ROE"]], E.METRIC_NOT_ALLOWED),
        ("metrics", [{"ROE": 1}], E.METRIC_NOT_ALLOWED),
    ],
)
def test_oversized_and_nested_lists(field: str, value: object, code: RequestErrorCode) -> None:
    assert _error({**TREND, field: value}) is code


def _deep(depth: int) -> object:
    nested: object = "DUPONT3"
    for _ in range(depth):
        nested = [nested]
    return nested


@pytest.mark.parametrize(
    "value",
    [
        ["DUPONT3"] * 6,
        [_deep(100_000)],
        [["DUPONT3"], "ROI2"],
        [{"DUPONT3": 1}],
        _deep(100_000),
    ],
)
def test_decompositions_bounded_and_flat(value: object) -> None:
    raw = {"kind": "decomposition", "analysis_ids": ["a"], "decompositions": value}
    assert _error(raw) is E.DECOMPOSITION_NOT_ALLOWED


@pytest.mark.parametrize(
    ("policy", "code"),
    [
        (None, E.POLICY_REQUIRED),
        ([], E.POLICY_REQUIRED),
        ("forge-illustrative@rs-1.0.0", E.POLICY_REQUIRED),
        ({"key": ""}, E.POLICY_REQUIRED),
        ({"key": "forge-illustrative@rs-1.0.0\u202e"}, E.POLICY_REQUIRED),
        ({"key": "x" * 129}, E.POLICY_REQUIRED),
        ({"key": ["forge-illustrative@rs-1.0.0"]}, E.POLICY_REQUIRED),
        ({"key": "forge-other@rs-1.0.0"}, E.POLICY_NOT_FOUND),
        ({"id": "x", "version": 1}, E.POLICY_REQUIRED),
        ({"id": U1 + "\x00", "version": 1}, E.POLICY_REQUIRED),
        ({"id": 7, "version": 1}, E.POLICY_REQUIRED),
        ({"id": U1, "version": 0}, E.POLICY_REQUIRED),
        ({"id": U1, "version": -1}, E.POLICY_REQUIRED),
        ({"id": U1, "version": 2**31}, E.POLICY_REQUIRED),
        ({"id": U1, "version": 10**400}, E.POLICY_REQUIRED),
        ({"id": U1, "version": 1.0}, E.POLICY_REQUIRED),
        ({"id": U1, "version": "1"}, E.POLICY_REQUIRED),
        ({"id": U1, "version": None}, E.POLICY_REQUIRED),
        ({"id": U1}, E.MISSING_FIELD),
        ({"id": U1, "version": 1, "extra": 1}, E.UNEXPECTED_FIELD),
    ],
)
def test_policy_reference_shapes(policy: object, code: RequestErrorCode) -> None:
    assert _error({**ALERT, "policy": policy}) is code


def test_shape_errors_are_never_404() -> None:
    """RULES §12.1.8 / ADR-013: 404 only for a well-formed reference to an invisible
    resource; every shape error above is 422."""
    assert _error({**ALERT, "policy": {"key": "forge-other@rs-1.0.0"}}) is E.POLICY_NOT_FOUND
    for policy in ({"id": "x", "version": 1}, {"key": 1}, None):
        assert ERROR_STATUS[_error({**ALERT, "policy": policy})] == 422


def test_policy_version_bounds() -> None:
    for version in (1, 2**31 - 1):
        parsed = parse_request({**ALERT, "policy": {"id": U1, "version": version}})
        assert parsed.policy is not None and parsed.policy.version == version
