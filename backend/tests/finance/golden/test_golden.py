"""Golden tests: Financial Engine vs independent reference implementation (spec section 12).

For every dataset in ``datasets/`` and every named parameter set, the engine
(``forge.finance.engine.analysis.analyze``) must return, for every id of spec section 10:
the same status; a value within 1e-9 of the stored expected value; the same set of warning
reason codes for ``warning`` results. Validation items must be equal as multisets of
(code, severity, statement), and ``Analysis.formula_set`` must be the formula set of the
datasets (``fs-1.1.0``). No database is needed.

The stored expected values come from ``reference.py`` (see ``generate_expected.py``); a
separate test makes sure they are not stale, and another anchors the reference to numbers
computed by hand (README, "Verifica manuale GD-01").
"""

from __future__ import annotations

import importlib
import json
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from forge.finance.engine.model import Analysis, AnalysisParameters, Statement, Status
from tests.finance.golden.generate_expected import dataset_paths, expected_from
from tests.finance.golden.reference import (
    ALL_IDS,
    WARNING,
    analyze,
    parameters_from_json,
    statement_from_json,
)

TOLERANCE = Fraction(1, 10**9)
ENGINE_MODULE = "forge.finance.engine.analysis"
FORMULA_SET = "fs-1.1.0"  # written here on purpose: not imported from the engine
DATASET_COUNT = 16

AnalyzeFn = Callable[[Statement, Statement | None, AnalysisParameters], Analysis]


@cache
def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _cases() -> list[Any]:
    cases = []
    for path in dataset_paths():
        for index, parameter_set in enumerate(_load(path)["parameter_sets"]):
            cases.append(pytest.param(path, index, id=f"{path.stem}-{parameter_set['name']}"))
    return cases


CASES = _cases()


def _inputs(
    path: Path, index: int
) -> tuple[Statement, Statement | None, AnalysisParameters, dict[str, Any]]:
    data = _load(path)
    parameter_set = data["parameter_sets"][index]
    current = statement_from_json(data["current"])
    prior = None if data.get("prior") is None else statement_from_json(data["prior"])
    return current, prior, parameters_from_json(parameter_set["parameters"]), parameter_set


def _engine_analyze() -> AnalyzeFn:
    """Import the engine entry point; a missing module is a FAILURE, never a skip."""
    try:
        module = importlib.import_module(ENGINE_MODULE)
    except ImportError as exc:
        pytest.fail(f"engine entry point {ENGINE_MODULE}.analyze not importable: {exc!r}")
    fn = getattr(module, "analyze", None)
    if not callable(fn):
        pytest.fail(f"{ENGINE_MODULE} has no callable 'analyze'")
    return fn  # type: ignore[no-any-return]


# --------------------------------------------------------------------------------------
# Dataset hygiene
# --------------------------------------------------------------------------------------


def test_dataset_inventory() -> None:
    ids = [path.stem for path in dataset_paths()]
    assert ids == [f"GD-{n:02d}" for n in range(1, DATASET_COUNT + 1)]
    for path in dataset_paths():
        data = _load(path)
        assert data["dataset_id"] == path.stem
        assert data["formula_set"] == FORMULA_SET
        statements = [data["current"]] + ([data["prior"]] if data.get("prior") else [])
        for statement in statements:  # synthetic data only (CLAUDE.md 2.8)
            assert statement["entity_ref"] == f"FORGE-TEST-{path.stem}"
        names = [p["name"] for p in data["parameter_sets"]]
        assert names and len(names) == len(set(names))


@pytest.mark.parametrize(("path", "index"), CASES)
def test_reference_reproduces_stored_expected(path: Path, index: int) -> None:
    current, prior, params, parameter_set = _inputs(path, index)
    regenerated = expected_from(analyze(current, prior, params))
    assert regenerated == parameter_set["expected"], (
        "stale expected results: run "
        "'.venv/bin/python -m tests.finance.golden.generate_expected' and review the diff"
    )


def test_reference_matches_hand_computed_gd01() -> None:
    """Anchors the reference to the worked example in README.md (independent arithmetic)."""
    path = next(p for p in dataset_paths() if p.stem == "GD-01")
    current, prior, params, _ = _inputs(path, 0)
    results = analyze(current, prior, params).results
    f = Fraction
    hand = {
        "EBITDA": f("3403614.05"),
        "EBIT": f("2183163.30"),
        "D_AND_A": f("1145450.75"),
        "PFN": f("3624408.85"),
        "QUASI_EQUITY": f("300000.00"),
        "CIN": f("11034560.85"),
        "ROE": f("1306283.05") / f("6607010.475"),
        "ROI": f("2183163.30") / f("10854240.425"),
        "DSO": f("4210500.80") / (f("18450320.55") * f("1.22")) * 365,
        "CF_OPERATING": f("2272582.75"),
        "CF_INVESTING": f("-1326940.55"),
        "CF_FINANCING": f("-1035000.00"),
    }
    for metric_id, value in hand.items():
        assert results[metric_id].value == value, metric_id


# --------------------------------------------------------------------------------------
# Engine vs golden expected results
# --------------------------------------------------------------------------------------


def _compare(analysis: Analysis, expected: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if analysis.formula_set != FORMULA_SET:
        problems.append(f"formula_set {analysis.formula_set!r} != {FORMULA_SET!r}")
    returned = set(analysis.results)
    if returned != set(ALL_IDS):
        problems.append(
            f"id set differs from spec section 10: missing {sorted(set(ALL_IDS) - returned)}, "
            f"unexpected {sorted(returned - set(ALL_IDS))}"
        )
    for metric_id in ALL_IDS:
        want = expected["results"][metric_id]
        got = analysis.results.get(metric_id)
        if got is None:
            continue
        status = Status(got.status).value
        if status != want["status"]:
            problems.append(
                f"{metric_id}: status {status} != {want['status']} "
                f"(engine reasons {[r.code for r in got.reasons]}, "
                f"reference {want.get('nc_reason', want.get('warnings'))})"
            )
            continue
        if want["value"] is None:
            if got.value is not None:
                problems.append(f"{metric_id}: engine value {got.value} for a value-less result")
        elif got.value is None:
            problems.append(f"{metric_id}: engine value missing, expected {want['value']}")
        elif abs(Fraction(got.value) - Fraction(want["value"])) > TOLERANCE:
            problems.append(f"{metric_id}: engine {got.value} != expected {want['value']}")
        if want["status"] == WARNING:
            codes = sorted({r.code for r in got.reasons})
            if codes != want["warnings"]:
                problems.append(f"{metric_id}: warning reasons {codes} != {want['warnings']}")
    # Spec section 12: multiset of (code, severity, statement).
    got_items = Counter((i.code, i.severity, i.statement) for i in analysis.validation.items)
    want_items = Counter((i["code"], i["severity"], i["statement"]) for i in expected["validation"])
    if got_items != want_items:
        problems.append(
            f"validation items differ: engine {sorted(got_items.elements())}, "
            f"expected {sorted(want_items.elements())}"
        )
    return problems


@pytest.mark.parametrize(("path", "index"), CASES)
def test_engine_matches_golden(path: Path, index: int) -> None:
    engine_analyze = _engine_analyze()
    current, prior, params, parameter_set = _inputs(path, index)
    analysis = engine_analyze(current, prior, params)
    problems = _compare(analysis, parameter_set["expected"])
    assert not problems, f"{len(problems)} mismatch(es):\n" + "\n".join(problems)
