"""Code fingerprint of the formula set (spec §10, FE-13, review R-03).

``backend/src/forge/finance/engine/FINGERPRINTS.json`` maps each formula set to
``{"sources_sha256": ..., "registry_digest": ...}``. It is a data file read only by this
test: the engine itself stays free of I/O and never imports it.

Algorithm of ``sources_sha256`` (exact, so that it can be recomputed by hand):

1. take every file matching ``*.py`` directly in ``backend/src/forge/finance/engine/``
   (no subdirectories, no ``__pycache__``, no data files);
2. sort them by file name (Python ``str`` ordering of the bare name, e.g. ``__init__.py``,
   ``_calc.py``, ``_decimal.py``, ``aggregates.py`` …);
3. feed one SHA-256 with, for each file in that order: the UTF-8 bytes of the file name,
   one NUL byte (``0x00``), the raw bytes of the file as stored on disk (no newline or
   encoding normalisation), one NUL byte;
4. ``sources_sha256`` is the lowercase hexadecimal digest.

``registry_digest`` is ``FORMULA_SET_DIGEST`` (SHA-256 of the canonical JSON of the
registry, spec §10).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from forge.finance.engine import FORMULA_SET
from forge.finance.engine.registry import FORMULA_SET_DIGEST

ENGINE_DIR = Path(__file__).resolve().parents[3] / "src" / "forge" / "finance" / "engine"
FINGERPRINTS = ENGINE_DIR / "FINGERPRINTS.json"

RULE = """
The engine sources or the registry changed without updating the code fingerprint
(spec FORMULAS §10, FE-13).
- If any result can change (formula, validation, reason, variant, registry text, chart):
  write the spec first, bump FORMULA_SET to a new formula set, update CHANGELOG and the
  golden tests, and add a NEW entry to FINGERPRINTS.json for it.
- Only for a refactoring that changes no result, proven by unchanged golden tests and
  motivated in the commit: update the entry of the current formula set.
Computed for {formula_set}: sources_sha256={sources}, registry_digest={digest}
"""


def sources_sha256(directory: Path = ENGINE_DIR) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.glob("*.py"), key=lambda p: p.name):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def test_fingerprint_matches_formula_set() -> None:
    entries = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
    actual = {"sources_sha256": sources_sha256(), "registry_digest": FORMULA_SET_DIGEST}
    message = RULE.format(
        formula_set=FORMULA_SET,
        sources=actual["sources_sha256"],
        digest=actual["registry_digest"],
    )
    assert FORMULA_SET in entries, message
    assert entries[FORMULA_SET] == actual, message


def test_fingerprints_file_is_well_formed() -> None:
    entries = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
    assert entries, "at least the current formula set"
    for formula_set, entry in entries.items():
        assert formula_set.startswith("fs-")
        assert set(entry) == {"sources_sha256", "registry_digest"}
        for value in entry.values():
            assert len(value) == 64
            int(value, 16)


def test_algorithm_matches_the_documented_one(tmp_path: Path) -> None:
    (tmp_path / "b.py").write_bytes(b"x")
    (tmp_path / "a.py").write_bytes(b"y")
    (tmp_path / "data.json").write_bytes(b"ignored")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.py").write_bytes(b"ignored")
    expected = hashlib.sha256(b"a.py\0y\0b.py\0x\0").hexdigest()
    assert sources_sha256(tmp_path) == expected
    (tmp_path / "b.py").write_bytes(b"x ")
    assert sources_sha256(tmp_path) != expected
