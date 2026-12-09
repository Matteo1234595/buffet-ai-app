"""Build (or check) the frozen fixtures GI-01 ... GI-08 (RULES rs-1.0.0 section 16.4).

Usage, from ``backend/``::

    .venv/bin/python -m tests.finance.golden_intelligence.build_fixtures          # write
    .venv/bin/python -m tests.finance.golden_intelligence.build_fixtures --check  # exit 1 if stale

Every fixture is a set of **synthetic views** (``"synthetic_view": true``): the analyses are
written here from a few synthetic amounts per fiscal year (``Facts``) with the formulas of
``docs/FORMULAS_fs-1.1.0.md``, evaluated in ``Decimal`` at precision 28 / ROUND_HALF_EVEN as
the engine does, plus hand-made cases (blocked analyses, abbreviated schema, engine reasons).
They are not produced by running the engine on statements, so the reproduction test of
section 16.4 (FI-03) does not apply to them (see README).

This module does not import the engine nor the intelligence package. Only synthetic
``FORGE-TEST-`` entities. Output is deterministic.
"""

# ruff: noqa: PLR0912, PLR0917

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from pathlib import Path
from typing import Any

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
FORMULA_SET = "fs-1.1.0"
# FORMULA_SET_DIGEST of fs-1.1.0 (section 3.3), written here as data.
FORMULA_SET_DIGEST = "1fbb1c84be6c23c9ee82f308166e9308c5aa95ab3218790a3a1ef9bf7d189dbf"
ILLUSTRATIVE = {"key": "forge-illustrative@rs-1.0.0"}

CTX = Context(prec=28, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Overflow])
ZERO = Decimal(0)
ONE = Decimal(1)
D365 = Decimal(365)


def d(text: str) -> Decimal:
    return Decimal(text)


def canon(x: Decimal) -> str:
    return str(CTX.add(x, ZERO))


# ------------------------------------------------------------------ engine reason texts
# Messages of fs-1.1.0 reasons, as data for the synthetic views.
_PERIOD_IT = {"current": "esercizio corrente", "prior": "esercizio precedente"}


def r_missing_input(ref: str, period: str = "current") -> tuple[str, str]:
    return (
        "missing_input",
        f"Dato di input non disponibile o non calcolabile: {ref} ({_PERIOD_IT[period]}).",
    )


def r_missing_parameter(name: str) -> tuple[str, str]:
    return ("missing_parameter", f"Parametro richiesto non fornito: {name}.")


def r_zero_denominator(what: str) -> tuple[str, str]:
    return ("zero_denominator", f"Indicatore non calcolabile: {what} è pari a zero.")


def r_non_positive(what: str) -> tuple[str, str]:
    return ("non_positive_denominator", f"Indicatore non significativo: {what} è negativo.")


R_REQUIRES_PRIOR = (
    "requires_prior_period",
    "Il calcolo richiede il bilancio dell'esercizio precedente.",
)
R_FORECAST = (
    "requires_forecast_module",
    "La variante previsionale richiede il budget di tesoreria, non ancora disponibile in "
    "questo formula set.",
)
R_NOT_BURNING = (
    "not_burning_cash",
    "Nel periodo i flussi operativi al netto degli investimenti non sono negativi: "
    "l'autonomia di cassa non è definita.",
)
R_NON_POSITIVE_CASH = (
    "non_positive_cash",
    "Le disponibilità liquide non sono positive: l'autonomia di cassa non è definita.",
)
R_VALIDATION_FAILED = (
    "validation_failed",
    "Le validazioni del bilancio hanno rilevato errori bloccanti: nessun valore è calcolato.",
)
R_ANNUALIZED = (
    "annualized",
    "L'esercizio non è di 12 mesi: il flusso è stato annualizzato (365 / giorni del periodo).",
)
R_NEGATIVE_EQUITY = ("negative_equity", "Il patrimonio netto è negativo.")
R_NEGATIVE_DENOMINATOR = (
    "negative_denominator",
    "L'EBITDA è negativo: il valore è calcolato ma non è interpretabile come multiplo.",
)


# ------------------------------------------------------------------ facts of one fiscal year


@dataclass(frozen=True)
class Facts:
    """Synthetic amounts of one fiscal year (strings with at most 2 decimals)."""

    start: str
    end: str
    A1: str
    B9: str
    DA: str  # D_AND_A: EBIT = EBITDA (reported) - DA
    INT: str  # INTEREST_EXPENSE
    EBT: str
    NI: str
    TA: str
    E: str
    CA: str
    CL: str
    INV: str
    CASH: str
    CIN: str | None
    TR: str | None
    TP: str | None
    FD: str | None
    CFO: str | None
    CFI: str | None
    A2: str = "0.00"
    A3: str = "0.00"
    A4: str = "0.00"
    A5: str = "0.00"
    B6: str = "0.00"
    B7: str = "0.00"
    B8: str = "0.00"
    B11: str = "0.00"
    B14: str = "0.00"
    debt_service: tuple[str, str] | None = None  # (principal, interest)
    vat: str | None = "0.22"
    nopat: str | None = "0.24"
    ebitda_variant: str = "ebitda_reported"
    adjustments: tuple[str, ...] = ()
    dscr_variant: str = "dscr_historical"


@dataclass(frozen=True)
class Balances:
    """Balances of the prior statement used for averages (fs-1.1.0 section 1.7)."""

    TA: str
    E: str
    CIN: str | None


def balances(f: Facts) -> Balances:
    return Balances(f.TA, f.E, f.CIN)


def _twelve(start: date, end: date) -> bool:
    anniversary = date(start.year + 1, start.month, start.day)
    return (anniversary - end).days == 1


