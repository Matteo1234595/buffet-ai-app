"""Code fingerprint of the rule set (RULES §16.2, FI-09; equivalent of FE-13).

``backend/src/forge/finance/intelligence/FINGERPRINTS.json`` maps each rule set to
``{"sources_sha256": ..., "rule_set_digest": ...}``. It is a data file read only by this
test (and, from M2b.4, by the persistence layer): the package never reads it.

``sources_sha256`` uses the same algorithm as the engine fingerprint
(``tests/finance/unit/test_fingerprint.py``): every ``*.py`` file directly in the package
directory, sorted by file name; for each, the UTF-8 name, a NUL byte, the raw bytes, a NUL
byte; lowercase hexadecimal SHA-256. ``rule_set_digest`` is ``RULE_SET_DIGEST``.
"""

from __future__ import annotations

import json
from pathlib import Path

from forge.finance.intelligence import RULE_SET
from forge.finance.intelligence.registry import RULE_SET_DIGEST
from tests.finance.unit.test_fingerprint import sources_sha256

PACKAGE_DIR = Path(__file__).resolve().parents[3] / "src" / "forge" / "finance" / "intelligence"
FINGERPRINTS = PACKAGE_DIR / "FINGERPRINTS.json"

RULE = """
The intelligence sources or the registry changed without updating the code fingerprint
(RULES §16.2 - §16.3).
- If any value, outcome, reason, ref or text can change: write the spec first (new
  RULES_rs-<x>.md), bump RULE_SET, update CHANGELOG and the golden GI files, and add a NEW
  entry to FINGERPRINTS.json for it.
- Only for a change that alters no result, proven by unchanged golden tests and motivated in
  the commit: update the entry of the current rule set.
Computed for {rule_set}: sources_sha256={sources}, rule_set_digest={digest}
"""


def test_fingerprint_matches_rule_set() -> None:
    entries = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
    actual = {"sources_sha256": sources_sha256(PACKAGE_DIR), "rule_set_digest": RULE_SET_DIGEST}
    message = RULE.format(
        rule_set=RULE_SET, sources=actual["sources_sha256"], digest=actual["rule_set_digest"]
    )
    assert RULE_SET in entries, message
    assert entries[RULE_SET] == actual, message


def test_fingerprints_file_is_well_formed() -> None:
    entries = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
    assert entries
    for rule_set, entry in entries.items():
        assert rule_set.startswith("rs-")
        assert set(entry) == {"sources_sha256", "rule_set_digest"}
        for value in entry.values():
            assert len(value) == 64
            int(value, 16)


def test_fingerprint_is_deterministic() -> None:
    assert sources_sha256(PACKAGE_DIR) == sources_sha256(PACKAGE_DIR)
