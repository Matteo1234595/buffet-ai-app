"""End-to-end runs (``execute``), canonical order and hashes (RULES §5.5, §16.6), registry
digest (§16.1)."""

from __future__ import annotations

import pytest

from forge.finance.intelligence import RULE_SET
from forge.finance.intelligence.output import (
    FAMILIES,
    IntelligenceUnit,
    IntelligenceValue,
    results_hash,
    sort_values,
    value_sort_key,
)
from forge.finance.intelligence.registry import RULE_SET_DIGEST, registry_payload
from forge.finance.intelligence.run import execute
from tests.finance.intelligence.helpers import engine_view, view

YEARS = (2023, 2024, 2025)


def _views() -> dict:
    views = {v.analysis_id: v for v in (engine_view(y) for y in YEARS)}
    for entity in ("FORGE-TEST-BETA", "FORGE-TEST-GAMMA"):
        v = engine_view(2025, entity=entity)
        views[v.analysis_id] = v
    return views


def test_trend_run() -> None:
    views = _views()
    raw = {
        "kind": "trend",
        "analysis_ids": [f"FORGE-TEST-ALFA-a{y}" for y in reversed(YEARS)],
        "metrics": ["ROE", "EBITDA"],
    }
    result = execute(raw, views)
    assert result.canonical_request["analysis_ids"] == [f"FORGE-TEST-ALFA-a{y}" for y in YEARS]
    ids = [v.result_id for v in result.values]
    assert ids[:4] == ["DELTA_ABS:ROE", "DELTA_ABS:ROE", "DELTA_ABS:EBITDA", "DELTA_ABS:EBITDA"]
    assert ids[-1] == "TREND.WORSENING_RUN:EBITDA"
    again = execute(dict(reversed(list(raw.items()))), views)
    assert again.values == result.values
    assert again.results_hash == result.results_hash
    assert again.request_hash == result.request_hash


def test_decomposition_and_comparison_runs() -> None:
    views = _views()
    dec = execute(
        {
            "kind": "decomposition",
            "analysis_ids": [f"FORGE-TEST-ALFA-a{y}" for y in YEARS],
            "decompositions": ["VOLMARGIN", "DUPONT3", "BRIDGE"],
        },
        views,
    )
    families = [value_sort_key(v, (), {k: i for i, k in enumerate(views)})[0] for v in dec.values]
    assert families == sorted(families)
    cmp_ = execute(
        {
            "kind": "entity_comparison",
            "analysis_ids": [
                "FORGE-TEST-GAMMA-a2025",
                "FORGE-TEST-ALFA-a2025",
                "FORGE-TEST-BETA-a2025",
            ],
            "metrics": ["ROE"],
            "reference_entity_id": "FORGE-TEST-ALFA",
        },
        views,
    )
    assert [v.result_id for v in cmp_.values] == [
        "CMP.VALUE:ROE@FORGE-TEST-GAMMA",
        "CMP.VALUE:ROE@FORGE-TEST-ALFA",
        "CMP.VALUE:ROE@FORGE-TEST-BETA",
        "CMP.DIFF_REF:ROE@FORGE-TEST-GAMMA",
        "CMP.DIFF_REF:ROE@FORGE-TEST-BETA",
        "CMP.MEDIAN:ROE",
    ]
    median = cmp_.values[-1]
    assert (
        median.entity_id == "FORGE-TEST-ALFA"
        and median.value == views["FORGE-TEST-ALFA-a2025"].metric("ROE").value
    )


def test_alert_evaluation_is_not_executed_here() -> None:
    views = _views()
    with pytest.raises(NotImplementedError):
        execute(
            {
                "kind": "alert_evaluation",
                "analysis_ids": ["FORGE-TEST-ALFA-a2025"],
                "policy": {"key": "forge-illustrative@rs-1.0.0"},
            },
            views,
        )


def test_results_hash_is_order_sensitive_and_includes_evaluations() -> None:
    views = _views()
    values = execute(
        {
            "kind": "trend",
            "analysis_ids": ["FORGE-TEST-ALFA-a2024", "FORGE-TEST-ALFA-a2025"],
            "metrics": ["ROE"],
        },
        views,
    ).values
    assert results_hash(values) != results_hash(tuple(reversed(values)))
    assert results_hash(values) != results_hash(values, [{"rule_id": "LIV-01"}])


def test_sort_key_components() -> None:
    a = view("a", 2024, [])
    rows = [
        IntelligenceValue(
            rid, "e", "a", a.period_end, a.metric("ROE").status, None, IntelligenceUnit.EUR, (), ()
        )
        for rid in (
            "SHAPLEY.ROI2.RESIDUAL",
            "BRIDGE.RESIDUAL",
            "BRIDGE:ADJUSTMENTS",
            "BRIDGE:CE.A.1",
            "VOLMARGIN.MARGIN",
            "CMP.MEDIAN:ROE",
            "DUPONT5.CHECK",
        )
    ]
    ordered = [v.result_id for v in sort_values(rows, ["ROE"], {"a": 0})]
    assert ordered == [
        "CMP.MEDIAN:ROE",
        "DUPONT5.CHECK",
        "BRIDGE:CE.A.1",
        "BRIDGE:ADJUSTMENTS",
        "BRIDGE.RESIDUAL",
        "VOLMARGIN.MARGIN",
        "SHAPLEY.ROI2.RESIDUAL",
    ]
    bad = IntelligenceValue(
        "ZSCORE.X",
        "e",
        "a",
        a.period_end,
        a.metric("ROE").status,
        None,
        IntelligenceUnit.EUR,
        (),
        (),
    )
    with pytest.raises(ValueError):
        value_sort_key(bad, (), {"a": 0})
    assert len(FAMILIES) == 15


def test_registry_digest() -> None:
    payload = registry_payload()
    assert payload["rule_set"] == RULE_SET == "rs-1.0.0"
    assert len(RULE_SET_DIGEST) == 64
    assert payload["method_params"] == sorted(payload["method_params"])  # type: ignore[type-var]
