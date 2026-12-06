"""Entry point, registry, digest, lineage, determinism and engine invariants."""

from __future__ import annotations

import decimal
import hashlib
import json
from dataclasses import replace
from decimal import Decimal

import pytest

from forge.finance.engine import FORMULA_SET, analysis
from forge.finance.engine._calc import Context, InvariantViolation, evaluate
from forge.finance.engine.aggregates import check_cin_identity
from forge.finance.engine.cashflow import check_cash_reconciliation
from forge.finance.engine.model import AnalysisParameters, Status, Unit
from forge.finance.engine.registry import FORMULA_SET_DIGEST, REGISTRY, canonical_json
from forge.finance.engine.resolve import Resolver

from .builders import Y2024, current_stmt, current_values, prior_stmt, prior_values, run, stmt

SPEC_IDS = """
REVENUE PRODUCTION_VALUE_OPERATING EXTERNAL_COSTS VALUE_ADDED EBITDA EBIT INTEREST_EXPENSE
PRE_TAX_INCOME NET_INCOME D_AND_A NOPAT
TOTAL_ASSETS LIQ_IMMEDIATE LIQ_DEFERRED INVENTORIES CURRENT_ASSETS NET_FIXED_ASSETS
CURRENT_LIABILITIES NONCURRENT_LIABILITIES EQUITY CCN
CASH CURRENT_FIN_ASSETS FIN_DEBT PFN QUASI_EQUITY TRADE_RECEIVABLES TRADE_PAYABLES
OPERATING_PAYABLES CCNO CIN
CF_OPERATING CF_INVESTING CF_FINANCING CF_NET_CHANGE CF_CASH_RECONCILIATION_DIFF
ROE ROI ROA ROIC ROS EBITDA_MARGIN EBIT_MARGIN NET_MARGIN ASSET_TURNOVER CASH_CONVERSION
CURRENT_RATIO QUICK_RATIO CASH_RATIO DSO DPO DIO CASH_CONVERSION_CYCLE CASH_RUNWAY
LEVERAGE DEBT_EQUITY DEBT_ASSETS EQUITY_RATIO PFN_EBITDA PFN_EQUITY ICR EBITDA_INTEREST_COVER
FIXED_ASSET_COVERAGE DSCR
WORKING_CAPITAL_TURNOVER VALUE_ADDED_PER_PERSONNEL_COST
COST_OF_EQUITY WACC ROIC_WACC_SPREAD EVA FCFF FCFE
""".split()  # noqa: SIM905 - copy of the spec §10 block (re-wrapped)

ALLOWED_VARIANT_KEYS = {
    "pfn",
    "ebitda",
    "average",
    "dscr",
    "c3",
    "wacc_weights",
    "cost_of_equity",
    "runway",
}


def test_registry_matches_spec_ids() -> None:
    assert len(SPEC_IDS) == 72
    assert list(REGISTRY) == SPEC_IDS
    for metric_id, d in REGISTRY.items():
        assert d.metric_id == metric_id
        assert d.introduced_in == FORMULA_SET == "fs-1.1.0"
        for text in (d.name_it, d.category, d.formula, d.definition_it, d.explanation_it):
            assert text.strip()
        assert d.validity.strip()
        assert set(d.variant_keys) <= ALLOWED_VARIANT_KEYS


@pytest.mark.parametrize(
    ("metric_id", "unit"),
    [
        ("REVENUE", Unit.EUR),
        ("CIN", Unit.EUR),
        ("QUASI_EQUITY", Unit.EUR),
        ("ROE", Unit.RATIO),
        ("ASSET_TURNOVER", Unit.MULTIPLE),
        ("DSO", Unit.DAYS),
        ("CASH_RUNWAY", Unit.MONTHS),
        ("DEBT_ASSETS", Unit.RATIO),
        ("EVA", Unit.EUR),
        ("WACC", Unit.RATIO),
    ],
)
def test_registry_units(metric_id: str, unit: Unit) -> None:
    assert REGISTRY[metric_id].unit is unit


def test_registry_texts_of_fs_1_1_0() -> None:
    assert REGISTRY["ASSET_TURNOVER"].name_it == "Rotazione del capitale investito netto"
    assert REGISTRY["QUASI_EQUITY"].variant_keys == ("pfn",)
    assert "SP.P.D.3" not in REGISTRY["CIN"].formula
    assert REGISTRY["PFN_EBITDA"].formula == "PFN / EBITDA_ann"
    assert "fs-1.0.0" not in canonical_json().decode("utf-8")


