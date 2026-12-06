"""Regenerate (or check) the expected results stored in the golden datasets.

Usage, from ``backend/``::

    .venv/bin/python -m tests.finance.golden.generate_expected          # rewrite files
    .venv/bin/python -m tests.finance.golden.generate_expected --check  # exit 1 if stale

For every dataset and every parameter set the independent reference implementation
(``reference.py``) computes the expected validation items and results, which are written
into ``parameter_sets[i].expected``. Values are exact fractions rendered as decimal strings
with 12 places (ROUND_HALF_EVEN, so the stored value is within 5e-13 of the exact one,
far inside the 1e-9 tolerance of spec section 12). Output is deterministic: same inputs,
same bytes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tests.finance.golden.reference import (
    ALL_IDS,
    NOT_COMPUTABLE,
    WARNING,
    RefAnalysis,
    analyze,
    format_value,
    parameters_from_json,
    statement_from_json,
)

DATASET_DIR = Path(__file__).resolve().parent / "datasets"
_INLINE_WIDTH = 96


def dataset_paths() -> list[Path]:
    return sorted(DATASET_DIR.glob("GD-*.json"))


def expected_from(analysis: RefAnalysis) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for metric_id in ALL_IDS:
        r = analysis.results[metric_id]
        entry: dict[str, Any] = {
            "status": r.status,
            "value": None if r.value is None else format_value(r.value),
        }
        if r.status == WARNING:
            entry["warnings"] = sorted(r.reasons)
        elif r.status == NOT_COMPUTABLE:
            # informational: spec section 12 does not compare not_computable reasons
            entry["nc_reason"] = sorted(r.reasons)[0]
        results[metric_id] = entry
    validation = [
        {"code": v.code, "severity": v.severity, "statement": v.statement}
        for v in analysis.validation
    ]
    return {"validation": validation, "results": results}


def compute_dataset(data: dict[str, Any]) -> dict[str, Any]:
    current = statement_from_json(data["current"])
    prior = None if data.get("prior") is None else statement_from_json(data["prior"])
    for parameter_set in data["parameter_sets"]:
        params = parameters_from_json(parameter_set["parameters"])
        parameter_set["expected"] = expected_from(analyze(current, prior, params))
    return data


def _is_scalar(value: object) -> bool:
    return value is None or isinstance(value, str | int | float | bool)


def dumps(value: Any, indent: int = 0) -> str:
    """JSON with small flat objects/lists on one line (readable diffs, stable output)."""
    flat = json.dumps(value, ensure_ascii=False)
    small_dict = isinstance(value, dict) and all(
        _is_scalar(v) or (isinstance(v, list) and all(_is_scalar(i) for i in v))
        for v in value.values()
    )
    small_list = isinstance(value, list) and all(_is_scalar(i) for i in value)
    if _is_scalar(value) or (
        (small_dict or small_list) and indent * 2 + len(flat) <= _INLINE_WIDTH
    ):
        return flat
    pad = "  " * (indent + 1)
    end = "  " * indent
    if isinstance(value, dict):
        if not value:
            return "{}"
        body = ",\n".join(
            f"{pad}{json.dumps(k, ensure_ascii=False)}: {dumps(v, indent + 1)}"
            for k, v in value.items()
        )
        return "{\n" + body + "\n" + end + "}"
    if not value:
        return "[]"
    body = ",\n".join(f"{pad}{dumps(v, indent + 1)}" for v in value)
    return "[\n" + body + "\n" + end + "]"


def render(path: Path) -> tuple[str, str]:
    original = path.read_text(encoding="utf-8")
    data = compute_dataset(json.loads(original))
    return original, dumps(data) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any file is stale")
    args = parser.parse_args(argv)
    stale = []
    for path in dataset_paths():
        original, rendered = render(path)
        if original != rendered:
            stale.append(path.name)
            if not args.check:
                path.write_text(rendered, encoding="utf-8")
    if args.check and stale:
        print(f"stale golden datasets: {', '.join(stale)}", file=sys.stderr)
        return 1
    action = "checked" if args.check else "written"
    print(f"{len(dataset_paths())} datasets {action}; changed: {', '.join(stale) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
