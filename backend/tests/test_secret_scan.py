"""The CI secret scanner detects secrets (TEST_PLAN.md §5). Fake values are assembled at
runtime so that this file itself does not trip the scanner."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "secret_scan.py"
spec = importlib.util.spec_from_file_location("secret_scan", SCRIPT)
assert spec and spec.loader
secret_scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(secret_scan)


@pytest.mark.parametrize(
    ("sample", "kind"),
    [
        ("-----BEGIN " + "PRIVATE KEY-----", "private_key"),
        ("key = " + "AKIA" + "ABCDEFGHIJKLMNOP", "aws_access_key"),
        ("sk-" + "ant-" + "a" * 30, "anthropic_key"),
        ("postgresql://forge_app:" + "Sup3rS3cret" + "@db/forge", "url_with_password"),
        ('api_key = "' + "x9" * 10 + '"', "assigned_secret"),
    ],
)
def test_detects(sample: str, kind: str) -> None:
    assert (1, kind) in secret_scan.scan_text(sample)


def test_ignores_placeholders_and_allowlisted_lines() -> None:
    assert secret_scan.scan_text("FORGE_DATABASE_URL=postgresql://forge_app:${PW}@db/x") == []
    assert secret_scan.scan_text("password = os.environ['X']") == []
    line = "sk-" + "ant-" + "b" * 30 + "  # secret-scan: allow"
    assert secret_scan.scan_text(line) == []


def test_cli_fails_on_finding(tmp_path: Path) -> None:
    bad = tmp_path / "leak.txt"
    bad.write_text("token: '" + "z" * 20 + "'\n")
    good = tmp_path / "ok.txt"
    good.write_text("nothing here\n")
    assert secret_scan.main([str(bad)]) == 1
    assert secret_scan.main([str(good)]) == 0


@pytest.mark.parametrize(
    ("sample", "kind"),
    [
        ("FORGE_APP_PASSWORD=" + "Sup3rS3cretValue", "env_secret_assignment"),
        ("export API_TOKEN=" + "abcd1234efgh5678", "env_secret_assignment"),
        ("eyJ" + "a" * 20 + ".eyJ" + "b" * 20 + "." + "c" * 20, "jwt"),
        ("-----BEGIN PGP " + "PRIVATE KEY BLOCK-----", "private_key"),
    ],
)
def test_detects_review_f11_patterns(sample: str, kind: str) -> None:
    assert (1, kind) in secret_scan.scan_text(sample)


def test_python_code_is_not_flagged() -> None:
    assert secret_scan.scan_text("    token = authorization[7:].strip()") == []
    assert secret_scan.scan_text('API_KEY = os.environ["FORGE_API_KEY"]') == []
    assert secret_scan.scan_text("FORGE_APP_PASSWORD=") == []


def test_scans_whole_repository_from_a_subdirectory(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review F-06: launched from backend/, files at the repository root are included."""
    monkeypatch.chdir(SCRIPT.parents[1] / "backend")
    names = {p.name for p in secret_scan.tracked_files()}
    assert {"secret_scan.py", "CLAUDE.md", "ci.yml"} <= names