@dataclass
class Builder:
    """Emulates the engine results needed by rs-1.0.0 for one analysis."""

    f: Facts
    prior: Balances | None
    res: dict[str, dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        start, end = date.fromisoformat(self.f.start), date.fromisoformat(self.f.end)
        self.days = (end - start).days + 1
        self.twelve = _twelve(start, end)
        self.df = D365 if self.twelve else Decimal(self.days)

    # -- primitives ------------------------------------------------------------------
    def put(
        self,
        mid: str,
        value: Decimal | None,
        unit: str,
        variants: Mapping[str, str] | None = None,
        reasons: list[tuple[str, str]] | None = None,
        inputs: list[tuple[str, str, Decimal | str | None]] | None = None,
        status: str | None = None,
    ) -> None:
        reasons = reasons or []
        if status is None:
            status = "not_computable" if value is None else ("warning" if reasons else "ok")
        self.res[mid] = {
            "status": status,
            "value_exact": None if value is None else canon(value),
            "unit": unit,
            "variants": dict(sorted((variants or {}).items())),
            "reasons": [{"code": c, "message": m} for c, m in reasons],
            "inputs": [
                {
                    "ref": ref,
                    "period": period,
                    "value": None if v is None else (v if isinstance(v, str) else canon(v)),
                }
                for ref, period, v in (inputs or [])
            ],
        }

    def val(self, mid: str) -> Decimal | None:
        text = self.res[mid]["value_exact"]
        return None if text is None else Decimal(text)

    def nc_input(self, *mids: str) -> str | None:
        for m in mids:
            if self.res[m]["status"] == "not_computable":
                return m
        return None

    def ann(self, x: Decimal) -> Decimal:
        return x if self.twelve else CTX.divide(CTX.multiply(x, D365), Decimal(self.days))

    @property
    def avg_variant(self) -> str:
        return "avg_two_point" if self.prior is not None else "closing_only"

    # -- results ---------------------------------------------------------------------
    def build(self) -> dict[str, dict[str, Any]]:
        self._amounts()
        self._profitability()
        self._liquidity()
        self._solidity()
        return dict(sorted(self.res.items()))

    def _amounts(self) -> None:
        f = self.f
        a = {k: d(getattr(f, k)) for k in ("A1", "A2", "A3", "A4", "A5")}
        b = {k: d(getattr(f, k)) for k in ("B6", "B7", "B8", "B9", "B11", "B14")}
        cur = "current"
        self.put("REVENUE", a["A1"], "eur", inputs=[("CE.A.1", cur, a["A1"])])
        pvo = a["A1"] + a["A2"] + a["A3"] + a["A4"]
        self.put(
            "PRODUCTION_VALUE_OPERATING",
            pvo,
            "eur",
            inputs=[(f"CE.A.{i}", cur, a[f"A{i}"]) for i in (1, 2, 3, 4)],
        )
        ext = b["B6"] + b["B11"] + b["B7"] + b["B8"]
        self.put(
            "EXTERNAL_COSTS",
            ext,
            "eur",
            inputs=[(f"CE.B.{i}", cur, b[f"B{i}"]) for i in (6, 11, 7, 8)],
        )
        va = pvo + a["A5"] - ext - b["B14"]
        self.put(
            "VALUE_ADDED",
            va,
            "eur",
            inputs=[
                ("PRODUCTION_VALUE_OPERATING", cur, pvo),
                ("CE.A.5", cur, a["A5"]),
                ("EXTERNAL_COSTS", cur, ext),
                ("CE.B.14", cur, b["B14"]),
            ],
        )
        reported = va - b["B9"]
        inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("VALUE_ADDED", cur, va),
            ("CE.B.9", cur, b["B9"]),
        ]
        variant = f.ebitda_variant
        ebitda: Decimal | None = reported
        reasons: list[tuple[str, str]] = []
        if variant == "ebitda_core":
            ebitda = reported - a["A5"] + b["B14"]
            inputs += [("CE.A.5", cur, a["A5"]), ("CE.B.14", cur, b["B14"])]
        elif variant == "ebitda_adjusted":
            if not f.adjustments:
                ebitda, reasons = None, [r_missing_parameter("ebitda_adjustments")]
            else:
                for i, adj in enumerate(f.adjustments):
                    inputs.append((f"param:ebitda_adjustments[{i}]", cur, d(adj)))
                ebitda = reported + sum((d(x) for x in f.adjustments), ZERO)
        self.put("EBITDA", ebitda, "eur", {"ebitda": variant}, reasons, inputs)
        ebit = reported - d(f.DA)
        self.put("EBIT", ebit, "eur", inputs=[("CE.AB", cur, ebit)])
        self.put("D_AND_A", d(f.DA), "eur", inputs=[("CE.B.10", cur, d(f.DA))])
        self.put("INTEREST_EXPENSE", d(f.INT), "eur", inputs=[("CE.C.17", cur, d(f.INT))])
        self.put("PRE_TAX_INCOME", d(f.EBT), "eur", inputs=[("CE.PRE_TAX", cur, d(f.EBT))])
        self.put("NET_INCOME", d(f.NI), "eur", inputs=[("CE.21", cur, d(f.NI))])
        self.put("TOTAL_ASSETS", d(f.TA), "eur", inputs=[("SP.TOT_ATTIVO", cur, d(f.TA))])
        self.put("EQUITY", d(f.E), "eur", inputs=[("SP.P.A", cur, d(f.E))])
        self.put("CURRENT_ASSETS", d(f.CA), "eur")
        self.put("CURRENT_LIABILITIES", d(f.CL), "eur")
        self.put("INVENTORIES", d(f.INV), "eur", inputs=[("SP.C.I", cur, d(f.INV))])
        self.put("LIQ_IMMEDIATE", d(f.CASH), "eur", inputs=[("SP.C.IV", cur, d(f.CASH))])
        self.put("CASH", d(f.CASH), "eur", inputs=[("SP.C.IV", cur, d(f.CASH))])
        pfn_v = {"pfn": "pfn_bank_practice"}
        cin_v = {"pfn": "pfn_bank_practice", "c3": "c3_operating"}
        self._optional("CIN", f.CIN, "SP.P.D.7", cin_v)
        self._optional("FIN_DEBT", f.FD, "SP.P.D.4", pfn_v)
        self._optional("TRADE_RECEIVABLES", f.TR, "SP.C.II.1", {})
        self._optional("TRADE_PAYABLES", f.TP, "SP.P.D.7", {})
        fd = self.val("FIN_DEBT")
        if fd is None:
            self.put("PFN", None, "eur", cin_v, [r_missing_input("FIN_DEBT")])
        else:
            self.put(
                "PFN",
                fd - d(f.CASH),
                "eur",
                cin_v,
                inputs=[("FIN_DEBT", cur, fd), ("CASH", cur, d(f.CASH))],
            )
        for mid, fact in (("CF_OPERATING", f.CFO), ("CF_INVESTING", f.CFI)):
            if self.prior is None:
                self.put(mid, None, "eur", reasons=[R_REQUIRES_PRIOR])
            elif fact is None:
                self.put(mid, None, "eur", reasons=[r_missing_input("SP.P.D.1")])
            else:
                self.put(mid, d(fact), "eur")
        if f.nopat is None:
            self.put(
                "NOPAT",
                None,
                "eur",
                reasons=[r_missing_parameter("nopat_tax_rate")],
                inputs=[("EBIT", cur, ebit), ("param:nopat_tax_rate", cur, None)],
            )
        else:
            self.put(
                "NOPAT",
                CTX.multiply(ebit, ONE - d(f.nopat)),
                "eur",
                inputs=[("EBIT", cur, ebit), ("param:nopat_tax_rate", cur, d(f.nopat))],
            )

    def _optional(self, mid: str, fact: str | None, code: str, variants: Mapping[str, str]) -> None:
        if fact is None:
            self.put(mid, None, "eur", variants, [r_missing_input(code)])
        else:
            self.put(mid, d(fact), "eur", variants)

    def _avg_ratio(
        self,
        mid: str,
        flow: str,
        balance_id: str,
        prior_value: str | None,
        what: str,
        variants: Mapping[str, str],
    ) -> None:
        """ROE, ROA, ROI, ROIC, ASSET_TURNOVER (fs-1.1.0 sections 1.6, 1.7, 8.1)."""
        cur = "current"
        variants = {"average": self.avg_variant, **variants}
        missing = self.nc_input(flow, balance_id)
        if missing is not None:
            self.put(mid, None, "ratio", variants, [r_missing_input(missing)])
            return
        x, bal = self.val(flow), self.val(balance_id)
        assert x is not None and bal is not None
        inputs: list[tuple[str, str, Decimal | str | None]] = [
            (flow, cur, x),
            (balance_id, cur, bal),
        ]
        avg = bal
        if self.prior is not None:
            assert prior_value is not None
            inputs.append((balance_id, "prior", d(prior_value)))
            avg = CTX.divide(d(prior_value) + bal, Decimal(2))
        inputs.append(("param:period_days", cur, str(self.days)))
        unit = "multiple" if mid == "ASSET_TURNOVER" else "ratio"
        if avg <= 0:
            self.put(mid, None, unit, variants, [r_non_positive(what)], inputs)
            return
        reasons = [] if self.twelve else [R_ANNUALIZED]
        self.put(mid, CTX.divide(self.ann(x), avg), unit, variants, reasons, inputs)

    def _profitability(self) -> None:
        p = self.prior
        pe, pta, pcin = (None, None, None) if p is None else (p.E, p.TA, p.CIN)
        cin_v = {"pfn": "pfn_bank_practice", "c3": "c3_operating"}
        self._avg_ratio("ROE", "NET_INCOME", "EQUITY", pe, "il patrimonio netto medio", {})
        self._avg_ratio("ROA", "EBIT", "TOTAL_ASSETS", pta, "il totale attivo medio", {})
        what_cin = "il capitale investito netto medio"
        self._avg_ratio("ROI", "EBIT", "CIN", pcin, what_cin, cin_v)
        self._avg_ratio("ROIC", "NOPAT", "CIN", pcin, what_cin, cin_v)
        self._avg_ratio("ASSET_TURNOVER", "REVENUE", "CIN", pcin, what_cin, cin_v)
        rev = self.val("REVENUE")
        assert rev is not None
        for mid, num, variants in (
            ("ROS", "EBIT", {}),
            ("EBIT_MARGIN", "EBIT", {}),
            ("NET_MARGIN", "NET_INCOME", {}),
            ("EBITDA_MARGIN", "EBITDA", {"ebitda": self.f.ebitda_variant}),
        ):
            self._ratio(mid, num, "REVENUE", "i ricavi", "ratio", variants)

    def _ratio(
        self,
        mid: str,
        num: str,
        den: str,
        what: str,
        unit: str,
        variants: Mapping[str, str],
        zero_is_zero_denominator: bool = True,
    ) -> None:
        cur = "current"
        missing = self.nc_input(num, den)
        if missing is not None:
            self.put(mid, None, unit, variants, [r_missing_input(missing)])
            return
        n, dd = self.val(num), self.val(den)
        assert n is not None and dd is not None
        inputs: list[tuple[str, str, Decimal | str | None]] = [(num, cur, n), (den, cur, dd)]
        if dd == 0 and zero_is_zero_denominator:
            self.put(mid, None, unit, variants, [r_zero_denominator(what)], inputs)
        elif dd <= 0:
            self.put(mid, None, unit, variants, [r_non_positive(what)], inputs)
        else:
            self.put(mid, CTX.divide(n, dd), unit, variants, inputs=inputs)

    def _liquidity(self) -> None:
        f = self.f
        cur = "current"
        self._ratio(
            "CURRENT_RATIO",
            "CURRENT_ASSETS",
            "CURRENT_LIABILITIES",
            "le passività correnti",
            "multiple",
            {},
        )
        # DSO (fs-1.1.0 section 8.2)
        days_in = ("param:period_days", cur, str(self.days))
        vat_in = ("param:vat_rate", cur, None if f.vat is None else d(f.vat))
        tr, rev = self.val("TRADE_RECEIVABLES"), self.val("REVENUE")
        assert rev is not None
        dso_inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("TRADE_RECEIVABLES", cur, tr),
            ("REVENUE", cur, rev),
            vat_in,
            days_in,
        ]
        if tr is None:
            self.put("DSO", None, "days", {}, [r_missing_input("TRADE_RECEIVABLES")], dso_inputs)
        elif f.vat is None:
            self.put("DSO", None, "days", {}, [r_missing_parameter("vat_rate")], dso_inputs)
        else:
            den = CTX.multiply(rev, ONE + d(f.vat))
            value = CTX.multiply(CTX.divide(tr, den), self.df)
            self.put("DSO", value, "days", {}, inputs=dso_inputs)
        # DPO
        tp = self.val("TRADE_PAYABLES")
        purchases_items = [d(f.B6), d(f.B7), d(f.B8)]
        dpo_inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("TRADE_PAYABLES", cur, tp),
            ("CE.B.6", cur, purchases_items[0]),
            ("CE.B.7", cur, purchases_items[1]),
            ("CE.B.8", cur, purchases_items[2]),
            vat_in,
            days_in,
        ]
        if tp is None:
            self.put("DPO", None, "days", {}, [r_missing_input("TRADE_PAYABLES")], dpo_inputs)
        elif f.vat is None:
            self.put("DPO", None, "days", {}, [r_missing_parameter("vat_rate")], dpo_inputs)
        else:
            den = CTX.multiply(sum(purchases_items, ZERO), ONE + d(f.vat))
            if den == 0:
                self.put("DPO", None, "days", {}, [r_zero_denominator("gli acquisti")], dpo_inputs)
            else:
                value = CTX.multiply(CTX.divide(tp, den), self.df)
                self.put("DPO", value, "days", {}, inputs=dpo_inputs)
        # DIO
        consumption = d(f.B6) + d(f.B11)
        dio_inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("INVENTORIES", cur, d(f.INV)),
            ("CE.B.6", cur, d(f.B6)),
            ("CE.B.11", cur, d(f.B11)),
            days_in,
        ]
        if consumption == 0:
            self.put(
                "DIO", None, "days", {}, [r_zero_denominator("i consumi di materie")], dio_inputs
            )
        else:
            value = CTX.multiply(CTX.divide(d(f.INV), consumption), self.df)
            self.put("DIO", value, "days", {}, inputs=dio_inputs)
        # CASH_RUNWAY
        runway_v = {"runway": "historical_burn"}
        cash = d(f.CASH)
        if cash <= 0:
            self.put("CASH_RUNWAY", None, "months", runway_v, [R_NON_POSITIVE_CASH])
            return
        missing = self.nc_input("CF_OPERATING", "CF_INVESTING")
        if missing is not None:
            self.put("CASH_RUNWAY", None, "months", runway_v, [r_missing_input(missing)])
            return
        cfo, cfi = self.val("CF_OPERATING"), self.val("CF_INVESTING")
        assert cfo is not None and cfi is not None
        runway_inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("LIQ_IMMEDIATE", cur, cash),
            ("CF_OPERATING", cur, cfo),
            ("CF_INVESTING", cur, cfi),
            days_in,
        ]
        if cfo + cfi >= 0:
            self.put("CASH_RUNWAY", None, "months", runway_v, [R_NOT_BURNING], runway_inputs)
            return
        months = CTX.divide(CTX.multiply(Decimal(self.days), Decimal(12)), D365)
        burn = CTX.divide(-(cfo + cfi), months)
        self.put("CASH_RUNWAY", CTX.divide(cash, burn), "months", runway_v, inputs=runway_inputs)

    def _solidity(self) -> None:
        f = self.f
        cur = "current"
        e, ta = d(f.E), d(f.TA)
        reasons = [R_NEGATIVE_EQUITY] if e < 0 else []
        self.put(
            "EQUITY_RATIO",
            CTX.divide(e, ta),
            "ratio",
            {},
            reasons,
            [("EQUITY", cur, e), ("TOTAL_ASSETS", cur, ta)],
        )
        self._ratio("ICR", "EBIT", "INTEREST_EXPENSE", "gli oneri finanziari", "multiple", {})
        # PFN_EBITDA (warning negative_denominator, annualized)
        v = {"pfn": "pfn_bank_practice", "c3": "c3_operating", "ebitda": f.ebitda_variant}
        missing = self.nc_input("PFN", "EBITDA")
        if missing is not None:
            self.put("PFN_EBITDA", None, "multiple", v, [r_missing_input(missing)])
        else:
            pfn, ebitda = self.val("PFN"), self.val("EBITDA")
            assert pfn is not None and ebitda is not None
            inputs: list[tuple[str, str, Decimal | str | None]] = [
                ("PFN", cur, pfn),
                ("EBITDA", cur, ebitda),
            ]
            if not self.twelve:
                inputs.append(("param:period_days", cur, str(self.days)))
            if ebitda == 0:
                self.put(
                    "PFN_EBITDA", None, "multiple", v, [r_zero_denominator("l'EBITDA")], inputs
                )
            else:
                reasons = [R_NEGATIVE_DENOMINATOR] if ebitda < 0 else []
                if not self.twelve:
                    reasons.append(R_ANNUALIZED)
                self.put(
                    "PFN_EBITDA", CTX.divide(pfn, self.ann(ebitda)), "multiple", v, reasons, inputs
                )
        # DSCR
        v = {"dscr": f.dscr_variant, "ebitda": f.ebitda_variant, "pfn": "pfn_bank_practice"}
        if f.dscr_variant == "dscr_forward_12m_budget":
            self.put("DSCR", None, "multiple", v, [R_FORECAST])
            return
        if f.debt_service is None:
            self.put(
                "DSCR",
                None,
                "multiple",
                v,
                [r_missing_parameter("debt_service")],
                [
                    ("param:debt_service.principal", cur, None),
                    ("param:debt_service.interest", cur, None),
                ],
            )
            return
        principal, interest = (d(x) for x in f.debt_service)
        missing = self.nc_input("CF_OPERATING", "CF_INVESTING")
        ds_inputs: list[tuple[str, str, Decimal | str | None]] = [
            ("CF_OPERATING", cur, self.val("CF_OPERATING")),
            ("CF_INVESTING", cur, self.val("CF_INVESTING")),
            ("param:debt_service.principal", cur, principal),
            ("param:debt_service.interest", cur, interest),
        ]
        if missing is not None:
            self.put("DSCR", None, "multiple", v, [r_missing_input(missing)], ds_inputs)
            return
        cfo, cfi = self.val("CF_OPERATING"), self.val("CF_INVESTING")
        assert cfo is not None and cfi is not None
        self.put(
            "DSCR", CTX.divide(cfo + cfi, principal + interest), "multiple", v, inputs=ds_inputs
        )


