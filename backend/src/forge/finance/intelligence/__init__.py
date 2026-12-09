"""Forge Financial Intelligence Engine (rule set ``rs-1.0.0``), increment M2b.1.

Contract: ``docs/RULES_rs-1.0.0.md`` (normative, v1.3). This package works only on saved
analyses of the engine (``fs-1.1.0``): it never reads statements and never recomputes an
engine indicator. It is pure like the engine: Decimal only (engine context), no float, no
I/O, no network, no database, no system clock, no imports from ``forge.platform`` or
``forge.api``; it reads ``forge.finance.engine`` only through its public types
(``model``, ``registry``) and the arithmetic context named by the spec (``_decimal``).

Implemented in M2b.1: arithmetic conventions (§2), ``AnalysisView`` and the lineage contract
(§3), statuses, reasons and their ordering (§4), series and comparability with the request
schema and its errors (§5), year-over-year deltas (§6), trend (§7), entity comparison (§8),
decompositions (§9), Shapley attribution (§10), reading directions (§11), the
``intelligence_value`` output schema (§15.1) and the package fingerprint (§16).

Not here (later increments): rule registry, policies, templates and banned terms (M2b.2),
golden GI files (M2b.3), persistence, API and audit (M2b.4), UI (M2b.5).

Readings of the spec: the only normative list is RULES §21 (C-01 ...). Readings that are not
written there are not normative and must be added to §21 before the code (review M2b.1,
P-02).
"""

RULE_SET = "rs-1.0.0"
