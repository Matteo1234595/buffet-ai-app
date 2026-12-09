"""Static purity checks on the engine and intelligence sources (CLAUDE.md §3, RULES §2).

Imports are checked against an ALLOWLIST (review M2b.1 P-05): pure standard-library modules
plus the package itself (and, for the intelligence package, the public engine modules). Any
other module - network or I/O (``urllib``, ``http``, ``ssl``, ``sqlite3``, ``shutil``,
``tempfile``), ``logging``, ``sys``, ``os``, ``importlib``, ``uuid``, ``math``, ``random``,
``time`` or an installed package - fails the test. The builtins that do I/O or run code and
the clock or global-context attributes are refused as names, called or not.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

FINANCE_DIR = Path(__file__).resolve().parents[3] / "src" / "forge" / "finance"
ENGINE_DIR = FINANCE_DIR / "engine"
INTELLIGENCE_DIR = FINANCE_DIR / "intelligence"
PURE_DIRS = (ENGINE_DIR, INTELLIGENCE_DIR)

PURE_STDLIB = frozenset(
    {
        "__future__",
        "collections.abc",
        "contextlib",
        "dataclasses",
        "datetime",
        "decimal",
        "enum",
        "hashlib",
        "itertools",
        "json",
        "re",
        "types",
        "typing",
        "unicodedata",
    }
)
"""Standard-library modules without I/O, clock, randomness or float arithmetic."""

PUBLIC_ENGINE = frozenset(
    {
        "forge.finance.engine",
        "forge.finance.engine.model",
        "forge.finance.engine.registry",
        "forge.finance.engine._decimal",
    }
)
"""RULES §1.1, §2.1: the intelligence package reads engine results, it never runs or
re-implements formulas, so it imports only the engine types, registry and context."""

FORBIDDEN_NAMES = frozenset(
    {
        "open",
        "print",
        "input",
        "eval",
        "exec",
        "compile",
        "__import__",
        "breakpoint",
        "float",
        "getcontext",
        "setcontext",
    }
)
FORBIDDEN_ATTRIBUTES = frozenset(
    {"now", "today", "utcnow", "fromtimestamp", "getcontext", "setcontext"}
)


def _own_package(directory: Path) -> str:
    return f"forge.finance.{directory.name}"


def _allowed_import(module: str, directory: Path) -> bool:
    if module in PURE_STDLIB:
        return True
    own = _own_package(directory)
    if module == own or module.startswith(own + "."):
        return True
    return directory == INTELLIGENCE_DIR and module in PUBLIC_ENGINE


def _imported_modules(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level:  # relative imports hide the module path: not used, refused
            return ["." * node.level + (node.module or "")]
        return [node.module or ""]
    return []


def _violations(source: str, directory: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        found += [
            f"import {module} at line {node.lineno}"  # type: ignore[attr-defined]
            for module in _imported_modules(node)
            if not _allowed_import(module, directory)
        ]
        if isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)):
            found.append(f"float literal at line {node.lineno}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found.append(f"{node.id} at line {node.lineno}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRIBUTES:
            found.append(f".{node.attr} at line {node.lineno}")
    return found


def test_engine_sources_exist() -> None:
    files = sorted(ENGINE_DIR.glob("*.py"))
    assert {f.name for f in files} >= {"analysis.py", "registry.py", "resolve.py"}


def test_intelligence_sources_exist() -> None:
    files = sorted(INTELLIGENCE_DIR.glob("*.py"))
    assert {f.name for f in files} >= {"view.py", "reasons.py", "shapley.py", "registry.py"}


@pytest.mark.parametrize("directory", PURE_DIRS, ids=lambda d: d.name)
def test_only_allowed_imports_no_float_no_io(directory: Path) -> None:
    problems = {
        path.name: v
        for path in sorted(directory.glob("*.py"))
        if (v := _violations(path.read_text(), directory))
    }
    assert problems == {}


def test_intelligence_imports_only_public_engine_modules() -> None:
    sources = "\n".join(p.read_text() for p in INTELLIGENCE_DIR.glob("*.py"))
    engine = {
        module
        for node in ast.walk(ast.parse(sources))
        for module in _imported_modules(node)
        if module.startswith("forge.finance.engine")
    }
    assert engine <= PUBLIC_ENGINE
    assert not _allowed_import("forge.finance.engine._calc", INTELLIGENCE_DIR)
    assert not _allowed_import("forge.finance.intelligence", ENGINE_DIR)


@pytest.mark.parametrize(
    "source",
    [
        "import math",
        "from time import time",
        "import urllib.request",
        "from http import client",
        "import logging",
        "import sys",
        "import os.path",
        "import importlib",
        "from uuid import uuid4",
        "import requests",
        "import collections",  # only collections.abc is allowed
        "from . import view",
        "from forge.platform import db",
        "from forge.finance.persistence import store",
        "x = 1.5",
        "y = float('2')",
        "f = open('x')",
        "print('x')",
        "input()",
        "eval('1')",
        "exec('1')",
        "__import__('os')",
        "g = print",
        "d = date.today()",
        "t = datetime.now()",
        "u = datetime.utcnow()",
        "c = decimal.getcontext()",
        "setcontext(c)",
    ],
)
def test_detector_catches_violations(source: str) -> None:
    assert _violations(source, INTELLIGENCE_DIR)


def test_detector_accepts_pure_code() -> None:
    source = (
        "from __future__ import annotations\n"
        "from collections.abc import Mapping\n"
        "from decimal import Decimal\n"
        "from forge.finance.engine.model import Status\n"
        "from forge.finance.intelligence._arith import ZERO\n"
        "inputs = [Decimal('1')]\n"
    )
    assert _violations(source, INTELLIGENCE_DIR) == []
    assert _violations("from forge.finance.engine._calc import Calc", ENGINE_DIR) == []