# ------------------------------------------------------------------ analyses and fixtures

Mutator = Callable[[dict[str, dict[str, Any]]], None]


def analysis(
    gi: str,
    entity: str,
    f: Facts,
    prior: Balances | None,
    *,
    blocked: bool = False,
    prior_snapshot: str | bool | None = True,
    snapshot_suffix: str = "",
    mutate: Mutator | None = None,
) -> dict[str, Any]:
    """One synthetic AnalysisView (RULES sections 3.1 and 16.4).

    ``prior_snapshot=True`` means "the current snapshot of the previous fiscal year" when a
    prior statement exists, ``None`` when none does; a string is used as given.
    """
    year = f.end[:4] if f.end[5:] == "12-31" else f.end.replace("-", "")
    aid = f"FORGE-TEST-{gi}-{entity}-{year}"
    results = Builder(f, prior).build()
    if blocked:
        for r in results.values():
            r.update(
                status="not_computable",
                value_exact=None,
                inputs=[],
                reasons=[{"code": R_VALIDATION_FAILED[0], "message": R_VALIDATION_FAILED[1]}],
            )
    if mutate is not None:
        mutate(results)
    if prior_snapshot is True:
        prior_snapshot = None if prior is None else f"PREV:{entity}"
    params: dict[str, Any] = {
        "pfn_variant": "pfn_bank_practice",
        "c3_readily_liquid": False,
        "ebitda_variant": f.ebitda_variant,
        "ebitda_adjustments": [{"amount": a} for a in f.adjustments],
        "dscr_variant": f.dscr_variant,
        "vat_rate": f.vat,
        "nopat_tax_rate": f.nopat,
        "debt_service": None
        if f.debt_service is None
        else {"principal": f.debt_service[0], "interest": f.debt_service[1]},
    }
    return {
        "analysis_id": aid,
        "entity_id": f"FORGE-TEST-{gi}-{entity}",
        "period_start": f.start,
        "period_end": f.end,
        "blocked": blocked,
        "current_snapshot_id": f"FORGE-TEST-{gi}-SNAP-{entity}-{year}{snapshot_suffix}",
        "prior_snapshot_id": prior_snapshot,
        "formula_set": FORMULA_SET,
        "formula_set_digest": FORMULA_SET_DIGEST,
        "parameters": params,
        "results": results,
    }


