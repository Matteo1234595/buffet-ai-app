"""Public entry point of the engine: ``analyze(current, prior, params) -> Analysis``.

Pure and deterministic: the same statements and parameters always give the same analysis.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from forge.finance.engine import FORMULA_SET, aggregates, cashflow, indicators
from forge.finance.engine._calc import (
    Context,
    Formula,
    InvariantViolation,
    Period,
    blocked,
    evaluate,
)
from forge.finance.engine._decimal import engine_context
from forge.finance.engine.model import (
    Analysis,
    AnalysisParameters,
    MetricResult,
    Statement,
    ValidationReport,
)
from forge.finance.engine.registry import FORMULA_SET_DIGEST, REGISTRY
from forge.finance.engine.resolve import Resolver
from forge.finance.engine.validation import post_validation, sort_items, validate

__all__ = ["InvariantViolation", "analyze"]

FORMULAS: Final[dict[str, Formula]] = {
    **aggregates.FORMULAS,
    **cashflow.FORMULAS,
    **indicators.FORMULAS,
}
PER_PERIOD: Final = tuple(aggregates.FORMULAS)
"""Results also evaluated on the prior statement (spec §4 - §6)."""

if list(FORMULAS) != list(REGISTRY):  # pragma: no cover - import-time consistency guard
    raise RuntimeError("formula and registry ids differ")


def analyze(current: Statement, prior: Statement | None, params: AnalysisParameters) -> Analysis:
    """Validate the statements and compute every result of the formula set (spec §1 - §10).

    Raises ``InvariantViolation`` only on an engine bug (CIN identity, cash reconciliation).
    """
    with engine_context():
        resolvers: dict[Period, Resolver] = {"current": Resolver(current)}
        if prior is not None:
            resolvers["prior"] = Resolver(prior)
        items = validate(resolvers)
        has_prior = prior is not None
        results: dict[str, MetricResult]
        if any(item.severity == "error" for item in items):
            results = {mid: blocked(mid, params, has_prior) for mid in REGISTRY}
        else:
            ctx = Context(params, resolvers)
            if has_prior:
                for mid in PER_PERIOD:
                    ctx.results["prior"][mid] = evaluate(ctx, mid, "prior", FORMULAS[mid])
                aggregates.check_cin_identity(ctx, "prior")
            for mid, formula in FORMULAS.items():
                ctx.results["current"][mid] = evaluate(ctx, mid, "current", formula)
            aggregates.check_cin_identity(ctx, "current")
            cashflow.check_cash_reconciliation(ctx)
            results = ctx.results["current"]
            items = sort_items(items + post_validation(results))
    return Analysis(
        formula_set=FORMULA_SET,
        formula_set_digest=FORMULA_SET_DIGEST,
        validation=ValidationReport(tuple(items)),
        results=MappingProxyType(dict(results)),
    )
