"""AnalysisView (RULES §3.1), duration classes (§5.3) and compatibility (§3.3)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from forge.finance.engine.chart import Schema
from forge.finance.engine.model import MetricResult, Reason, Statement, Status
from forge.finance.engine.registry import FORMULA_SET_DIGEST
from forge.finance.intelligence.errors import InvariantViolation, RequestError, RequestErrorCode
from forge.finance.intelligence.tables import COMPATIBLE_FORMULA_SETS
from forge.finance.intelligence.view import AnalysisView, canonical_id, check_compatible
from tests.finance.intelligence.helpers import (
    FS,
    D,
    engine_view,
    mr,
    view,
)

UUID_UPPER = "0190F0A1-AAAA-7BBB-8CCC-DDDDEEEEFFFF"


def _row(r: MetricResult) -> dict:
    """``metric_value`` row as written by forge.finance.persistence (exact text values)."""

    def text(value: Decimal | None) -> str | None:
        return None if value is None else format(value, "f")

    return {
        "metric_id": r.metric_id,
        "status": r.status.value,
        "value_exact": text(r.value),
        "unit": r.unit.value,
        "variants": dict(r.variants),
        "reasons": [{"code": x.code, "message": x.message} for x in r.reasons],
        "inputs": [{"ref": i.ref, "period": i.period, "value": text(i.value)} for i in r.inputs],
    }


def test_registered_digest_is_the_engine_one() -> None:
    assert COMPATIBLE_FORMULA_SETS[FS] == FORMULA_SET_DIGEST


def test_from_stored_equals_from_analysis() -> None:
    live = engine_view(2024)
    stored = AnalysisView.from_stored(
        analysis_id=live.analysis_id,
        entity_id=live.entity_id,
        formula_set=live.formula_set,
        formula_set_digest=live.formula_set_digest,
        blocked=live.blocked,
        current_snapshot_id=live.current_snapshot_id,
        prior_snapshot_id=live.prior_snapshot_id,
        period_start=live.period_start,
        period_end=live.period_end,
        metrics=[_row(r) for r in live.results.values()],
    )
    assert stored.results.keys() == live.results.keys()
    for metric_id, result in live.results.items():
        other = stored.results[metric_id]
        assert other.value == result.value
        assert other.status is result.status
        assert other.reasons == result.reasons
        assert [(i.ref, i.period, i.value) for i in other.inputs] == [
            (i.ref, i.period, i.value) for i in result.inputs
        ]
        assert dict(other.variants) == dict(result.variants)


@pytest.mark.parametrize(
    "patch",
    [
        {"value_exact": 1},
        {"value_exact": "NaN"},
        {"variants": {"average": 1}},
        {"inputs": [{"ref": "EBIT", "period": "next", "value": None}]},
    ],
)
def test_from_stored_rejects_malformed_rows(patch: dict) -> None:
    row = {**_row(mr("ROE", "0.1")), **patch}
    with pytest.raises(ValueError):
        AnalysisView.from_stored(
            analysis_id="a",
            entity_id="e",
            formula_set=FS,
            formula_set_digest=COMPATIBLE_FORMULA_SETS[FS],
            blocked=False,
            current_snapshot_id="s",
            prior_snapshot_id=None,
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            metrics=[row],
        )


def test_view_validation() -> None:
    with pytest.raises(ValueError):
        view("a", 2024, [], period=(date(2024, 2, 1), date(2024, 1, 1)))
    with pytest.raises(ValueError):
        view("a", 2024, [mr("ROE", None, status=Status.OK)])
    with pytest.raises(ValueError):
        view("a", 2024, [mr("ROE", Decimal("Infinity"))])
    good = view("a", 2024, [])
    with pytest.raises(ValueError):
        replace(good, results={"ROE": mr("ROA", "0.1")})


@pytest.mark.parametrize(
    "result",
    [
        mr("ROE", "0.1"),
        mr("ROE", "0.1", status=Status.WARNING, reasons=[Reason("annualized", "x")]),
        mr("ROE", "-0.2", reasons=[Reason("negative_denominator", "x")]),
    ],
)
def test_blocked_view_has_only_not_computable_results(result: MetricResult) -> None:
    """Review M2b.1 P-04: a blocked analysis carries no value and no other status."""
    with pytest.raises(ValueError, match="blocked"):
        view("a", 2024, [result], blocked=True)
    assert view("a", 2024, [result]).metric("ROE").value == result.value
    blocked = view("a", 2024, [mr("ROE", None)], blocked=True)
    assert all(r.status is Status.NOT_COMPUTABLE for r in blocked.results.values())
    with pytest.raises(ValueError, match="blocked"):
        replace(blocked, results={**blocked.results, "ROE": result})


def test_ids_are_canonical() -> None:
    assert canonical_id(UUID_UPPER) == UUID_UPPER.lower()
    assert canonical_id("FORGE-TEST-GI01-A") == "FORGE-TEST-GI01-A"
    v = view(
        UUID_UPPER,
        2024,
        [],
        entity=UUID_UPPER,
        prior_snapshot=UUID_UPPER,
        current_snapshot=UUID_UPPER,
    )
    assert v.analysis_id == v.entity_id == v.current_snapshot_id == v.prior_snapshot_id
    assert v.analysis_id == UUID_UPPER.lower()
    with pytest.raises(TypeError):
        v.results["X"] = mr("ROE", "1")  # type: ignore[index]


def test_usable_values() -> None:
    v = view(
        "a",
        2024,
        [
            mr("PFN_EBITDA", "-3", reasons=[Reason("negative_denominator", "L'EBITDA è negativo")]),
            mr("ROE", "0.1"),
        ],
    )
    assert v.usable("PFN_EBITDA") is None
    assert v.usable("ROE") == D("0.1")
    assert v.usable("ROA") is None


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2024, 1, 1), date(2024, 12, 31), "12m"),  # 366 days
        (date(2023, 1, 1), date(2023, 12, 31), "12m"),  # 365 days
        (date(2024, 7, 1), date(2024, 12, 31), "d184"),
        (date(2023, 3, 1), date(2024, 2, 29), "12m"),
        (date(2024, 2, 29), date(2025, 2, 28), "12m"),
        (date(2024, 1, 2), date(2024, 12, 31), "d365"),
    ],
)
def test_duration_class(start: date, end: date, expected: str) -> None:
    assert view("a", 2024, [], period=(start, end)).duration_class == expected


@given(
    start=st.dates(min_value=date(2000, 1, 1), max_value=date(2090, 12, 31)),
    days=st.integers(min_value=0, max_value=800),
)
def test_duration_matches_the_engine_statement(start: date, days: int) -> None:
    end = start + timedelta(days=days)
    s = Statement("FORGE-TEST", start, end, Schema.ORDINARIO, "manual", True, {})
    v = view("a", 2024, [], period=(start, end))
    assert (v.period_days, v.is_twelve_months) == (s.period_days, s.is_twelve_months)


def test_compatibility() -> None:
    check_compatible(view("a", 2024, []))
    for patch in ({"formula_set": "fs-9.9.9"}, {"formula_set_digest": "0" * 64}):
        with pytest.raises(RequestError) as error:
            check_compatible(replace(view("a", 2024, []), **patch))
        assert error.value.code is RequestErrorCode.FORMULA_SET_MISMATCH
        assert error.value.status == 422


def test_required_value_after_blocking_reason_is_a_violation() -> None:
    with pytest.raises(InvariantViolation):
        view("a", 2024, [mr("ROE", None)]).required("ROE")
