"""Synthetic statement builders for engine unit tests (FORGE-TEST data only)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from forge.finance.engine.analysis import analyze
from forge.finance.engine.chart import Schema
from forge.finance.engine.model import Analysis, AnalysisParameters, MetricResult, Statement
from forge.finance.engine.resolve import Resolver

ENTITY = "FORGE-TEST-ALFA"
Y2025 = (date(2025, 1, 1), date(2025, 12, 31))
Y2024 = (date(2024, 1, 1), date(2024, 12, 31))

D = Decimal


def stmt(
    values: Mapping[str, Decimal | int],
    *,
    period: tuple[date, date] = Y2025,
    schema: Schema = Schema.ORDINARIO,
    source: Any = "xbrl",
    complete: bool = True,
    comparative: Mapping[str, Decimal] | None = None,
) -> Statement:
    return Statement(
        entity_ref=ENTITY,
        period_start=period[0],
        period_end=period[1],
        schema=schema,
        source_kind=source,
        complete=complete,
        values={k: D(v) for k, v in values.items()},
        comparative=comparative,
    )


ASSETS = ("SP.A", "SP.B", "SP.C", "SP.D")
SOURCES_EXCL_PLUG = ("SP.P.A", "SP.P.B", "SP.P.C", "SP.P.D", "SP.P.E")


def balanced(values: Mapping[str, Decimal | int], schema: Schema = Schema.ORDINARIO) -> dict:
    """Sets SP.P.A.IX = CE.21 and plugs SP.P.A.VIII so that assets = liabilities + equity."""
    out = {k: D(v) for k, v in values.items()}
    out.pop("SP.P.A.VIII", None)
    out.pop("SP.P.A.IX", None)
    res = Resolver(stmt(out, schema=schema))
    out["SP.P.A.IX"] = res.resolve("CE.21")
    res = Resolver(stmt(out, schema=schema))
    assets = sum(res.resolve(c) for c in ASSETS)
    sources = sum(res.resolve(c) for c in SOURCES_EXCL_PLUG)
    out["SP.P.A.VIII"] = assets - sources
    return out


CURRENT: dict[str, int] = {
    # Conto economico
    "CE.A.1": 1_000_000,
    "CE.A.2": 10_000,
    "CE.A.4": 5_000,
    "CE.A.5": 20_000,
    "CE.B.6": 400_000,
    "CE.B.7": 150_000,
    "CE.B.8": 30_000,
    "CE.B.9.a": 150_000,
    "CE.B.9.b": 45_000,
    "CE.B.9.c": 10_000,
    "CE.B.10.a": 10_000,
    "CE.B.10.b": 40_000,
    "CE.B.10.d": 5_000,
    "CE.B.11": -10_000,
    "CE.B.12": 2_000,
    "CE.B.14": 8_000,
    "CE.C.16": 1_000,
    "CE.C.17": 25_000,
    "CE.D.19": 2_000,
    "CE.20": 49_000,
    # Attivo
    "SP.B.I.5": 20_000,
    "SP.B.II.1": 300_000,
    "SP.B.II.2": 150_000,
    "SP.B.III.2.a": 10_000,
    "SP.C.I.1": 60_000,
    "SP.C.I.4": 90_000,
    "SP.C.II.1.E": 250_000,
    "SP.C.II.1.O": 10_000,
    "SP.C.II.5bis.E": 15_000,
    "SP.C.III.6": 20_000,
    "SP.C.IV.1": 80_000,
    "SP.C.IV.3": 2_000,
    "SP.D": 5_000,
    # Passivo
    "SP.P.A.I": 100_000,
    "SP.P.A.IV": 20_000,
    "SP.P.B.4": 10_000,
    "SP.P.C": 40_000,
    "SP.P.D.3.O": 50_000,
    "SP.P.D.4.E": 100_000,
    "SP.P.D.4.O": 200_000,
    "SP.P.D.7.E": 180_000,
    "SP.P.D.9.E": 30_000,
    "SP.P.D.12.E": 20_000,
    "SP.P.D.13.E": 10_000,
    "SP.P.D.14.E": 5_000,
    "SP.P.E": 7_000,
}

PRIOR: dict[str, int] = {
    **CURRENT,
    "CE.A.1": 900_000,
    "CE.20": 40_000,
    "SP.B.II.1": 310_000,
    "SP.C.I.1": 50_000,
    "SP.C.II.1.E": 230_000,
    "SP.C.IV.1": 60_000,
    "SP.P.D.4.E": 90_000,
    "SP.P.D.4.O": 230_000,
    "SP.P.D.7.E": 170_000,
}


def current_values(**changes: int) -> dict:
    return balanced({**CURRENT, **changes})


def prior_values(**changes: int) -> dict:
    return balanced({**PRIOR, **changes})


def current_stmt(**changes: int) -> Statement:
    return stmt(current_values(**changes))


def prior_stmt(**changes: int) -> Statement:
    return stmt(prior_values(**changes), period=Y2024)


def run(
    current: Statement | None = None,
    prior: Statement | None = None,
    **params: Any,
) -> Analysis:
    return analyze(current or current_stmt(), prior, AnalysisParameters(**params))


def run_pair(**params: Any) -> Analysis:
    return analyze(current_stmt(), prior_stmt(), AnalysisParameters(**params))


def result(analysis: Analysis, metric_id: str) -> MetricResult:
    return analysis.results[metric_id]


def value(analysis: Analysis, metric_id: str) -> Decimal:
    v = analysis.results[metric_id].value
    assert v is not None, (metric_id, analysis.results[metric_id].reasons)
    return v


def reason_codes(analysis: Analysis, metric_id: str) -> set[str]:
    return {r.code for r in analysis.results[metric_id].reasons}
