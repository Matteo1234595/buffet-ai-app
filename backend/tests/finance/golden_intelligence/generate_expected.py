"""Regenerate (or check) the expected results of the golden fixtures GI-01 ... GI-08.

Usage, from ``backend/``::

    .venv/bin/python -m tests.finance.golden_intelligence.generate_expected  # write
    .venv/bin/python -m tests.finance.golden_intelligence.generate_expected --check

For every request of every fixture (``fixtures/GI-xx.json``) the independent reference
(``reference.py``, exact ``Fraction``) computes the expected output, written to
``expected/GI-xx.json``:

- ``values``: the ``intelligence_value`` rows in the canonical order of RULES section 16.6,
  each with ``value`` (exact decimal, or ROUND_HALF_EVEN at 40 places when it does not
  terminate) and ``value_fraction`` (the exact rational, ``p/q``), for the 1e-9 comparison;
- ``evaluations`` and ``disabled_rules`` for ``alert_evaluation`` requests (section 15.2).

Output is deterministic: same inputs, same bytes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tests.finance.golden_intelligence.reference import RULE_SET, run_request

HERE = Path(__file__).resolve().parent
FIXTURE_DIR = HERE / "fixtures"
EXPECTED_DIR = HERE / "expected"


def fixture_paths() -> list[Path]:
    return sorted(FIXTURE_DIR.glob("GI-*.json"))


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def expected_for(fixture: dict[str, Any]) -> dict[str, Any]:
    return {
        "fixture": fixture["fixture"],
        "rule_set": RULE_SET,
        "formula_set": fixture["formula_set"],
        "runs": [run_request(fixture, request) for request in fixture["requests"]],
    }


def render(fixture_path: Path) -> str:
    return json.dumps(expected_for(load(fixture_path)), ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any file is stale")
    args = parser.parse_args(argv)
    stale = []
    for path in fixture_paths():
        target = EXPECTED_DIR / path.name
        rendered = render(path)
        original = target.read_text(encoding="utf-8") if target.exists() else ""
        if original != rendered:
            stale.append(path.stem)
            if not args.check:
                target.write_text(rendered, encoding="utf-8")
    if args.check and stale:
        print(f"stale expected files: {', '.join(stale)}", file=sys.stderr)
        return 1
    action = "checked" if args.check else "written"
    print(f"{len(fixture_paths())} expected files {action}; changed: {', '.join(stale) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
