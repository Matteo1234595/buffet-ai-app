"""Reasons: registry, ref tokens, precedence, ordering and de-duplication (RULES §4.3 - §4.7)."""

from __future__ import annotations

import pytest

from forge.finance.engine.model import Reason
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.reasons import (
    RANK,
    REASON_SPECS,
    SPECS,
    OrderingContext,
    ReasonCode,
    ReasonKind,
    analysis_token,
    entity_token,
    finalize,
    metric_token,
    param_token,
    reason,
    result_token,
    select,
    sort_key,
)

RC = ReasonCode
CTX = OrderingContext(("ROE", "ROA", "NET_MARGIN"), {"a0": 0, "a1": 1, "a2": 2}, {"e0": 0, "e1": 1})


def test_registry_covers_every_code_in_rank_order() -> None:
    assert [s.code for s in REASON_SPECS] == list(ReasonCode)
    blocking = [s.code.value for s in REASON_SPECS if s.kind is ReasonKind.BLOCKING]
    assert blocking == [
        "insufficient_history",
        "analysis_blocked",
        "variant_mismatch",
        "period_length_differs",
        "input_not_computable",
        "input_not_interpretable",
        "non_positive_base",
        "zero_denominator",
        "insufficient_members",
    ]
    assert RANK[RC.PARAMETER_DIFFERS] < RANK[RC.ILLUSTRATIVE_POLICY]
    assert SPECS[RC.INPUT_NOT_COMPUTABLE].message == "Dato di input non calcolabile dal motore."


def test_tokens() -> None:
    assert metric_token("ROE", "a") == "metric:ROE@a"
    assert result_token("DUPONT3.NM", "a") == "result:DUPONT3.NM@a"
    assert analysis_token("a") == "analysis:a"
    assert entity_token("e") == "entity:e"
    assert param_token("vat_rate") == "param:vat_rate"


def test_empty_ref_only_where_allowed() -> None:
    assert reason(RC.INSUFFICIENT_MEMBERS, []).reason.ref == ()
    assert reason(RC.ILLUSTRATIVE_POLICY, []).reason.ref == ()
    with pytest.raises(InvariantViolation):
        reason(RC.INPUT_WARNING, [])


def test_engine_reasons_take_the_ref_and_follow() -> None:
    group = reason(RC.INPUT_WARNING, ["metric:ROE@a0"], [Reason("annualized", "m")])
    outcome = finalize([group], CTX)
    assert not outcome.blocked
    assert [(r.code, r.source, r.ref) for r in outcome.reasons] == [
        ("input_warning", "intelligence", ("metric:ROE@a0",)),
        ("annualized", "engine", ("metric:ROE@a0",)),
    ]


def test_precedence() -> None:
    history = reason(RC.INSUFFICIENT_HISTORY, ["analysis:a1"])
    blocked = reason(RC.ANALYSIS_BLOCKED, ["analysis:a0"])
    blocking = reason(RC.VARIANT_MISMATCH, ["metric:ROE@a0", "metric:ROE@a1"])
    warning = reason(RC.PRIOR_SNAPSHOT_DIFFERS, ["analysis:a1"])
    assert select([warning, blocking, blocked, history]) == [history]
    assert select([warning, blocking, blocked]) == [blocked]
    assert select([warning, blocking]) == [blocking]
    assert select([warning]) == [warning]
    assert finalize([warning, blocking], CTX).blocked
    assert finalize([], CTX).reasons == ()


def test_ordering_key() -> None:
    late_roe = reason(RC.INPUT_NOT_COMPUTABLE, ["metric:ROE@a1"])
    early_nm = reason(RC.INPUT_NOT_COMPUTABLE, ["metric:NET_MARGIN@a0"])
    pair = reason(RC.PARAMETER_DIFFERS, ["metric:ROA@a0", "metric:ROA@a1", "param:vat_rate"])
    entities = reason(RC.PERIOD_DIFFERS, ["entity:e0", "entity:e1"])
    assert sort_key(late_roe, CTX) == (RANK[RC.INPUT_NOT_COMPUTABLE], 0, (1,))
    assert sort_key(early_nm, CTX) == (RANK[RC.INPUT_NOT_COMPUTABLE], 2, (0,))
    assert sort_key(pair, CTX) == (RANK[RC.PARAMETER_DIFFERS], 1, (0, 1))
    assert sort_key(entities, CTX) == (RANK[RC.PERIOD_DIFFERS], 0, (0, 1))
    result = reason(RC.INPUT_WARNING, ["metric:ROE@a2", "result:DUPONT3.NM@a1"])
    assert sort_key(result, CTX)[2] == (2, 1)
    outcome = finalize([early_nm, late_roe], CTX)
    assert [r.ref for r in outcome.reasons] == [("metric:ROE@a1",), ("metric:NET_MARGIN@a0",)]


def test_undeclared_input_is_a_violation() -> None:
    with pytest.raises(InvariantViolation):
        sort_key(reason(RC.INPUT_WARNING, ["metric:EBIT@a0"]), CTX)


def test_deduplication_removes_engine_reasons_with_their_intro() -> None:
    engine = [Reason("annualized", "m")]
    first = reason(RC.INPUT_WARNING, ["metric:ROE@a1"], engine)
    again = reason(RC.INPUT_WARNING, ["metric:ROE@a1"], engine)
    other = reason(RC.INPUT_WARNING, ["metric:ROE@a0"], engine)
    outcome = finalize([first, again, other], CTX)
    assert [(r.code, r.ref) for r in outcome.reasons] == [
        ("input_warning", ("metric:ROE@a0",)),
        ("annualized", ("metric:ROE@a0",)),
        ("input_warning", ("metric:ROE@a1",)),
        ("annualized", ("metric:ROE@a1",)),
    ]


def test_as_dict() -> None:
    group = reason(RC.MEMBERS_EXCLUDED, ["entity:e1"])
    assert group.reason.as_dict() == {
        "code": "members_excluded",
        "source": "intelligence",
        "ref": ["entity:e1"],
        "message": SPECS[RC.MEMBERS_EXCLUDED].message,
    }
