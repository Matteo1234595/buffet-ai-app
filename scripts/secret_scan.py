#!/usr/bin/env python3
"""Fail if tracked files contain likely secrets (CLAUDE.md §2.4).

Dependency-free on purpose. Scans files tracked by git (or the paths given as
arguments). A line can be allow-listed with the marker ``secret-scan: allow`` only
for documented, non-secret examples.
"""

from __future__ import annotations

import re
import subprocess  # noqa: S404 - fixed argv, no shell
import sys
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "anthropic_key": re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    "openai_key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b"),
    "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "url_with_password": re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s:@${}]{6,}@[^\s]+"),
    "assigned_secret": re.compile(
        r"(?i)\b(?:password|passwd|secret|api_key|apikey|token)\s*[:=]\s*[\"'][^\"'\s$]{12,}[\"']"
    ),
}
ALLOW_MARKER = "secret-scan: allow"
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ico", ".lock", ".woff", ".woff2"}


def tracked_files() -> list[Path]:
    out = subprocess.run(  # noqa: S603
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], check=True, capture_output=True  # noqa: S607
    ).stdout
    return [Path(p) for p in out.decode().split("\0") if p]


def scan_text(text: str) -> list[tuple[int, str]]:
    findings = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue
        for name, pattern in PATTERNS.items():
            if pattern.search(line):
                findings.append((lineno, name))
    return findings


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] if argv else tracked_files()
    failures = 0
    for path in paths:
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, name in scan_text(text):
            print(f"{path}:{lineno}: possible secret ({name})")
            failures += 1
    if failures:
        print(f"secret-scan: {failures} finding(s). Remove the secret and rotate it.")
        return 1
    print("secret-scan: no findings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
