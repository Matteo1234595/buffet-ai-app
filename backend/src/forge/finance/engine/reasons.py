"""Stable reason codes and Italian user-facing messages (no company data in messages)."""

from __future__ import annotations

from forge.finance.engine.model import Reason

_PERIOD_IT = {"current": "esercizio corrente", "prior": "esercizio precedente"}


def missing_input(ref: str, period: str) -> Reason:
    return Reason(
        "missing_input",
        f"Dato di input non disponibile o non calcolabile: {ref} ({_PERIOD_IT[period]}).",
    )


def missing_prior_value(ref: str) -> Reason:
    return Reason(
        "missing_prior_value",
        f"Il valore dell'esercizio precedente di {ref} non è calcolabile: "
        "la media non può essere determinata.",
    )


def missing_parameter(name: str) -> Reason:
    return Reason("missing_parameter", f"Parametro richiesto non fornito: {name}.")


def current_period_only(name: str) -> Reason:
    return Reason(
        "missing_parameter",
        f"Il parametro {name} si riferisce solo all'esercizio corrente: "
        "manca il valore per l'esercizio precedente.",
    )


def invalid_parameter(name: str, detail: str) -> Reason:
    return Reason("invalid_parameter", f"Parametro non valido: {name} ({detail}).")


def zero_denominator(what: str) -> Reason:
    return Reason("zero_denominator", f"Indicatore non calcolabile: {what} è pari a zero.")


def non_positive_denominator(what: str) -> Reason:
    return Reason(
        "non_positive_denominator",
        f"Indicatore non significativo: {what} è negativo.",
    )


def requires_prior_period() -> Reason:
    return Reason(
        "requires_prior_period",
        "Il calcolo richiede il bilancio dell'esercizio precedente.",
    )


def requires_forecast_module() -> Reason:
    return Reason(
        "requires_forecast_module",
        "La variante previsionale richiede il budget di tesoreria, "
        "non ancora disponibile in questo formula set.",
    )


def not_burning_cash() -> Reason:
    return Reason(
        "not_burning_cash",
        "Nel periodo i flussi operativi al netto degli investimenti non sono negativi: "
        "l'autonomia di cassa non è definita.",
    )


def non_positive_cash() -> Reason:
    return Reason(
        "non_positive_cash",
        "Le disponibilità liquide non sono positive: l'autonomia di cassa non è definita.",
    )


def validation_failed() -> Reason:
    return Reason(
        "validation_failed",
        "Le validazioni del bilancio hanno rilevato errori bloccanti: nessun valore è calcolato.",
    )


def annualized() -> Reason:
    return Reason(
        "annualized",
        "L'esercizio non è di 12 mesi: il flusso è stato annualizzato (365 / giorni del periodo).",
    )


def negative_equity() -> Reason:
    return Reason("negative_equity", "Il patrimonio netto è negativo.")


def negative_denominator(what: str) -> Reason:
    return Reason(
        "negative_denominator",
        f"{what} è negativo: il valore è calcolato ma non è interpretabile come multiplo.",
    )
