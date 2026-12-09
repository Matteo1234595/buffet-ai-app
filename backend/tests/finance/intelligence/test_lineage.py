"""Lineage contract of RULES §3.4 (FI-02) on the engine golden datasets GD-01 ... GD-16.

Two contract tests (AR-06): the shape of the lineage of ``ROE``, ``ROA`` and of the EBITDA
aggregates; the items read from the lineage equal those returned by the engine ``Resolver``
on the same statement. Plus the violations that must raise ``InvariantViolation``.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from forge.finance.engine.analysis import analyze
from forge.finance.engine.model import Analysis, InputRef, Statement, Status
from forge.finance.engine.resolve import Resolver
from forge.finance.intelligence.errors import InvariantViolation
from forge.finance.intelligence.lineage import (
    ADJUSTMENTS,
    average_base,
    bridge_weights,
    ebitda_items,
)
from forge.finance.intelligence.view import AnalysisView
from tests.finance.golden.generate_expected import dataset_paths
from tests.finance.golden.reference import parameters_from_json, statement_from_json
from tests.finance.intelligence.helpers import D, averaged, e09c_views, mr, view

DATASET_COUNT = 16


@cache
def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _cases() -> list[Any]:
    paths = dataset_paths()
    assert len(paths) == DATASET_COUNT
    return [
        pytest.param(path, index, id=f"{path.stem}-{p['name']}")
        for path in paths
        for index, p in enumerate(_load(path)["parameter_sets"])
    ]


def _run(path: Path, index: int) -> tuple[Statement, Analysis, AnalysisView]:
    data = _load(path)
    current = statement_from_json(data["current"])
    prior = None if data.get("prior") is None else statement_from_json(data["prior"])
    params = parameters_from_json(data["parameter_sets"][index]["parameters"])
    analysis = analyze(current, prior, params)
    analysis_view = AnalysisView.from_analysis(
        analysis,
        analysis_id="FORGE-TEST-GD",
        entity_id="FORGE-TEST-ENTITY",
        current_snapshot_id="FORGE-TEST-S1",
        prior_snapshot_id=None,
        period_start=current.period_start,
        period_end=current.period_end,
    )
    return current, analysis, analysis_view


@pytest.mark.parametrize(("path", "index"), _cases())
def test_lineage_contract_on_engine_goldens(path: Path, index: int) -> None:
    statement, analysis, analysis_view = _run(path, index)
    resolver = Resolver(statement)
    for metric_id, stock in (("ROE", "EQUITY"), ("ROA", "TOTAL_ASSETS")):
        result = analysis.results[metric_id]
        if result.status is Status.NOT_COMPUTABLE:
            continue
        base = average_base(analysis_view, metric_id)
        assert base.period_days == statement.period_days
        assert base.annualized == (not statement.is_twelve_months)
        current_stock = analysis.results[stock].value
        assert result.inputs[1].value == current_stock
        if result.variants["average"] == "closing_only":
            assert base.average == current_stock
    if analysis.results["EBITDA"].status is Status.NOT_COMPUTABLE:
        return
    items = ebitda_items(analysis_view)
    for code, value in items.values.items():
        if code != ADJUSTMENTS:
            assert value == resolver.resolve(code), code
    rebuilt = Decimal(0)
    for item, weight in items.weights:
        rebuilt += weight * items.values[item]
    rebuilt += items.values.get(ADJUSTMENTS, Decimal(0))
    assert rebuilt == items.ebitda


def test_every_dataset_exercises_the_contract() -> None:
    usable = 0
    for case in _cases():
        _, analysis, _ = _run(*case.values)  # type: ignore[arg-type]
        usable += analysis.results["ROE"].status is not Status.NOT_COMPUTABLE
    assert usable >= DATASET_COUNT // 2


def test_average_base_closing_only() -> None:
    v = view("a", 2024, [averaged("ROE", "0.25", "100", "400", None)])
    base = average_base(v, "ROE")
    assert base.average == D(400) and not base.annualized and base.period_days == 365


@pytest.mark.parametrize(
    "inputs",
    [
        [
            ("NET_INCOME", "current", 1),
            ("EQUITY", "current", 4),
            ("param:period_days", "current", 365),
        ],
        [
            ("NET_INCOME", "current", 1),
            ("EQUITY", "current", None),
            ("EQUITY", "prior", 4),
            ("param:period_days", "current", 365),
        ],
        [
            ("EQUITY", "current", 4),
            ("NET_INCOME", "current", 1),
            ("EQUITY", "prior", 4),
            ("param:period_days", "current", 365),
        ],
    ],
)
def test_average_base_contract_violations(inputs: list) -> None:
    bad = mr("ROE", "0.25", variants={"average": "avg_two_point"}, inputs=inputs)
    with pytest.raises(InvariantViolation):
        average_base(view("a", 2024, [bad]), "ROE")


def test_average_base_rejects_unknown_variant_and_unusable() -> None:
    odd = mr("ROE", "0.25", variants={"average": "other"})
    with pytest.raises(InvariantViolation):
        average_base(view("a", 2024, [odd]), "ROE")
    with pytest.raises(InvariantViolation):
        average_base(view("a", 2024, [mr("ROE", None)]), "ROE")


def test_missing_metric_in_view_is_a_violation() -> None:
    v = view("a", 2024, [])
    trimmed = replace(v, results={k: r for k, r in v.results.items() if k != "ROE"})
    with pytest.raises(InvariantViolation):
        trimmed.metric("ROE")


def test_bridge_weights() -> None:
    core = dict(bridge_weights("ebitda_core"))
    assert "CE.A.5" not in core and "CE.B.14" not in core
    assert core["CE.A.1"] == 1 and core["CE.B.11"] == -1
    assert bridge_weights("ebitda_adjusted") == bridge_weights("ebitda_reported")
    with pytest.raises(InvariantViolation):
        bridge_weights("other")


def test_ebitda_items_per_variant() -> None:
    for variant in ("ebitda_reported", "ebitda_core", "ebitda_adjusted"):
        _, after = e09c_views(variant)
        items = ebitda_items(after)
        assert items.variant == variant
        if variant == "ebitda_adjusted":
            assert items.values[ADJUSTMENTS] == D("2200.00")


def test_ebitda_items_violations() -> None:
    _, after = e09c_views("ebitda_adjusted")
    ebitda = after.metric("EBITDA")
    no_adjustments = replace(ebitda, inputs=ebitda.inputs[:2])
    broken = replace(after, results={**after.results, "EBITDA": no_adjustments})
    with pytest.raises(InvariantViolation):
        ebitda_items(broken)
    pvo = after.metric("PRODUCTION_VALUE_OPERATING")
    shuffled = replace(pvo, inputs=(pvo.inputs[1], pvo.inputs[0], *pvo.inputs[2:]))
    with pytest.raises(InvariantViolation):
        ebitda_items(
            replace(after, results={**after.results, "PRODUCTION_VALUE_OPERATING": shuffled})
        )
    gap = replace(pvo, inputs=(InputRef("CE.A.1", "current", None), *pvo.inputs[1:]))
    with pytest.raises(InvariantViolation):
        ebitda_items(replace(after, results={**after.results, "PRODUCTION_VALUE_OPERATING": gap}))
