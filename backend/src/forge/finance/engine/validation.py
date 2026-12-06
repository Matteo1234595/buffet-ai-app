"""Statement validations V-01 … V-09 (spec §3).

``TOL = 0`` for every source: identities are exact. V-01 … V-05, V-07 and V-08(a)
(negative cash) run on each statement before the computation, also when other checks
block; V-06 and V-09 are attributed to the current statement; V-08(b) (days indicators
over 365) runs after the computation, on the current statement, only if nothing blocks.
Any ``error`` blocks every result.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from typing import Literal

from forge.finance.engine._decimal import ZERO
from forge.finance.engine.chart import MAY_BE_NEGATIVE, NODES
from forge.finance.engine.model import MetricResult, Statement, ValidationItem
from forge.finance.engine.resolve import Resolver

Role = Literal["current", "prior"]

_DAYS_LIMIT = 365
_ORDER = ("V-01", "V-02", "V-03", "V-04", "V-05", "V-06", "V-07", "V-08", "V-09")


def _error(code: str, role: Role, message: str, refs: tuple[str, ...] = ()) -> ValidationItem:
    return ValidationItem(code, "error", role, message, refs)


def _warning(code: str, role: Role, message: str, refs: tuple[str, ...] = ()) -> ValidationItem:
    return ValidationItem(code, "warning", role, message, refs)


def _provided_codes(statement: Statement) -> list[str]:
    """Codes provided in ``values``, in chart order (deterministic)."""
    return [code for code in NODES if code in statement.values]


def validate_statement(res: Resolver, role: Role) -> list[ValidationItem]:
    """V-01 … V-05, V-07 and V-08(a) on one statement (exact comparisons, ``TOL = 0``)."""
    statement = res.statement
    items: list[ValidationItem] = []

    assets, liabilities = res.resolve("SP.TOT_ATTIVO"), res.resolve("SP.TOT_PASSIVO")
    if assets is None or liabilities is None:
        items.append(
            _error(
                "V-01",
                role,
                "Totale attivo o totale passivo non determinabili.",
                ("SP.TOT_ATTIVO", "SP.TOT_PASSIVO"),
            )
        )
    elif assets != liabilities:
        items.append(
            _error(
                "V-01",
                role,
                "Il totale attivo non coincide con il totale passivo e patrimonio netto.",
                ("SP.TOT_ATTIVO", "SP.TOT_PASSIVO"),
            )
        )

    for code in _provided_codes(statement):
        if code == "CE.AB" or not NODES[code].children:
            continue
        children_sum = res.sum_children(code)
        if children_sum is not None and statement.values[code] != children_sum:
            items.append(
                _error(
                    "V-02",
                    role,
                    f"La voce {code} non coincide con la somma delle sue componenti.",
                    (code,),
                )
            )

    equity_result, income_result = res.resolve("SP.P.A.IX"), res.resolve("CE.21")
    if equity_result is not None and income_result is not None and equity_result != income_result:
        items.append(
            _error(
                "V-03",
                role,
                "L'utile (perdita) dello stato patrimoniale non coincide con quello "
                "del conto economico.",
                ("SP.P.A.IX", "CE.21"),
            )
        )

    if "CE.AB" in statement.values:
        prod_value, prod_costs = res.resolve("CE.A"), res.resolve("CE.B")
        if (
            prod_value is not None
            and prod_costs is not None
            and statement.values["CE.AB"] != prod_value - prod_costs
        ):
            items.append(
                _error(
                    "V-04",
                    role,
                    "La differenza tra valore e costi della produzione dichiarata non coincide "
                    "con A - B.",
                    ("CE.AB", "CE.A", "CE.B"),
                )
            )

    items.extend(
        _warning(
            "V-05",
            role,
            f"La voce {code} ha un valore negativo non coerente con la sua natura.",
            (code,),
        )
        for code in _provided_codes(statement)
        if code not in MAY_BE_NEGATIVE and statement.values[code] < ZERO
    )

    if not statement.is_twelve_months:
        items.append(
            _warning(
                "V-07",
                role,
                "L'esercizio non è di 12 mesi: gli indicatori di flusso sono annualizzati.",
            )
        )

    cash = res.resolve("SP.C.IV")
    if cash is not None and cash < ZERO:
        items.append(_warning("V-08", role, "Disponibilità liquide negative.", ("SP.C.IV",)))
    return items


def validate_pair(current: Statement, prior_res: Resolver) -> list[ValidationItem]:
    """V-06 (comparative vs prior statement) and V-09 (contiguous periods)."""
    items: list[ValidationItem] = []
    prior = prior_res.statement
    if current.comparative is not None:
        differing = tuple(
            code
            for code in NODES
            if code in current.comparative
            and (prior_value := prior_res.resolve(code)) is not None
            and prior_value != current.comparative[code]
        )
        if differing:
            items.append(
                _warning(
                    "V-06",
                    "current",
                    "Il comparativo pubblicato nel bilancio corrente differisce dal bilancio "
                    "dell'esercizio precedente (possibili riclassificazioni).",
                    differing,
                )
            )
    if prior.period_end + timedelta(days=1) != current.period_start:
        items.append(
            _error(
                "V-09",
                "current",
                "L'esercizio precedente non è immediatamente contiguo all'esercizio corrente.",
            )
        )
    return items


def validate(resolvers: Mapping[Role, Resolver]) -> list[ValidationItem]:
    """Pre-computation validations on current and (if provided) prior statements."""
    items = validate_statement(resolvers["current"], "current")
    prior = resolvers.get("prior")
    if prior is not None:
        items.extend(validate_statement(prior, "prior"))
        items.extend(validate_pair(resolvers["current"].statement, prior))
    return sort_items(items)


def post_validation(results: Mapping[str, MetricResult]) -> list[ValidationItem]:
    """V-08(b): DSO, DPO or DIO strictly over 365 days (current statement, if computed)."""
    items: list[ValidationItem] = []
    for metric_id in ("DSO", "DPO", "DIO"):
        result = results.get(metric_id)
        if result is not None and result.value is not None and result.value > _DAYS_LIMIT:
            items.append(
                _warning(
                    "V-08",
                    "current",
                    f"Valore anomalo dell'indicatore {metric_id}: oltre 365 giorni.",
                    (metric_id,),
                )
            )
    return items


def sort_items(items: list[ValidationItem]) -> list[ValidationItem]:
    """Deterministic order: by check code, then current before prior (stable otherwise)."""
    return sorted(items, key=lambda i: (_ORDER.index(i.code), i.statement != "current"))
