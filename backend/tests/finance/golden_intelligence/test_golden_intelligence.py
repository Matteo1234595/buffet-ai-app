"""Integrity of the golden fixtures GI-01 ... GI-08 and of their expected results.

These tests do not touch the intelligence package. They check that:
- the inventory is complete (8 fixtures, synthetic ``FORGE-TEST-`` ids, formula set
  ``fs-1.1.0``, every request kind of RULES section 5.5 covered);
- fixtures and expected files are not stale (they equal what ``build_fixtures.py`` and
  ``generate_expected.py`` produce now);
- every expected value is consistent (``value`` within 1e-9 of ``value_fraction``; statuses,
  reasons and outcomes agree as in sections 4.1 and 4.2);
- the ``message_it`` of the expected evaluations contain none of the forbidden terms of
  section 14.5, engine segments excluded.

The orchestrator harness compares the package output with ``expected/`` (README,
"Confronto").
"""

from __future__ import annotations

import json
import re
import unicodedata
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from tests.finance.golden_intelligence import build_fixtures, generate_expected

HERE = Path(__file__).resolve().parent
FIXTURE_COUNT = 8
FORMULA_SET = "fs-1.1.0"  # written here on purpose
RULE_SET = "rs-1.0.0"
TOLERANCE = Fraction(1, 10**9)
KINDS = {"trend", "decomposition", "entity_comparison", "alert_evaluation"}
STATUSES = {"ok", "warning", "not_computable"}
OUTCOMES = {"triggered", "not_triggered", "not_evaluable"}
BLOCKING = {
    "analysis_blocked",
    "insufficient_history",
    "variant_mismatch",
    "period_length_differs",
    "input_not_computable",
    "input_not_interpretable",
    "non_positive_base",
    "zero_denominator",
    "insufficient_members",
}

# Section 14.5 (always at the start of a word) and appendix A.3.
FORBIDDEN = [
    r"\binsolvenz",
    r"\binsolvent",
    r"\bcrisi d'impresa",
    r"\bdefault\b",
    r"\brating\b",
    r"\bmerito creditizio",
    r"\bfalliment",
    r"\braccomand",
    r"\bconsigli",
    r"\bsuggeri",
    r"\ballerta",
    r"\ballarm",
    r"\bcontinuità aziendale",
    r"\bsolvibil",
    r"\bdissest",
    r"\bvend(ere|o|i|e|a|ete|ono|iamo)\b",
    r"\bvendita di\b",
    r"\bacquist(are|o|a|ate|ano|iamo|ino)\b",
    r"\bstrument\w* finanziar",
    r"\bcrisi\b",
    r"\bpunteggi(o)?\b",
    r"\bscor(e|ing)\b",
    r"\bgraduatori",
    r"\bclassific(a|he)\b",
    r"\baffidabil",
    r"\bbancabil",
    r"\binvestir",
]
ALLOWED_CAPTIONS = ["ricavi delle vendite e delle prestazioni"]


@cache
def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _fixtures() -> list[Path]:
    return generate_expected.fixture_paths()


def _expected(path: Path) -> dict[str, Any]:
    return _load(generate_expected.EXPECTED_DIR / path.name)


def test_inventory() -> None:
    names = [p.stem for p in _fixtures()]
    assert names == [f"GI-0{i}" for i in range(1, FIXTURE_COUNT + 1)]
    kinds: set[str] = set()
    for path in _fixtures():
        data = _load(path)
        assert data["fixture"] == path.stem
        assert data["formula_set"] == FORMULA_SET
        assert data["synthetic_view"] is True
        assert (generate_expected.EXPECTED_DIR / path.name).exists()
        for a in data["analyses"]:
            assert a["analysis_id"].startswith("FORGE-TEST-")
            assert a["entity_id"].startswith("FORGE-TEST-")
            assert a["current_snapshot_id"].startswith("FORGE-TEST-")
            assert a["formula_set"] == FORMULA_SET
        for p in data["policies"]:
            assert "FORGE-TEST" in p["name"]
        kinds.update(r["kind"] for r in data["requests"])
    assert kinds == KINDS