def series(
    gi: str,
    entity: str,
    years: list[Facts],
    prior0: Balances | None,
    *,
    overrides: Mapping[int, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Consecutive analyses of one entity; each year's prior balances are the previous year."""
    out: list[dict[str, Any]] = []
    overrides = overrides or {}
    for i, f in enumerate(years):
        prior = prior0 if i == 0 else balances(years[i - 1])
        kwargs = dict(overrides.get(i, {}))
        if kwargs.pop("no_prior", False):
            prior = None
        a = analysis(gi, entity, f, prior, **kwargs)
        if a["prior_snapshot_id"] == f"PREV:{entity}":
            a["prior_snapshot_id"] = (
                out[-1]["current_snapshot_id"]
                if i > 0
                else f"FORGE-TEST-{gi}-SNAP-{entity}-{int(f.end[:4]) - 1}"
            )
        out.append(a)
    return out


def ids(analyses: list[dict[str, Any]]) -> list[str]:
    return [a["analysis_id"] for a in analyses]


def trend(rid: str, analyses: list[dict[str, Any]], metrics: list[str]) -> dict[str, Any]:
    return {"request_id": rid, "kind": "trend", "analysis_ids": ids(analyses), "metrics": metrics}


ALL_DECOMPOSITIONS = ["DUPONT3", "DUPONT5", "ROI2", "BRIDGE", "VOLMARGIN"]


def decomposition(rid: str, analyses: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "request_id": rid,
        "kind": "decomposition",
        "analysis_ids": ids(analyses),
        "decompositions": ALL_DECOMPOSITIONS,
    }


def alerts(rid: str, analyses: list[dict[str, Any]], policy: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "request_id": rid,
        "kind": "alert_evaluation",
        "analysis_ids": ids(analyses),
        "policy": dict(policy),
    }


def fixture(
    gi: str,
    title: str,
    coverage: list[str],
    analyses: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    policies: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "fixture": gi,
        "title": title,
        "coverage": coverage,
        "formula_set": FORMULA_SET,
        "synthetic_view": True,
        "analyses": analyses,
        "requests": requests,
        "policies": policies or [],
    }


def fy(year: int) -> tuple[str, str]:
    return f"{year}-01-01", f"{year}-12-31"


# ------------------------------------------------------------------ GI-01


def gi01() -> dict[str, Any]:
    s21, e21 = fy(2021)
    years = [
        Facts(
            s21,
            e21,
            A1="900000.00",
            A5="10000.00",
            B6="380000.00",
            B7="190000.00",
            B8="50000.00",
            B9="180000.00",
            B14="8000.00",
            DA="72000.00",
            INT="45000.00",
            EBT="-15000.00",
            NI="-20000.00",
            TA="680000.00",
            E="280000.00",
            CIN="520000.00",
            CA="300000.00",
            CL="250000.00",
            TR="150000.00",
            INV="100000.00",
            TP="100000.00",
            FD="400000.00",
            CASH="20000.00",
            CFO="60000.00",
            CFI="-30000.00",
            debt_service=("30000.00", "10000.00"),
        ),
        Facts(
            *fy(2022),
            A1="950000.00",
            A5="12000.00",
            B6="390000.00",
            B7="195000.00",
            B8="50000.00",
            B9="175000.00",
            B11="-5000.00",
            B14="9000.00",
            DA="108000.00",
            INT="50000.00",
            EBT="-10000.00",
            NI="-15000.00",
            TA="700000.00",
            E="420000.00",
            CIN="560000.00",
            CA="280000.00",
            CL="260000.00",
            TR="160000.00",
            INV="105000.00",
            TP="110000.00",
            FD="450000.00",
            CASH="25000.00",
            CFO="90000.00",
            CFI="-20000.00",
            debt_service=("35000.00", "15000.00"),
        ),
        Facts(
            *fy(2023),
            A1="1000000.00",
            A5="20000.00",
            B6="400000.00",
            B7="200000.00",
            B8="50000.00",
            B9="160000.00",
            B11="-10000.00",
            B14="10000.00",
            DA="85000.00",
            INT="25000.00",
            EBT="100000.00",
            NI="80000.00",
            TA="900000.00",
            E="380000.00",
            CIN="600000.00",
            CA="270000.00",
            CL="280000.00",
            TR="230000.00",
            INV="110000.00",
            TP="180000.00",
            FD="500000.00",
            CASH="30000.00",
            CFO="-20000.00",
            CFI="-30000.00",
            debt_service=("30000.00", "10000.00"),
        ),
        Facts(
            *fy(2024),
            A1="1200000.00",
            A2="10000.00",
            A5="15000.00",
            B6="500000.00",
            B7="230000.00",
            B8="50000.00",
            B9="223000.00",
            B11="5000.00",
            B14="12000.00",
            DA="55000.00",
            INT="37500.00",
            EBT="112500.00",
            NI="90000.00",
            TA="1100000.00",
            E="420000.00",
            CIN="640000.00",
            CA="330000.00",
            CL="300000.00",
            TR="250000.00",
            INV="120000.00",
            TP="200000.00",
            FD="900000.00",
            CASH="40000.00",
            CFO="180000.00",
            CFI="-90000.00",
            debt_service=("45000.00", "15000.00"),
        ),
    ]
    a = series("GI01", "ALFA", years, Balances("650000.00", "300000.00", "500000.00"))
    metrics = ["ROE", "EBITDA_MARGIN", "REVENUE", "CURRENT_RATIO", "DSO", "PFN_EBITDA"]
    return fixture(
        "GI-01",
        "Serie di 4 esercizi di 12 mesi: tutte le regole, trend, scomposizioni, Shapley",
        [
            "tutte le 19 regole con la policy illustrativa, esiti misti",
            "DELTA, TREND (T = 4) su 6 indicatori; DELTA_REL con base negativa (ROE 2022)",
            "DuPont 3/5 (dati di E-09a nel 2023-2024), ROI2, Shapley a 3, 5 e 2 fattori",
            "BRIDGE (reported, CE.B.8 invariata -> -0.00) e VOLMARGIN",
            "LIV-06 con valore (2023), DET-01 triggered, COE-01 e COE-05 triggered",
        ],
        a,
        [
            trend("GI01-TREND", a, metrics),
            trend("GI01-TREND-2Y", a[2:], ["ROE"]),
            decomposition("GI01-DECOMP", a),
            decomposition("GI01-DECOMP-1Y", a[3:]),
            alerts("GI01-ALERTS", a, ILLUSTRATIVE),
        ],
    )


# ------------------------------------------------------------------ GI-02


def gi02() -> dict[str, Any]:
    years = [
        Facts(
            *fy(2023),
            A1="3000000.00",
            B6="1500000.00",
            B7="600000.00",
            B8="100000.00",
            B9="350000.00",
            B14="50000.00",
            DA="100000.00",
            INT="40000.00",
            EBT="260000.00",
            NI="190000.00",
            TA="2200000.00",
            E="900000.00",
            CIN="1600000.00",
            CA="900000.00",
            CL="600000.00",
            TR="600000.00",
            INV="300000.00",
            TP="400000.00",
            FD="700000.00",
            CASH="150000.00",
            CFO="250000.00",
            CFI="-120000.00",
            debt_service=("100000.00", "40000.00"),
        ),
        Facts(
            *fy(2024),
            A1="3300000.00",
            B6="1650000.00",
            B7="650000.00",
            B8="110000.00",
            B9="380000.00",
            B14="60000.00",
            DA="110000.00",
            INT="40000.00",
            EBT="300000.00",
            NI="220000.00",
            TA="2400000.00",
            E="1000000.00",
            CIN="1700000.00",
            CA="950000.00",
            CL="620000.00",
            TR="650000.00",
            INV="320000.00",
            TP="420000.00",
            FD="720000.00",
            CASH="160000.00",
            CFO="280000.00",
            CFI="-130000.00",
            debt_service=("100000.00", "38000.00"),
        ),
        Facts(
            "2025-01-01",
            "2025-06-30",
            A1="1700000.00",
            B6="850000.00",
            B7="330000.00",
            B8="56000.00",
            B9="195000.00",
            B14="30000.00",
            DA="55000.00",
            INT="20000.00",
            EBT="164000.00",
            NI="120000.00",
            TA="2500000.00",
            E="1060000.00",
            CIN="1750000.00",
            CA="980000.00",
            CL="640000.00",
            TR="700000.00",
            INV="330000.00",
            TP="430000.00",
            FD="730000.00",
            CASH="140000.00",
            CFO="120000.00",
            CFI="-70000.00",
            debt_service=("50000.00", "19000.00"),
        ),
        Facts(
            "2025-07-01",
            "2026-06-30",
            A1="3500000.00",
            B6="1750000.00",
            B7="690000.00",
            B8="115000.00",
            B9="400000.00",
            B14="65000.00",
            DA="115000.00",
            INT="38000.00",
            EBT="327000.00",
            NI="240000.00",
            TA="2600000.00",
            E="1150000.00",
            CIN="1800000.00",
            CA="1000000.00",
            CL="650000.00",
            TR="720000.00",
            INV="340000.00",
            TP="440000.00",
            FD="700000.00",
            CASH="170000.00",
            CFO="300000.00",
            CFI="-140000.00",
            debt_service=("100000.00", "37000.00"),
        ),
    ]
    a = series("GI02", "BETA", years, Balances("2000000.00", "800000.00", "1500000.00"))
    return fixture(
        "GI-02",
        "Esercizio breve nella serie; esercizi di 365 e 366 giorni",
        [
            "2023 (365 giorni) e 2024 (366 giorni): stessa classe 12m, flussi confrontabili",
            "esercizio breve 2025-01-01..2025-06-30 (181 giorni): annualized -> input_warning",
            "period_length_differs su REVENUE ed EBITDA (DELTA, TREND, BRIDGE, VOLMARGIN, DET-03)",
            "DuPont annualizzato (AT con 365 / 181), esercizio successivo 2025-07..2026-06",
            "TREND con T = 2: insufficient_history",
        ],
        a,
        [
            trend("GI02-TREND", a, ["ROE", "REVENUE", "EBITDA_MARGIN", "TOTAL_ASSETS", "DSO"]),
            trend("GI02-TREND-365-366", a[:2], ["REVENUE", "ROE"]),
            decomposition("GI02-DECOMP", a),
            alerts("GI02-ALERTS", a, ILLUSTRATIVE),
        ],
    )


# ------------------------------------------------------------------ GI-03


def gi03() -> dict[str, Any]:
    years = [
        Facts(
            *fy(2021),
            A1="2000000.00",
            A5="30000.00",
            B6="900000.00",
            B7="400000.00",
            B8="60000.00",
            B9="380000.00",
            B14="20000.00",
            DA="70000.00",
            INT="30000.00",
            EBT="170000.00",
            NI="125000.00",
            TA="1500000.00",
            E="600000.00",
            CIN="1100000.00",
            CA="700000.00",
            CL="450000.00",
            TR="400000.00",
            INV="250000.00",
            TP="300000.00",
            FD="500000.00",
            CASH="100000.00",
            CFO="200000.00",
            CFI="-80000.00",
            debt_service=("80000.00", "30000.00"),
            vat="0.22",
            nopat="0.24",
        ),
        Facts(
            *fy(2022),
            A1="2100000.00",
            A5="25000.00",
            B6="950000.00",
            B7="420000.00",
            B8="60000.00",
            B9="395000.00",
            B14="22000.00",
            DA="68000.00",
            INT="28000.00",
            EBT="182000.00",
            NI="133000.00",
            TA="1600000.00",
            E="650000.00",
            CIN="1150000.00",
            CA="720000.00",
            CL="470000.00",
            TR="430000.00",
            INV="260000.00",
            TP="310000.00",
            FD="520000.00",
            CASH="110000.00",
            CFO="220000.00",
            CFI="-90000.00",
            debt_service=("80000.00", "28000.00"),
            vat="0.220",
            nopat="0.24",
        ),
        Facts(
            *fy(2023),
            A1="2200000.00",
            A5="40000.00",
            B6="1000000.00",
            B7="440000.00",
            B8="65000.00",
            B9="410000.00",
            B14="25000.00",
            DA="75000.00",
            INT="27000.00",
            EBT="198000.00",
            NI="145000.00",
            TA="1700000.00",
            E="700000.00",
            CIN="1200000.00",
            CA="760000.00",
            CL="480000.00",
            TR="470000.00",
            INV="270000.00",
            TP="320000.00",
            FD="540000.00",
            CASH="120000.00",
            CFO="230000.00",
            CFI="-100000.00",
            debt_service=("85000.00", "27000.00"),
            vat=None,
            nopat="0.24",
            ebitda_variant="ebitda_core",
        ),
        Facts(
            *fy(2024),
            A1="2300000.00",
            A5="35000.00",
            B6="1050000.00",
            B7="460000.00",
            B8="66000.00",
            B9="430000.00",
            B14="24000.00",
            DA="80000.00",
            INT="25000.00",
            EBT="200000.00",
            NI="150000.00",
            TA="1800000.00",
            E="760000.00",
            CIN="1250000.00",
            CA="800000.00",
            CL="500000.00",
            TR="520000.00",
            INV="280000.00",
            TP="330000.00",
            FD="560000.00",
            CASH="130000.00",
            CFO="240000.00",
            CFI="-110000.00",
            debt_service=("85000.00", "25000.00"),
            vat="0.10",
            nopat="0.27",
            ebitda_variant="ebitda_core",
        ),
    ]
    a = series("GI03", "GAMMA", years, None)
    return fixture(
        "GI-03",
        "Varianti diverse e parametri di metodo diversi",
        [
            "average: closing_only (2021, senza precedente) contro avg_two_point (AR-04)",
            "ebitda: reported (2021-2022) contro core (2023-2024): BRIDGE, VOLMARGIN, "
            "EBITDA_MARGIN, PFN_EBITDA, DSCR storico con chiave ebitda diversa (AR-20)",
            "nopat_tax_rate 0.24 -> 0.27 nel 2024: parameter_differs transitivo su ROIC",
            "vat_rate 0.22 / 0.220 (uguali), nullo nel 2023 (assente, V-09), 0.10 nel 2024: "
            "COE-01 dal lineage di DSO, COE-03 e COE-05",
        ],
        a,
        [
            trend("GI03-TREND", a, ["ROE", "ROIC", "DSCR", "EBITDA", "DSO", "EBITDA_MARGIN"]),
            decomposition("GI03-DECOMP", a),
            alerts("GI03-ALERTS", a, ILLUSTRATIVE),
        ],
    )


# ------------------------------------------------------------------ GI-04


def gi04() -> dict[str, Any]:
    years = [
        Facts(
            *fy(2021),
            A1="800000.00",
            B6="400000.00",
            B7="150000.00",
            B8="30000.00",
            B9="120000.00",
            DA="40000.00",
            INT="20000.00",
            EBT="40000.00",
            NI="28000.00",
            TA="900000.00",
            E="350000.00",
            CIN="700000.00",
            CA="400000.00",
            CL="300000.00",
            TR="200000.00",
            INV="120000.00",
            TP="150000.00",
            FD="300000.00",
            CASH="50000.00",
            CFO="70000.00",
            CFI="-40000.00",
            debt_service=("40000.00", "20000.00"),
        ),
        Facts(
            *fy(2022),
            A1="820000.00",
            B6="420000.00",
            B7="160000.00",
            B8="30000.00",
            B9="130000.00",
            DA="45000.00",
            INT="40000.00",
            EBT="-5000.00",
            NI="-12000.00",
            TA="950000.00",
            E="338000.00",
            CIN="720000.00",
            CA="410000.00",
            CL="320000.00",
            TR="210000.00",
            INV="125000.00",
            TP="155000.00",
            FD="320000.00",
            CASH="45000.00",
            CFO=None,
            CFI=None,
            debt_service=("40000.00", "20000.00"),
        ),
        Facts(
            *fy(2023),
            A1="860000.00",
            B6="430000.00",
            B7="165000.00",
            B8="32000.00",
            B9="135000.00",
            DA="45000.00",
            INT="23000.00",
            EBT="30000.00",
            NI="21000.00",
            TA="980000.00",
            E="359000.00",
            CIN="740000.00",
            CA="420000.00",
            CL="330000.00",
            TR="220000.00",
            INV="130000.00",
            TP="160000.00",
            FD="330000.00",
            CASH="48000.00",
            CFO="60000.00",
            CFI="-45000.00",
            debt_service=("40000.00", "23000.00"),
        ),
        Facts(
            *fy(2024),
            A1="900000.00",
            B6="450000.00",
            B7="170000.00",
            B8="33000.00",
            B9="140000.00",
            DA="47000.00",
            INT="21000.00",
            EBT="39000.00",
            NI="28000.00",
            TA="1000000.00",
            E="387000.00",
            CIN="760000.00",
            CA="440000.00",
            CL="340000.00",
            TR="230000.00",
            INV="135000.00",
            TP="165000.00",
            FD="320000.00",
            CASH="52000.00",
            CFO="75000.00",
            CFI="-50000.00",
            debt_service=("40000.00", "21000.00"),
        ),
    ]
    a = series(
        "GI04",
        "DELTA",
        years,
        Balances("880000.00", "330000.00", "690000.00"),
        overrides={
            0: {"blocked": True},
            1: {"no_prior": True, "prior_snapshot": None, "snapshot_suffix": "-v2"},
            2: {"prior_snapshot": "FORGE-TEST-GI04-SNAP-DELTA-2022-v1"},
        },
    )
    return fixture(
        "GI-04",
        "Analisi bloccata nella serie e versioni del precedente",
        [
            "a_2021 bloccata (t = 0): insufficient_history prevale nelle regole non iterative; "
            "LIV/FAT 2021 analysis_blocked; DET-01 2021 analysis_blocked (V-04)",
            "a_2022 senza precedente (prior_snapshot_id NULL, closing_only): nessun avviso",
            "a_2023 con prior_snapshot_id diverso dal current_snapshot_id di a_2022: "
            "prior_snapshot_differs",
            "TREND T = 4 bloccato (analysis_blocked) e T = 3 con avvisi",
        ],
        a,
        [
            trend("GI04-TREND", a, ["CURRENT_RATIO", "REVENUE", "ROE", "EBITDA_MARGIN"]),
            trend("GI04-TREND-3Y", a[1:], ["CURRENT_RATIO", "REVENUE", "ROE", "EBITDA_MARGIN"]),
            decomposition("GI04-DECOMP", a),
            alerts("GI04-ALERTS", a, ILLUSTRATIVE),
        ],
    )


# ------------------------------------------------------------------ GI-05


def gi05() -> dict[str, Any]:
    years = [
        Facts(
            *fy(2022),
            A1="500000.00",
            B6="200000.00",
            B7="100000.00",
            B8="20000.00",
            B9="110000.00",
            DA="20000.00",
            INT="5000.00",
            EBT="45000.00",
            NI="32000.00",
            TA="400000.00",
            E="150000.00",
            CA="250000.00",
            CL="180000.00",
            INV="60000.00",
            CASH="30000.00",
            CIN=None,
            TR=None,
            TP=None,
            FD=None,
            CFO=None,
            CFI="-15000.00",
            debt_service=None,
        ),
        Facts(
            *fy(2023),
            A1="520000.00",
            B6="210000.00",
            B7="105000.00",
            B8="20000.00",
            B9="112000.00",
            DA="21000.00",
            INT="0.00",
            EBT="52000.00",
            NI="37000.00",
            TA="420000.00",
            E="170000.00",
            CA="260000.00",
            CL="185000.00",
            INV="62000.00",
            CASH="32000.00",
            CIN=None,
            TR=None,
            TP="70000.00",
            FD=None,
            CFO=None,
            CFI="-16000.00",
            dscr_variant="dscr_forward_12m_budget",
        ),
        Facts(
            *fy(2024),
            A1="300000.00",
            B9="240000.00",
            DA="15000.00",
            INT="4000.00",
            EBT="41000.00",
            NI="30000.00",
            TA="430000.00",
            E="185000.00",
            CA="270000.00",
            CL="190000.00",
            INV="0.00",
            CASH="35000.00",
            CIN=None,
            TR=None,
            TP="40000.00",
            FD=None,
            CFO=None,
            CFI="-10000.00",
            debt_service=("20000.00", "4000.00"),
        ),
    ]
    a = series("GI05", "EPSILON", years, None)
    return fixture(
        "GI-05",
        "Schema abbreviato: indicatori del motore non calcolabili",
        [
            "debiti aggregati: CIN, FIN_DEBT, PFN, TRADE_RECEIVABLES, ROI, ROIC, DSO, "
            "PFN_EBITDA non calcolabili (missing_input) e propagati",
            "CF_OPERATING: requires_prior_period (2022), missing_input (2023-2024)",
            "DSCR: missing_parameter (2022), dscr_forward_12m_budget requires_forecast_module "
            "(2023), missing_input (2024)",
            "ICR con oneri finanziari nulli (2023): zero_denominator",
            "DPO con acquisti nulli (2024): messaggio del motore «gli acquisti»; DIO nullo",
        ],
        a,
        [
            trend("GI05-TREND", a, ["ROE", "DSCR", "ICR", "DPO", "CF_OPERATING", "REVENUE"]),
            decomposition("GI05-DECOMP", a),
            alerts("GI05-ALERTS", a, ILLUSTRATIVE),
        ],
    )


# ------------------------------------------------------------------ GI-06


def gi06() -> dict[str, Any]:
    rep = [
        Facts(
            *fy(2022),
            A1="1500000.00",
            A5="10000.00",
            B6="700000.00",
            B7="300000.00",
            B8="40000.00",
            B9="300000.00",
            B14="20000.00",
            DA="50000.00",
            INT="30000.00",
            EBT="70000.00",
            NI="50000.00",
            TA="1050000.00",
            E="450000.00",
            CIN="820000.00",
            CA="500000.00",
            CL="350000.00",
            TR="300000.00",
            INV="150000.00",
            TP="200000.00",
            FD="400000.00",
            CASH="60000.00",
            CFO="120000.00",
            CFI="-60000.00",
            debt_service=("50000.00", "30000.00"),
        ),
        Facts(
            *fy(2023),
            A1="1300000.00",
            A5="8000.00",
            B6="700000.00",
            B7="290000.00",
            B8="40000.00",
            B9="300000.00",
            B11="10000.00",
            B14="18000.00",
            DA="50000.00",
            INT="35000.00",
            EBT="-135000.00",
            NI="-140000.00",
            TA="1000000.00",
            E="310000.00",
            CIN="800000.00",
            CA="450000.00",
            CL="360000.00",
            TR="280000.00",
            INV="140000.00",
            TP="210000.00",
            FD="450000.00",
            CASH="40000.00",
            CFO="-30000.00",
            CFI="-20000.00",
            debt_service=("50000.00", "35000.00"),
        ),
        Facts(
            *fy(2024),
            A1="1400000.00",
            A5="8000.00",
            B6="720000.00",
            B7="295000.00",
            B8="40000.00",
            B9="290000.00",
            B11="-5000.00",
            B14="18000.00",
            DA="20000.00",
            INT="30000.00",
            EBT="0.00",
            NI="-8000.00",
            TA="1020000.00",
            E="302000.00",
            CIN="810000.00",
            CA="460000.00",
            CL="365000.00",
            TR="290000.00",
            INV="145000.00",
            TP="215000.00",
            FD="470000.00",
            CASH="45000.00",
            CFO="40000.00",
            CFI="-25000.00",
            debt_service=("50000.00", "30000.00"),
        ),
    ]
    core = [
        Facts(
            *fy(2023),
            A1="900000.00",
            A5="15000.00",
            B6="400000.00",
            B7="200000.00",
            B8="25000.00",
            B9="180000.00",
            B14="10000.00",
            DA="40000.00",
            INT="15000.00",
            EBT="45000.00",
            NI="33000.00",
            TA="520000.00",
            E="210000.00",
            CIN="410000.00",
            CA="260000.00",
            CL="170000.00",
            TR="180000.00",
            INV="80000.00",
            TP="100000.00",
            FD="200000.00",
            CASH="30000.00",
            CFO="70000.00",
            CFI="-30000.00",
            debt_service=("30000.00", "15000.00"),
            ebitda_variant="ebitda_core",
        ),
        Facts(
            *fy(2024),
            A1="850000.00",
            A5="5000.00",
            B6="390000.00",
            B7="210000.00",
            B8="25000.00",
            B9="190000.00",
            B11="5000.00",
            B14="12000.00",
            DA="23000.00",
            INT="16000.00",
            EBT="-16000.00",
            NI="-18000.00",
            TA="510000.00",
            E="192000.00",
            CIN="405000.00",
            CA="250000.00",
            CL="175000.00",
            TR="175000.00",
            INV="78000.00",
            TP="98000.00",
            FD="210000.00",
            CASH="25000.00",
            CFO="20000.00",
            CFI="-25000.00",
            debt_service=("30000.00", "16000.00"),
            ebitda_variant="ebitda_core",
        ),
    ]
    adj = [
        Facts(
            *fy(2023),
            A1="1200000.00",
            B6="550000.00",
            B7="250000.00",
            B8="30000.00",
            B9="240000.00",
            B14="15000.00",
            DA="35000.00",
            INT="20000.00",
            EBT="60000.00",
            NI="43000.00",
            TA="820000.00",
            E="320000.00",
            CIN="610000.00",
            CA="380000.00",
            CL="260000.00",
            TR="250000.00",
            INV="120000.00",
            TP="150000.00",
            FD="300000.00",
            CASH="40000.00",
            CFO="90000.00",
            CFI="-40000.00",
            debt_service=("40000.00", "20000.00"),
            ebitda_variant="ebitda_adjusted",
            adjustments=("15000.00", "-5000.00"),
        ),
        Facts(
            *fy(2024),
            A1="1250000.00",
            B6="570000.00",
            B7="255000.00",
            B8="30000.00",
            B9="250000.00",
            B11="-3000.00",
            B14="16000.00",
            DA="37000.00",
            INT="19000.00",
            EBT="76000.00",
            NI="55000.00",
            TA="850000.00",
            E="345000.00",
            CIN="620000.00",
            CA="390000.00",
            CL="265000.00",
            TR="260000.00",
            INV="125000.00",
            TP="155000.00",
            FD="290000.00",
            CASH="45000.00",
            CFO="100000.00",
            CFI="-45000.00",
            debt_service=("40000.00", "19000.00"),
            ebitda_variant="ebitda_adjusted",
            adjustments=("20000.00",),
        ),
    ]
    r = series("GI06", "ZETA-R", rep, Balances("1000000.00", "400000.00", "800000.00"))
    c = series("GI06", "ZETA-C", core, Balances("500000.00", "200000.00", "400000.00"))
    j = series("GI06", "ZETA-A", adj, Balances("800000.00", "300000.00", "600000.00"))
    return fixture(
        "GI-06",
        "Segni negativi, denominatori nulli, ponti dell'EBITDA nelle tre varianti",
        [
            "ZETA-R 2023: EBT ed EBIT negativi -> sign_not_interpretable (DuPont 5, Shapley)",
            "ZETA-R 2024: EBT = 0 -> zero_denominator su DUPONT5 e SHAPLEY.DUPONT5",
            "ZETA-C 2024: EBIT = 0 -> zero_denominator (EBIT), ROA = 0",
            "BRIDGE reported, core, adjusted (ADJUSTMENTS), CE.B.8 invariata -> -0.00 "
            "canonicalizzato",
            "DELTA_REL:EBIT con base negativa (non_positive_base); PFN_EBITDA con "
            "negative_denominator",
        ],
        r + c + j,
        [
            decomposition("GI06-DECOMP-R", r),
            decomposition("GI06-DECOMP-C", c),
            decomposition("GI06-DECOMP-A", j),
            trend("GI06-TREND-R", r, ["EBIT", "PFN_EBITDA", "NET_INCOME"]),
        ],
    )


# ------------------------------------------------------------------ GI-07


def gi07() -> dict[str, Any]:
    s, e = fy(2024)

    def mk(entity: str, f: Facts, prior: Balances, **kw: Any) -> dict[str, Any]:
        return series("GI07", entity, [f], prior, overrides={0: kw} if kw else None)[0]

    alfa = mk(
        "ALFA",
        Facts(
            s,
            e,
            A1="1000000.00",
            B6="450000.00",
            B7="250000.00",
            B8="40000.00",
            B9="140000.00",
            DA="50000.00",
            INT="15000.00",
            EBT="55000.00",
            NI="40000.00",
            TA="900000.00",
            E="420000.00",
            CIN="620000.00",
            CA="360000.00",
            CL="300000.00",
            TR="250000.00",
            INV="100000.00",
            TP="150000.00",
            FD="300000.00",
            CASH="50000.00",
            CFO="90000.00",
            CFI="-40000.00",
            debt_service=("30000.00", "15000.00"),
            vat="0.10",
        ),
        Balances("860000.00", "380000.00", "600000.00"),
    )
    beta = mk(
        "BETA",
        Facts(
            s,
            e,
            A1="2000000.00",
            B6="900000.00",
            B7="500000.00",
            B8="80000.00",
            B9="270000.00",
            DA="100000.00",
            INT="30000.00",
            EBT="120000.00",
            NI="90000.00",
            TA="1400000.00",
            E="520000.00",
            CIN="1050000.00",
            CA="450000.00",
            CL="300000.00",
            TR="500000.00",
            INV="200000.00",
            TP="300000.00",
            FD="600000.00",
            CASH="80000.00",
            CFO="180000.00",
            CFI="-80000.00",
            debt_service=("60000.00", "30000.00"),
        ),
        Balances("1300000.00", "480000.00", "1000000.00"),
    )
    gamma = mk(
        "GAMMA",
        Facts(
            s,
            e,
            A1="500000.00",
            B6="250000.00",
            B7="160000.00",
            B8="30000.00",
            B9="90000.00",
            DA="10000.00",
            INT="5000.00",
            EBT="14000.00",
            NI="10000.00",
            TA="400000.00",
            E="210000.00",
            CIN="310000.00",
            CA="160000.00",
            CL="200000.00",
            TR="120000.00",
            INV="50000.00",
            TP="90000.00",
            FD="150000.00",
            CASH="20000.00",
            CFO="5000.00",
            CFI="-10000.00",
            debt_service=("10000.00", "5000.00"),
        ),
        Balances("380000.00", "190000.00", "300000.00"),
    )
    delta = mk(
        "DELTA",
        Facts(
            "2023-07-01",
            "2024-06-30",
            A1="800000.00",
            B6="380000.00",
            B7="200000.00",
            B8="30000.00",
            B9="150000.00",
            DA="20000.00",
            INT="25000.00",
            EBT="-5000.00",
            NI="-10000.00",
            TA="500000.00",
            E="-40000.00",
            CIN="340000.00",
            CA="220000.00",
            CL="200000.00",
            TR="200000.00",
            INV="80000.00",
            TP="120000.00",
            FD="450000.00",
            CASH="10000.00",
            CFO="15000.00",
            CFI="-10000.00",
            debt_service=("20000.00", "25000.00"),
        ),
        Balances("520000.00", "-60000.00", "350000.00"),
    )
    epsilon = mk(
        "EPSILON",
        Facts(
            s,
            e,
            A1="1500000.00",
            B6="700000.00",
            B7="350000.00",
            B8="50000.00",
            B9="200000.00",
            DA="80000.00",
            INT="20000.00",
            EBT="100000.00",
            NI="60000.00",
            TA="1000000.00",
            E="310000.00",
            CIN="720000.00",
            CA="400000.00",
            CL="200000.00",
            TR="350000.00",
            INV="150000.00",
            TP="220000.00",
            FD="450000.00",
            CASH="60000.00",
            CFO="150000.00",
            CFI="-60000.00",
            debt_service=("40000.00", "20000.00"),
            ebitda_variant="ebitda_core",
        ),
        Balances("950000.00", "290000.00", "700000.00"),
    )
    zeta_facts = Facts(
        s,
        e,
        A1="900000.00",
        B6="400000.00",
        B7="250000.00",
        B8="40000.00",
        B9="120000.00",
        DA="40000.00",
        INT="10000.00",
        EBT="40000.00",
        NI="30000.00",
        TA="700000.00",
        E="300000.00",
        CIN="500000.00",
        CA="300000.00",
        CL="250000.00",
        TR="200000.00",
        INV="90000.00",
        TP="120000.00",
        FD="250000.00",
        CASH="40000.00",
        CFO="60000.00",
        CFI="-30000.00",
        debt_service=("20000.00", "10000.00"),
    )
    zeta = mk("ZETA", zeta_facts, Balances("680000.00", "280000.00", "480000.00"), blocked=True)
    group = [alfa, beta, gamma, delta, epsilon]
    metrics = ["ROE", "CURRENT_RATIO", "REVENUE", "EBITDA", "PFN_EBITDA", "DSO"]

    def cmp(
        rid: str, members: list[dict[str, Any]], ref: dict[str, Any], ms: list[str]
    ) -> dict[str, Any]:
        return {
            "request_id": rid,
            "kind": "entity_comparison",
            "analysis_ids": ids(members),
            "metrics": ms,
            "reference_entity_id": ref["entity_id"],
        }

    return fixture(
        "GI-07",
        "Gruppo di confronto di 5 entity",
        [
            "ROE: Delta not_computable (escluso, members_excluded), mediana pari (m = 4) "
            "= 0.14 come E-08 con Epsilon",
            "CURRENT_RATIO: mediana dispari (m = 5)",
            "REVENUE: Delta chiude il 30/06/2024 -> period_differs (DIFF_REF, MEDIAN)",
            "EBITDA: Epsilon ebitda_core -> variant_mismatch su DIFF_REF e MEDIAN",
            "PFN_EBITDA: Gamma negative_denominator -> input_not_interpretable, escluso",
            "DSO: vat_rate di Alfa diverso -> parameter_differs",
            "riferimento not_computable (Delta, richiesta C2), membro bloccato (C3), "
            "riferimento bloccato (C4, AR-24)",
        ],
        [*group, zeta],
        [
            cmp("GI07-C1", group, beta, metrics),
            cmp("GI07-C2", group, delta, ["ROE", "REVENUE"]),
            cmp("GI07-C3", [alfa, beta, zeta], beta, ["ROE", "CURRENT_RATIO"]),
            cmp("GI07-C4", [zeta, alfa, beta], zeta, ["ROE"]),
        ],
    )


# ------------------------------------------------------------------ GI-08

_CLIENT_SOURCE = "Delibera interna FORGE-TEST del 2026"
_SECTOR_SOURCE = "Riferimento di settore dichiarato da FORGE-TEST"
_JUDGEMENT_SOURCE = "Indicazione del revisore dello studio FORGE-TEST"


def _p(value: str, kind: str = "client_policy") -> dict[str, Any]:
    source = {
        "client_policy": _CLIENT_SOURCE,
        "sector_reference": _SECTOR_SOURCE,
        "professional_judgement": _JUDGEMENT_SOURCE,
    }[kind]
    return {"value": value, "provenance": {"kind": kind, "source": source}}


def gi08_policy() -> dict[str, Any]:
    def rule(severity: str, **params: dict[str, Any]) -> dict[str, Any]:
        return {"enabled": True, "severity": severity, "parameters": params}

    off: dict[str, Any] = {"enabled": False}
    return {
        "id": "FORGE-TEST-GI08-POLICY-THETA",
        "name": "Policy FORGE-TEST Theta",
        "version": 2,
        "entity_id": "FORGE-TEST-GI08-THETA",
        "rule_set": "rs-1.0.0",
        "sector_label": None,
        "rules": {
            "LIV-01": rule("significant", min=_p("1.20")),
            "LIV-02": rule("attention", min=_p("0.10", "sector_reference")),
            "LIV-03": rule("attention", min=_p("1.50", "professional_judgement")),
            "LIV-04": rule("attention", min=_p("1.10")),
            "LIV-05": rule("significant", max=_p("4.00")),
            "LIV-06": rule("info", min_months=_p("6")),
            "FAT-01": rule("significant"),
            "FAT-02": rule("attention"),
            "FAT-03": rule("info"),
            "FAT-04": off,
            "DET-01": rule("attention", k=_p("2")),
            "DET-02": {
                "enabled": True,
                "severity": "attention",
                "subjects": [
                    {"metric": "PFN_EBITDA", "parameters": {"k": _p("2")}},
                    {"metric": "CURRENT_RATIO", "parameters": {"k": _p("2", "sector_reference")}},
                ],
            },
            "DET-03": {
                "enabled": True,
                "severity": "attention",
                "subjects": [
                    {"metric": "PFN", "parameters": {"p": _p("0.20")}},
                    {"metric": "FIN_DEBT", "parameters": {"p": _p("0.25")}},
                    {
                        "metric": "REVENUE",
                        "parameters": {"p": _p("0.20", "professional_judgement")},
                    },
                ],
            },
            "DET-04": rule("info", p=_p("0.03")),
            "COE-01": rule("info", p=_p("0.15")),
            "COE-02": off,
            "COE-03": rule("info", n=_p("20")),
            "COE-04": rule("info", n=_p("30")),
            "COE-05": off,
        },
    }


def gi08() -> dict[str, Any]:
    years = [
        Facts(
            *fy(2022),
            A1="1250000.00",
            B6="365000.00",
            B7="500000.00",
            B8="50000.00",
            B9="147500.00",
            DA="37510.00",
            INT="100000.00",
            EBT="49990.00",
            NI="35000.00",
            TA="1000000.00",
            E="150000.00",
            CIN="700000.00",
            CA="99990.00",
            CL="100000.00",
            TR="200000.00",
            INV="73000.00",
            TP="120000.00",
            FD="500000.00",
            CASH="100000.00",
            CFO="100000.00",
            CFI="-50000.00",
            debt_service=("40000.00", "10000.00"),
        ),
        Facts(
            *fy(2023),
            A1="1000000.00",
            B6="365000.00",
            B7="380000.00",
            B8="40000.00",
            B9="95000.00",
            DA="0.00",
            INT="80000.00",
            EBT="40000.00",
            NI="28000.00",
            TA="1000000.00",
            E="100000.00",
            CIN="720000.00",
            CA="200000.00",
            CL="200000.00",
            TR="190000.00",
            INV="103000.00",
            TP="110000.00",
            FD="650000.00",
            CASH="170000.00",
            CFO="60000.00",
            CFI="-40000.00",
            debt_service=("30000.00", "10000.00"),
        ),
        Facts(
            *fy(2024),
            A1="900000.00",
            B6="365000.00",
            B7="400000.00",
            B8="45000.00",
            B9="140000.00",
            DA="50000.00",
            INT="100000.00",
            EBT="-200000.00",
            NI="-210000.00",
            TA="900000.00",
            E="-110000.00",
            CIN="700000.00",
            CA="180000.00",
            CL="190000.00",
            TR="170000.00",
            INV="90000.00",
            TP="100000.00",
            FD="600000.00",
            CASH="80000.00",
            CFO="-40000.00",
            CFI="-30000.00",
            debt_service=("30000.00", "10000.00"),
        ),
    ]
    a = series("GI08", "THETA", years, Balances("900000.00", "140000.00", "680000.00"))
    policy = gi08_policy()
    return fixture(
        "GI-08",
        "Soglie esatte, disambiguazione, policy del cliente, regole disattivate",
        [
            "2023 sulle soglie: CURRENT_RATIO = 1, EQUITY_RATIO = 0.10, ICR = 1.5, "
            "PFN_EBITDA = 4, calo EBITDA margin = 0.03, DIO +30 giorni, REVENUE -20%, "
            "PFN +20%, GAP di COE-01 = 0.15 (policy del cliente): l'uguaglianza non scatta",
            "2022: CURRENT_RATIO 0.9999 e ICR 1.4999 -> disambiguazione della presentazione",
            "policy del cliente (versione 2) con FAT-04, COE-02, COE-05 disattivate "
            "(disabled_rules) e tre provenienze; policy illustrativa sugli stessi dati",
            "PFN_EBITDA 2024 negative_denominator: LIV-05, DELTA, TREND, DET-02 non valutabili",
            "DET-03 su PFN e FIN_DEBT (lower_is_favourable)",
        ],
        a,
        [
            alerts("GI08-ALERTS-ILLUSTRATIVE", a, ILLUSTRATIVE),
            alerts("GI08-ALERTS-CLIENT", a, {"id": policy["id"], "version": policy["version"]}),
            trend(
                "GI08-TREND", a, ["PFN_EBITDA", "CURRENT_RATIO", "PFN", "FIN_DEBT", "EBITDA_MARGIN"]
            ),
        ],
        [policy],
    )


BUILDERS: dict[str, Callable[[], dict[str, Any]]] = {
    "GI-01": gi01,
    "GI-02": gi02,
    "GI-03": gi03,
    "GI-04": gi04,
    "GI-05": gi05,
    "GI-06": gi06,
    "GI-07": gi07,
    "GI-08": gi08,
}


def render(data: Mapping[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any fixture is stale")
    args = parser.parse_args(argv)
    stale = []
    for name, build in BUILDERS.items():
        path = FIXTURE_DIR / f"{name}.json"
        rendered = render(build())
        original = path.read_text(encoding="utf-8") if path.exists() else ""
        if original != rendered:
            stale.append(name)
            if not args.check:
                path.write_text(rendered, encoding="utf-8")
    if args.check and stale:
        print(f"stale fixtures: {', '.join(stale)}", file=sys.stderr)
        return 1
    print(
        f"{len(BUILDERS)} fixtures {'checked' if args.check else 'written'}; "
        f"changed: {', '.join(stale) or 'none'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
