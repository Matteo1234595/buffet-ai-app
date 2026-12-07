"""Canonical serialisation of engine inputs and outputs.

Amounts and rates travel as decimal strings, never as JSON numbers: a float would
change the value before the engine sees it (CLAUDE.md §2.2). Hashes are SHA-256 of a
canonical JSON form (sorted keys, no spaces), so equal content always hashes equally.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import ROUND_HALF_EVEN, Context, Decimal
from typing import Any

from forge.finance.engine.model import (
    AnalysisParameters,
    CapmInputs,
    DebtService,
    EbitdaAdjustment,
    Statement,
)

_CONTEXT = Context(prec=60, rounding=ROUND_HALF_EVEN)
_CENT = Decimal("0.01")
_COLUMN_QUANTUM = Decimal("1E-10")  # numeric(28,10)
_COLUMN_LIMIT = Decimal(10) ** 18


def canonical_hash(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def amount_text(value: Decimal) -> str:
    """Fixed-point text with exactly two decimals (amounts are checked by the engine).

    Zero has one form: ``-0.00`` would hash differently from the ``0.00`` that
    PostgreSQL stores, and a valid snapshot would then fail its integrity check."""
    text = value.quantize(_CENT, context=_CONTEXT)
    return format(text.copy_abs() if text.is_zero() else text, "f")


def exact_text(value: Decimal) -> str:
    """The engine value as fixed-point text, without rounding."""
    return format(value, "f")


def column_value(value: Decimal) -> Decimal | None:
    """``numeric(28,10)`` form of an engine value, or None if it does not fit."""
    if value.adjusted() >= 18:  # checked before quantize: no InvalidOperation
        return None
    rounded = value.quantize(_COLUMN_QUANTUM, context=_CONTEXT)
    return rounded if rounded.copy_abs() < _COLUMN_LIMIT else None


def statement_content(statement: Statement, entity_id: str) -> dict[str, Any]:
    """Everything a snapshot asserts, in canonical form: the input of ``content_hash``."""
    comparative = statement.comparative
    return {
        "entity_id": entity_id,
        "period_start": statement.period_start.isoformat(),
        "period_end": statement.period_end.isoformat(),
        "schema": statement.schema.value,
        "complete": statement.complete,
        "source_kind": statement.source_kind,
        "values": {k: amount_text(v) for k, v in sorted(statement.values.items())},
        "comparative": (
            None
            if comparative is None
            else {k: amount_text(v) for k, v in sorted(comparative.items())}
        ),
    }


def _dec(value: Decimal | None) -> str | None:
    """Canonical text: ``1.5`` and ``1.50`` are the same parameter and hash equally."""
    if value is None:
        return None
    if value.is_zero():
        return "0"
    return format(value.normalize(_CONTEXT), "f")


def parameters_to_json(params: AnalysisParameters) -> dict[str, Any]:
    """Every field, defaults included: the stored parameters fully describe the run."""
    return {
        "pfn_variant": params.pfn_variant,
        "c3_readily_liquid": params.c3_readily_liquid,
        "lease_debt": _dec(params.lease_debt),
        "intragroup_financial_debt": _dec(params.intragroup_financial_debt),
        "prior_lease_debt": _dec(params.prior_lease_debt),
        "prior_intragroup_financial_debt": _dec(params.prior_intragroup_financial_debt),
        "ebitda_variant": params.ebitda_variant,
        "ebitda_adjustments": [
            {"label": a.label, "amount": _dec(a.amount), "note": a.note}
            for a in params.ebitda_adjustments
        ],
        "vat_rate": _dec(params.vat_rate),
        "nopat_tax_rate": _dec(params.nopat_tax_rate),
        "cost_of_equity": _dec(params.cost_of_equity),
        "capm": None
        if params.capm is None
        else {
            "risk_free": _dec(params.capm.risk_free),
            "beta": _dec(params.capm.beta),
            "market_risk_premium": _dec(params.capm.market_risk_premium),
            "additional_premium": _dec(params.capm.additional_premium),
        },
        "cost_of_debt": _dec(params.cost_of_debt),
        "wacc_tax_rate": _dec(params.wacc_tax_rate),
        "target_debt_weight": _dec(params.target_debt_weight),
        "dscr_variant": params.dscr_variant,
        "debt_service": None
        if params.debt_service is None
        else {
            "principal": _dec(params.debt_service.principal),
            "interest": _dec(params.debt_service.interest),
        },
        "maintenance_capex": _dec(params.maintenance_capex),
    }


def _opt(data: Mapping[str, Any], key: str) -> Decimal | None:
    raw = data.get(key)
    return None if raw is None else Decimal(str(raw))


def parameters_from_json(data: Mapping[str, Any]) -> AnalysisParameters:
    """Inverse of ``parameters_to_json``. Missing keys take the engine's named defaults.

    Raises ``TypeError``/``ValueError`` (from the engine contract) on invalid values.
    """
    capm = data.get("capm")
    debt = data.get("debt_service")
    return AnalysisParameters(
        pfn_variant=data.get("pfn_variant", "pfn_bank_practice"),
        c3_readily_liquid=bool(data.get("c3_readily_liquid", False)),
        lease_debt=_opt(data, "lease_debt"),
        intragroup_financial_debt=_opt(data, "intragroup_financial_debt"),
        prior_lease_debt=_opt(data, "prior_lease_debt"),
        prior_intragroup_financial_debt=_opt(data, "prior_intragroup_financial_debt"),
        ebitda_variant=data.get("ebitda_variant", "ebitda_reported"),
        ebitda_adjustments=tuple(
            EbitdaAdjustment(label=a["label"], amount=Decimal(str(a["amount"])), note=a["note"])
            for a in data.get("ebitda_adjustments", ())
        ),
        vat_rate=_opt(data, "vat_rate"),
        nopat_tax_rate=_opt(data, "nopat_tax_rate"),
        cost_of_equity=_opt(data, "cost_of_equity"),
        capm=None
        if capm is None
        else CapmInputs(
            risk_free=Decimal(str(capm["risk_free"])),
            beta=Decimal(str(capm["beta"])),
            market_risk_premium=Decimal(str(capm["market_risk_premium"])),
            additional_premium=Decimal(str(capm["additional_premium"])),
        ),
        cost_of_debt=_opt(data, "cost_of_debt"),
        wacc_tax_rate=_opt(data, "wacc_tax_rate"),
        target_debt_weight=_opt(data, "target_debt_weight"),
        dscr_variant=data.get("dscr_variant", "dscr_historical"),
        debt_service=None
        if debt is None
        else DebtService(
            principal=Decimal(str(debt["principal"])), interest=Decimal(str(debt["interest"]))
        ),
        maintenance_capex=_opt(data, "maintenance_capex"),
    )
