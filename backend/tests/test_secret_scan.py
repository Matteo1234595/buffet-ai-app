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