def test_fixtures_not_stale() -> None:
    for name, build in build_fixtures.BUILDERS.items():
        path = generate_expected.FIXTURE_DIR / f"{name}.json"
        assert path.read_text(encoding="utf-8") == build_fixtures.render(build()), name


@pytest.mark.parametrize("path", _fixtures(), ids=lambda p: p.stem)
def test_expected_not_stale(path: Path) -> None:
    target = generate_expected.EXPECTED_DIR / path.name
    assert target.read_text(encoding="utf-8") == generate_expected.render(path)


def _check_reasons(reasons: list[dict[str, Any]]) -> None:
    for r in reasons:
        assert r["source"] in {"intelligence", "engine"}
        assert isinstance(r["ref"], list)
        assert r["message"]


@pytest.mark.parametrize("path", _fixtures(), ids=lambda p: p.stem)
def test_expected_consistent(path: Path) -> None:
    expected = _expected(path)
    assert expected["rule_set"] == RULE_SET
    assert expected["formula_set"] == FORMULA_SET
    requests = _load(path)["requests"]
    assert [r["request_id"] for r in expected["runs"]] == [r["request_id"] for r in requests]
    for run in expected["runs"]:
        for v in run.get("values", []):
            assert v["status"] in STATUSES
            _check_reasons(v["reasons"])
            codes = {r["code"] for r in v["reasons"] if r["source"] == "intelligence"}
            if v["status"] == "not_computable":
                assert v["value"] is None
                assert v["value_fraction"] is None
                assert v["reasons"]
            else:
                exact = Fraction(v["value_fraction"])
                assert abs(Fraction(v["value"]) - exact) <= TOLERANCE
                assert not codes & BLOCKING, v["result_id"]
                assert (v["status"] == "warning") == bool(v["reasons"]), v["result_id"]
        for e in run.get("evaluations", []):
            assert e["outcome"] in OUTCOMES
            _check_reasons(e["reasons"])
            assert e["message_it"].startswith(f"[{e['rule_id']} v1 · {RULE_SET}] ")
            if e["outcome"] == "not_evaluable":
                assert e["severity"] is None
                assert e["derived"] == []
                assert e["template_id"] == "common.not_evaluable.v1"
            else:
                assert (e["severity"] is not None) == (e["outcome"] == "triggered")
                assert e["template_id"] == f"{e['rule_id']}.{e['outcome']}.v1"
            for d in e["derived"]:
                assert abs(Fraction(d["value"]) - Fraction(d["value_fraction"])) <= TOLERANCE


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for c in (chr(0x2018), chr(0x2019), chr(0x02BC)):
        text = text.replace(c, "'")
    text = text.lower()
    for caption in ALLOWED_CAPTIONS:
        text = text.replace(caption, " ")
    return text


@pytest.mark.parametrize("path", _fixtures(), ids=lambda p: p.stem)
def test_messages_have_no_forbidden_terms(path: Path) -> None:
    checked = 0
    for run in _expected(path)["runs"]:
        for e in run.get("evaluations", []):
            text = e["message_it"]
            for r in e["reasons"]:
                if r["source"] == "engine":  # engine segments are excluded (section 14.5)
                    text = text.replace(r["message"], " ")
            norm = _normalize(text)
            for pattern in FORBIDDEN:
                assert re.search(pattern, norm) is None, (e["rule_id"], pattern, text)
            checked += 1
    if any(r["kind"] == "alert_evaluation" for r in _load(path)["requests"]):
        assert checked > 0


def test_forbidden_terms_check_is_effective() -> None:
    for sample in (
        "Rischio di insolvenza",
        "Si consiglia",
        "Punteggio",
        "crisi d" + chr(0x2019) + "impresa",
    ):
        assert any(re.search(p, _normalize(sample)) for p in FORBIDDEN), sample
    for sample in ("Ricavi delle vendite e delle prestazioni", "capitale investito"):
        assert not any(re.search(p, _normalize(sample)) for p in FORBIDDEN), sample
