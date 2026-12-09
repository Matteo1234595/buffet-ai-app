"""Builders for intelligence tests (synthetic FORGE-TEST data only).

Two kinds of views:
- synthetic views (``view``): hand-written engine results, used for the worked examples of
  RULES (E-04 ... E-10); ids absent from a synthetic view are ``not_computable`` stubs;
- engine views (``engine_view``): real ``analyze`` runs on the synthetic statements of the
  engine unit tests, used for the lineage contract and end-to-end checks.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from forge.finance.engine.analysis import analyze
from forge.finance.engine.model import (
    AnalysisParameters,
    InputRef,
    MetricResult,
    Reason,
    Statement,
    Status,
)
from forge.finance.engine.registry import REGISTRY
from forge.finance.intelligence.tables import COMPATIBLE_FORMULA_SETS
from forge.finance.intelligence.view import AnalysisView
from tests.finance.unit.builders import CURRENT, balanced, stmt

D = Decimal
FS = "fs-1.1.0"
DIGEST = COMPATIBLE_FORMULA_SETS[FS]
ALFA = "FORGE-TEST-ALFA"

DEFAULT_VARIANTS = {
    "pfn": "pfn_bank_practice",
    "ebitda": "ebitda_reported",
    "average": "avg_two_point",
    "dscr": "dscr_historical",
    "c3": "c3_operating",
    "wacc_weights": "book",
    "cost_of_equity": "capm",
    "runway": "historical_burn",
}
ANNUALIZED = Reason(
    "annualized",
    "L'esercizio non è di 12 mesi: il flusso è stato annualizzato (365 / giorni del periodo).",
)
STUB = Reason("missing_input", "FORGE-TEST: valore non fornito dal test.")


def npd(what: str) -> Reason:
    return Reason("non_positive_denominator", f"Indicatore non significativo: {what} è negativo.")


def mr(
    metric_id: str,
    value: Decimal | str | int | None,
    *,
    status: Status | None = None,
    variants: Mapping[str, str] | None = None,
    reasons: Iterable[Reason] = (),
    inputs: Iterable[tuple[str, str, Decimal | str | int | None]] = (),
) -> MetricResult:
    """A synthetic engine result (default variants of the registry keys)."""
    number = None if value is None else D(value)
    reason_tuple = tuple(reasons)
    if status is None:
        if number is None:
            status = Status.NOT_COMPUTABLE
        else:
            status = Status.WARNING if reason_tuple else Status.OK
    if variants is None:
        variants = {k: DEFAULT_VARIANTS[k] for k in REGISTRY[metric_id].variant_keys}
    return MetricResult(
        metric_id=metric_id,
        status=status,
        value=number,
        unit=REGISTRY[metric_id].unit,
        variants=MappingProxyType(dict(variants)),
        reasons=reason_tuple,
        inputs=tuple(
            InputRef(ref, period, None if v is None else D(v))  # type: ignore[arg-type]
            for ref, period, v in inputs
        ),
        formula_set=FS,
    )


def year(y: int) -> tuple[date, date]:
    return date(y, 1, 1), date(y, 12, 31)


def view(
    analysis_id: str,
    y: int,
    metrics: Iterable[MetricResult],
    *,
    entity: str = ALFA,
    blocked: bool = False,
    prior_snapshot: str | None = None,
    period: tuple[date, date] | None = None,
    current_snapshot: str | None = None,
) -> AnalysisView:
    start, end = period or year(y)
    results: dict[str, MetricResult] = {m.metric_id: m for m in metrics}
    for metric_id in REGISTRY:
        if metric_id not in results:
            results[metric_id] = mr(metric_id, None, reasons=[STUB])
    return AnalysisView(
        analysis_id=analysis_id,
        entity_id=entity,
        formula_set=FS,
        formula_set_digest=DIGEST,
        blocked=blocked,
        current_snapshot_id=current_snapshot or f"snap-{analysis_id}",
        prior_snapshot_id=prior_snapshot,
        period_start=start,
        period_end=end,
        results=results,
    )


def averaged(
    metric_id: str,
    value: Decimal | str,
    flow: Decimal | str,
    current: Decimal | str,
    prior: Decimal | str | None,
    *,
    days: int = 365,
    annualized: bool = False,
) -> MetricResult:
    """ROE or ROA with the lineage of RULES §3.4."""
    flow_id, stock_id = {"ROE": ("NET_INCOME", "EQUITY"), "ROA": ("EBIT", "TOTAL_ASSETS")}[
        metric_id
    ]
    inputs: list[tuple[str, str, Any]] = [
        (flow_id, "current", flow),
        (stock_id, "current", current),
    ]
    if prior is not None:
        inputs.append((stock_id, "prior", prior))
    inputs.append(("param:period_days", "current", days))
    average = "avg_two_point" if prior is not None else "closing_only"
    return mr(
        metric_id,
        value,
        variants={"average": average},
        reasons=[ANNUALIZED] if annualized else [],
        inputs=inputs,
    )


# --- E-09a data (RULES §9.2) ----------------------------------------------------------------
E09A = {
    2023: {
        "NET_INCOME": "80000.00",
        "PRE_TAX_INCOME": "100000.00",
        "EBIT": "125000.00",
        "REVENUE": "1000000.00",
        "TA": ("700000.00", "900000.00"),
        "EQ": ("420000.00", "380000.00"),
        "ROE": "0.2",
        "ROA": "0.15625",
    },
    2024: {
        "NET_INCOME": "90000.00",
        "PRE_TAX_INCOME": "112500.00",
        "EBIT": "150000.00",
        "REVENUE": "1200000.00",
        "TA": ("900000.00", "1100000.00"),
        "EQ": ("380000.00", "420000.00"),
        "ROE": "0.225",
        "ROA": "0.15",
    },
}


def dupont_metrics(data: Mapping[str, Any]) -> list[MetricResult]:
    ni, ebt, ebit, rev = (D(data[k]) for k in ("NET_INCOME", "PRE_TAX_INCOME", "EBIT", "REVENUE"))
    ta_prior, ta_current = data["TA"]
    eq_prior, eq_current = data["EQ"]
    return [
        averaged("ROE", data["ROE"], ni, eq_current, eq_prior),
        averaged("ROA", data["ROA"], ebit, ta_current, ta_prior),
        mr("NET_MARGIN", ni / rev),
        mr("EBIT_MARGIN", ebit / rev),
        mr("REVENUE", rev),
        mr("NET_INCOME", ni),
        mr("PRE_TAX_INCOME", ebt),
        mr("EBIT", ebit),
        mr("EQUITY", eq_current),
        mr("TOTAL_ASSETS", ta_current),
    ]


def e09a_views() -> list[AnalysisView]:
    a23 = view("a_2023", 2023, dupont_metrics(E09A[2023]))
    a24 = view("a_2024", 2024, dupont_metrics(E09A[2024]), prior_snapshot="snap-a_2023")
    return [a23, a24]


# --- E-09c data (RULES §9.4) ----------------------------------------------------------------
E09C = {
    2023: {
        "CE.A.1": "1000000.00",
        "CE.A.2": "0.00",
        "CE.A.3": "0.00",
        "CE.A.4": "0.00",
        "CE.A.5": "20000.00",
        "CE.B.6": "400000.00",
        "CE.B.7": "200000.00",
        "CE.B.8": "50000.00",
        "CE.B.9": "250000.00",
        "CE.B.11": "-10000.00",
        "CE.B.14": "10000.00",
    },
    2024: {
        "CE.A.1": "1200000.00",
        "CE.A.2": "10000.00",
        "CE.A.3": "0.00",
        "CE.A.4": "0.00",
        "CE.A.5": "15000.00",
        "CE.B.6": "500000.00",
        "CE.B.7": "230000.00",
        "CE.B.8": "50000.00",
        "CE.B.9": "280000.00",
        "CE.B.11": "5000.00",
        "CE.B.14": "12000.00",
    },
}


def ebitda_metrics(
    items: Mapping[str, Decimal | str],
    variant: str = "ebitda_reported",
    adjustments: Iterable[Decimal | str] = (),
) -> list[MetricResult]:
    """PRODUCTION_VALUE_OPERATING, EXTERNAL_COSTS, VALUE_ADDED, EBITDA (+ margin, revenue)
    with the lineage of RULES §3.4, computed like fs-1.1.0 §4."""
    x = {k: D(v) for k, v in items.items()}
    pvo = x["CE.A.1"] + x["CE.A.2"] + x["CE.A.3"] + x["CE.A.4"]
    ext = x["CE.B.6"] + x["CE.B.11"] + x["CE.B.7"] + x["CE.B.8"]
    va = pvo + x["CE.A.5"] - ext - x["CE.B.14"]
    ebitda = va - x["CE.B.9"]
    ebitda_inputs: list[tuple[str, str, Any]] = [
        ("VALUE_ADDED", "current", va),
        ("CE.B.9", "current", x["CE.B.9"]),
    ]
    if variant == "ebitda_core":
        ebitda = ebitda - x["CE.A.5"] + x["CE.B.14"]
        ebitda_inputs += [("CE.A.5", "current", x["CE.A.5"]), ("CE.B.14", "current", x["CE.B.14"])]
    adj = [D(a) for a in adjustments]
    if variant == "ebitda_adjusted":
        for index, amount in enumerate(adj):
            ebitda_inputs.append((f"param:ebitda_adjustments[{index}]", "current", amount))
        ebitda = ebitda + sum(adj, D(0))
    variants = {"ebitda": variant}
    revenue = x["CE.A.1"]
    return [
        mr(
            "PRODUCTION_VALUE_OPERATING",
            pvo,
            inputs=[(c, "current", x[c]) for c in ("CE.A.1", "CE.A.2", "CE.A.3", "CE.A.4")],
        ),
        mr(
            "EXTERNAL_COSTS",
            ext,
            inputs=[(c, "current", x[c]) for c in ("CE.B.6", "CE.B.11", "CE.B.7", "CE.B.8")],
        ),
        mr(
            "VALUE_ADDED",
            va,
            inputs=[
                ("PRODUCTION_VALUE_OPERATING", "current", pvo),
                ("CE.A.5", "current", x["CE.A.5"]),
                ("EXTERNAL_COSTS", "current", ext),
                ("CE.B.14", "current", x["CE.B.14"]),
            ],
        ),
        mr("EBITDA", ebitda, variants=variants, inputs=ebitda_inputs),
        mr("REVENUE", revenue),
        mr("EBITDA_MARGIN", ebitda / revenue, variants=variants),
    ]


def e09c_views(variant: str = "ebitda_reported") -> list[AnalysisView]:
    adj = {2023: ["1000.00"], 2024: ["2500.00", "-300.00"]}
    return [
        view(
            f"a_{y}",
            y,
            ebitda_metrics(E09C[y], variant, adj[y] if variant == "ebitda_adjusted" else ()),
            prior_snapshot=None if y == 2023 else "snap-a_2023",
        )
        for y in (2023, 2024)
    ]


# --- engine views -----------------------------------------------------------------------------
YEAR_CHANGES: dict[int, dict[str, int]] = {
    2022: {"CE.A.1": 850_000, "CE.20": 38_000, "SP.C.IV.1": 50_000},
    2023: {"CE.A.1": 900_000, "CE.20": 40_000, "SP.C.IV.1": 60_000, "SP.P.D.4.E": 90_000},
    2024: {"CE.A.1": 1_000_000, "CE.20": 49_000},
    2025: {"CE.A.1": 950_000, "CE.20": 30_000, "SP.C.IV.1": 90_000, "CE.B.7": 170_000},
}


def statement(y: int, **changes: int) -> Statement:
    values = balanced({**CURRENT, **YEAR_CHANGES[y], **changes})
    return stmt(values, period=year(y))


def engine_view(
    y: int,
    *,
    entity: str = ALFA,
    prior: bool = True,
    params: AnalysisParameters | None = None,
    changes: Mapping[str, int] | None = None,
    prior_changes: Mapping[str, int] | None = None,
) -> AnalysisView:
    current = statement(y, **(changes or {}))
    previous = statement(y - 1, **(prior_changes or {})) if prior else None
    analysis = analyze(current, previous, params or AnalysisParameters())
    return AnalysisView.from_analysis(
        analysis,
        analysis_id=f"{entity}-a{y}",
        entity_id=entity,
        current_snapshot_id=f"{entity}-s{y}",
        prior_snapshot_id=f"{entity}-s{y - 1}" if prior else None,
        period_start=current.period_start,
        period_end=current.period_end,
    )


def engine_series(*years: int, **kwargs: Any) -> list[AnalysisView]:
    return [engine_view(y, **kwargs) for y in years]
