"""Static purity checks on the engine sources (CLAUDE.md §3)."""

from __future__ import annotations

import ast
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[3] / "src" / "forge" / "finance" / "engine"
FORBIDDEN_MODULES = {"math", "random", "time", "os", "io", "pathlib", "socket", "secrets"}


def _violations(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)):
            found.append(f"float literal at line {node.lineno}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "float":
                found.append(f"float() call at line {node.lineno}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                    found.append(f"import {alias.name} at line {node.lineno}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in FORBIDDEN_MODULES:
                found.append(f"from {node.module} import at line {node.lineno}")
        elif isinstance(node, ast.Name) and node.id == "float":
            found.append(f"float reference at line {node.lineno}")
    return found


def test_engine_sources_exist() -> None:
    files = sorted(ENGINE_DIR.glob("*.py"))
    assert {f.name for f in files} >= {"analysis.py", "registry.py", "resolve.py"}


def test_no_float_and_no_forbidden_imports() -> None:
    problems = {
        path.name: v for path in ENGINE_DIR.glob("*.py") if (v := _violations(path.read_text()))
    }
    assert problems == {}


def test_detector_catches_violations() -> None:
    bad = "import math\nfrom time import time\nx = 1.5\ny = float('2')\n"
    assert len(_violations(bad)) == 5  # the float() call is also a float reference