def test_digest_is_sha256_of_canonical_json() -> None:
    payload = {k: d.as_dict() for k, d in REGISTRY.items()}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert canonical_json() == raw.encode("utf-8")
    assert hashlib.sha256(raw.encode("utf-8")).hexdigest() == FORMULA_SET_DIGEST
    assert len(FORMULA_SET_DIGEST) == 64
    changed = dict(payload)
    changed["ROE"] = {**payload["ROE"], "formula": "NET_INCOME / EQUITY"}
    other = json.dumps(changed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert hashlib.sha256(other.encode("utf-8")).hexdigest() != FORMULA_SET_DIGEST


@pytest.mark.parametrize("with_prior", [False, True])
def test_every_id_always_present(with_prior: bool) -> None:
    a = run(current_stmt(), prior_stmt() if with_prior else None)
    assert list(a.results) == list(REGISTRY)
    assert a.formula_set == FORMULA_SET
    assert a.formula_set_digest == FORMULA_SET_DIGEST
    for metric_id, r in a.results.items():
        assert r.metric_id == metric_id
        assert r.unit is REGISTRY[metric_id].unit
        assert set(r.variants) == set(REGISTRY[metric_id].variant_keys)
        if r.status is Status.NOT_COMPUTABLE:
            assert r.value is None
            assert r.reasons
        else:
            assert isinstance(r.value, Decimal)
            assert r.inputs or metric_id == "CURRENT_FIN_ASSETS"


def test_lineage_inputs_present() -> None:
    a = run(current_stmt(), prior_stmt(), vat_rate=Decimal("0.22"))
    refs = {(i.ref, i.period) for i in a.results["DSO"].inputs}
    assert refs == {
        ("TRADE_RECEIVABLES", "current"),
        ("REVENUE", "current"),
        ("param:vat_rate", "current"),
        ("param:period_days", "current"),
    }
    refs = {(i.ref, i.period) for i in a.results["CF_CASH_RECONCILIATION_DIFF"].inputs}
    assert refs == {("CF_NET_CHANGE", "current"), ("SP.C.IV", "current"), ("SP.C.IV", "prior")}
    for r in a.results.values():
        assert len({(i.ref, i.period) for i in r.inputs}) == len(r.inputs)  # no duplicates


def test_deterministic_and_inputs_untouched() -> None:
    cur, pri = current_stmt(), prior_stmt()
    snapshot = dict(cur.values)
    params = AnalysisParameters(vat_rate=Decimal("0.22"), nopat_tax_rate=Decimal("0.24"))
    first = analysis.analyze(cur, pri, params)
    second = analysis.analyze(cur, pri, params)
    assert first == second
    assert dict(cur.values) == snapshot


def test_caller_decimal_context_is_isolated() -> None:
    current = current_stmt()  # built outside: the contract types validate in the caller context
    with decimal.localcontext() as ctx:
        ctx.prec = 5
        ctx.rounding = decimal.ROUND_DOWN
        a = run(current)
        assert decimal.getcontext().prec == 5
    roe = a.results["ROE"].value
    assert roe == Decimal(120_000) / Decimal(360_000)  # full 28-digit precision
    assert len(roe.as_tuple().digits) == 28


def test_negative_zero_is_canonicalised() -> None:
    a = run(current_stmt(**{"CE.B.7": 402_000}), nopat_tax_rate=Decimal(1))
    assert a.results["NOPAT"].value == 0
    assert not a.results["NOPAT"].value.is_signed()


def test_cin_identity_violation_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(analysis.FORMULAS, "CIN", lambda c: Decimal(1))
    with pytest.raises(InvariantViolation):
        run()


def test_cash_reconciliation_violation_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(analysis.FORMULAS, "CF_CASH_RECONCILIATION_DIFF", lambda c: Decimal(5))
    with pytest.raises(InvariantViolation):
        run(current_stmt(), prior_stmt())


def _context(current, prior=None) -> Context:
    resolvers = {"current": Resolver(current)}
    if prior is not None:
        resolvers["prior"] = Resolver(prior)
    ctx = Context(AnalysisParameters(), resolvers)
    for metric_id, formula in analysis.FORMULAS.items():
        if prior is not None and metric_id in analysis.PER_PERIOD:
            ctx.results["prior"][metric_id] = evaluate(ctx, metric_id, "prior", formula)
        ctx.results["current"][metric_id] = evaluate(ctx, metric_id, "current", formula)
    return ctx


@pytest.mark.parametrize("source", ["xbrl", "pdf"])
def test_identities_are_exact_for_every_source(source: str) -> None:
    values = current_values()
    values["SP.D"] += 1
    # bypassing validation: an unbalanced statement must never pass, whatever its source
    with pytest.raises(InvariantViolation, match="CIN identity"):
        check_cin_identity(_context(stmt(values, source=source)), "current")
    ctx = _context(stmt(values, source=source), stmt(prior_values(), period=Y2024))
    with pytest.raises(InvariantViolation, match="cash reconciliation"):
        check_cash_reconciliation(ctx)


def test_identity_checks_skip_not_computable_values() -> None:
    ctx = _context(stmt({"SP.TOT_ATTIVO": 1, "SP.TOT_PASSIVO": 1}, complete=False))
    check_cin_identity(ctx, "current")
    ctx = _context(current_stmt())
    check_cash_reconciliation(ctx)  # no prior: the difference is not computable


def test_pdf_rounding_gap_is_blocking() -> None:
    values = current_values()
    values["SP.D"] += 1
    a = run(stmt(values, source="pdf"), stmt(prior_values(), period=Y2024, source="pdf"))
    assert a.validation.blocking
    assert {r.status for r in a.results.values()} == {Status.NOT_COMPUTABLE}


def test_parameters_are_reported_per_variant() -> None:
    params = AnalysisParameters()
    a = analysis.analyze(current_stmt(), None, replace(params, c3_readily_liquid=True))
    assert a.results["PFN"].variants["c3"] == "c3_readily_liquid"
