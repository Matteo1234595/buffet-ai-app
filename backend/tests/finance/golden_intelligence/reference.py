"""Independent reference implementation of rule set ``rs-1.0.0`` in exact ``Fraction`` arithmetic.

Written **only** from ``docs/RULES_rs-1.0.0.md`` (spec v1.2) and ``docs/FORMULAS_fs-1.1.0.md``
(CLAUDE.md section 3, RULES section 16.5). It never imports nor reads the package
``forge.finance.intelligence``: it reads frozen fixtures (RULES section 16.4) and nothing else.

Covered: comparability (section 5), deltas (6), trend (7), entity comparison (8), DuPont,
ROI, EBITDA bridges (9), Shapley (10), reading directions (11), illustrative and tenant
policies (12), the 19 rules (13), messages (14, appendix B), reasons, ``ref`` arrays and
their normative order (4).

Arithmetic is exact: every engine value is read as ``Fraction(text)``; nothing is rounded
except the presentation of numbers inside ``message_it`` (section 14.3), where rounding is
ROUND_HALF_EVEN on the exact value. Where the package works in ``Decimal`` at precision 28
the two may differ by far less than the 1e-9 tolerance of section 16.5; the guards below
(``_guard_*``) make the reference refuse datasets whose outcome or text could depend on
that difference (section 16.5, AR-15).

Readings of ambiguous passages are marked ``[AMB-xx]`` and listed in ``README.md``.
"""

# ruff: noqa: PLR0911, PLR0912, PLR0917

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

RULE_SET = "rs-1.0.0"
FORMULA_SET = "fs-1.1.0"
ILLUSTRATIVE_KEY = "forge-illustrative@rs-1.0.0"

OK = "ok"
WARNING = "warning"
NOT_COMPUTABLE = "not_computable"
TRIGGERED = "triggered"
NOT_TRIGGERED = "not_triggered"
NOT_EVALUABLE = "not_evaluable"

# Guards (section 16.5): a value closer than this to a threshold or to a rounding midpoint,
# without being exactly on it, is refused because Decimal and Fraction could disagree.
_GUARD = Fraction(1, 10**12)


class SpecError(Exception):
    """The input violates a contract of the spec (the package would raise or reject)."""


class RequestError(SpecError):
    """A 422/404 request error of section 5.6; ``code`` is the RFC 9457 type suffix."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InvariantViolation(SpecError):  # noqa: N818 - name fixed by the spec (section 2.8)
    """Identity or lineage contract broken (sections 2.8, 3.4, 9)."""


# ======================================================================================
# Normative tables
# ======================================================================================

# Section 5.2
FLOW: frozenset[str] = frozenset(
    [
        "REVENUE",
        "PRODUCTION_VALUE_OPERATING",
        "EXTERNAL_COSTS",
        "VALUE_ADDED",
        "EBITDA",
        "EBIT",
        "INTEREST_EXPENSE",
        "PRE_TAX_INCOME",
        "NET_INCOME",
        "D_AND_A",
        "NOPAT",
        "CF_OPERATING",
        "CF_INVESTING",
        "CF_FINANCING",
        "CF_NET_CHANGE",
        "CF_CASH_RECONCILIATION_DIFF",
        "FCFF",
        "FCFE",
    ]
)

# Section 11
HIGHER_IS_FAVOURABLE: frozenset[str] = frozenset(
    [
        "ROE",
        "ROI",
        "ROA",
        "ROIC",
        "ROS",
        "EBITDA_MARGIN",
        "EBIT_MARGIN",
        "NET_MARGIN",
        "CURRENT_RATIO",
        "QUICK_RATIO",
        "CASH_RATIO",
        "EQUITY_RATIO",
        "ICR",
        "EBITDA_INTEREST_COVER",
        "DSCR",
        "CASH_RUNWAY",
        "REVENUE",
        "VALUE_ADDED",
        "EBITDA",
        "EBIT",
        "EQUITY",
    ]
)
LOWER_IS_FAVOURABLE: frozenset[str] = frozenset(
    [
        "PFN_EBITDA",
        "PFN_EQUITY",
        "LEVERAGE",
        "DEBT_EQUITY",
        "DSO",
        "DIO",
        "CASH_CONVERSION_CYCLE",
        "FIN_DEBT",
        "PFN",
    ]
)

# Section 5.4
METHOD_PARAMS: frozenset[str] = frozenset(
    {
        "vat_rate",
        "nopat_tax_rate",
        "cost_of_equity",
        "capm.risk_free",
        "capm.beta",
        "capm.market_risk_premium",
        "capm.additional_premium",
        "cost_of_debt",
        "wacc_tax_rate",
        "target_debt_weight",
    }
)

# Appendix A.1
NAME_IT: Mapping[str, str] = {
    "CASH_CONVERSION_CYCLE": "Ciclo di conversione della cassa",
    "CASH_RATIO": "Indice di liquidità immediata (cash ratio)",
    "CASH_RUNWAY": "Autonomia di cassa",
    "CF_OPERATING": "Flusso di cassa della gestione operativa",
    "CURRENT_RATIO": "Indice di disponibilità (current ratio)",
    "DEBT_EQUITY": "Rapporto debiti finanziari / patrimonio netto",
    "DIO": "Giorni medi di giacenza delle rimanenze (DIO)",
    "DPO": "Giorni medi di pagamento ai fornitori (DPO)",
    "DSCR": "Indice di copertura del servizio del debito (DSCR)",
    "DSO": "Giorni medi di incasso dai clienti (DSO)",
    "EBIT": "Risultato operativo (EBIT)",
    "EBIT_MARGIN": "EBIT margin",
    "EBITDA": "Margine operativo lordo (EBITDA)",
    "EBITDA_INTEREST_COVER": "Copertura degli oneri finanziari con l'EBITDA",
    "EBITDA_MARGIN": "EBITDA margin",
    "EQUITY": "Patrimonio netto",
    "EQUITY_RATIO": "Indice di autonomia finanziaria",
    "FIN_DEBT": "Debiti finanziari",
    "ICR": "Copertura degli oneri finanziari (ICR)",
    "INVENTORIES": "Rimanenze",
    "LEVERAGE": "Leva finanziaria",
    "NET_INCOME": "Utile (perdita) dell'esercizio",
    "NET_MARGIN": "Margine netto",
    "PFN": "Posizione finanziaria netta",
    "PFN_EBITDA": "PFN / EBITDA",
    "PFN_EQUITY": "PFN / patrimonio netto",
    "QUICK_RATIO": "Indice di liquidità (quick ratio)",
    "REVENUE": "Ricavi delle vendite e delle prestazioni",
    "ROA": "Redditività dell'attivo (ROA)",
    "ROE": "Redditività del capitale proprio (ROE)",
    "ROI": "Redditività del capitale investito (ROI)",
    "ROIC": "Rendimento del capitale investito al netto delle imposte (ROIC)",
    "ROS": "Redditività delle vendite (ROS)",
    "TRADE_RECEIVABLES": "Crediti commerciali",
    "VALUE_ADDED": "Valore aggiunto",
}

# Appendix A.2 (registry order of section 15.2)
RULE_NAME_IT: Mapping[str, str] = {
    "LIV-01": "Indice di disponibilità sotto il minimo",
    "LIV-02": "Indice di autonomia finanziaria sotto il minimo",
    "LIV-03": "Copertura degli oneri finanziari sotto il minimo",
    "LIV-04": "Copertura del servizio del debito sotto il minimo",
    "LIV-05": "PFN / EBITDA sopra il massimo",
    "LIV-06": "Autonomia di cassa sotto il minimo",
    "FAT-01": "Patrimonio netto negativo",
    "FAT-02": "EBITDA non positivo",
    "FAT-03": "Flusso di cassa della gestione operativa negativo",
    "FAT-04": "Utile positivo con flusso di cassa della gestione operativa negativo",
    "DET-01": "Perdite in esercizi consecutivi",
    "DET-02": "Peggioramento in variazioni consecutive",
    "DET-03": "Variazione relativa sfavorevole oltre il limite",
    "DET-04": "Calo dell'EBITDA margin oltre il limite",
    "COE-01": "Crediti commerciali in crescita più dei ricavi",
    "COE-02": "Rimanenze in crescita più dei ricavi",
    "COE-03": "Variazione dei giorni medi di incasso oltre il limite",
    "COE-04": "Variazione dei giorni medi di giacenza oltre il limite",
    "COE-05": "Variazione dei giorni medi di pagamento oltre il limite",
}
RULE_ORDER: tuple[str, ...] = tuple(RULE_NAME_IT)
RULE_VERSION = 1

# Parameter of each rule: (name, unit) -- sections 13.2-13.5
RULE_PARAM: Mapping[str, tuple[str, str]] = {
    "LIV-01": ("min", "multiple"),
    "LIV-02": ("min", "ratio"),
    "LIV-03": ("min", "multiple"),
    "LIV-04": ("min", "multiple"),
    "LIV-05": ("max", "multiple"),
    "LIV-06": ("min_months", "months"),
    "DET-01": ("k", "count"),
    "DET-02": ("k", "count"),
    "DET-03": ("p", "ratio"),
    "DET-04": ("p", "ratio"),
    "COE-01": ("p", "ratio"),
    "COE-02": ("p", "ratio"),
    "COE-03": ("n", "days"),
    "COE-04": ("n", "days"),
    "COE-05": ("n", "days"),
}
DET03_SUBJECTS: frozenset[str] = frozenset(
    [
        "REVENUE",
        "VALUE_ADDED",
        "EBITDA",
        "EBIT",
        "EQUITY",
        "FIN_DEBT",
        "PFN",
    ]
)

# Section 4.3
RS_MESSAGE: Mapping[str, str] = {
    "insufficient_history": (
        "La serie richiesta non contiene abbastanza esercizi precedenti consecutivi."
    ),
    "analysis_blocked": (
        "L'analisi dell'esercizio ha errori bloccanti di validazione: nessun valore è disponibile."
    ),
    "variant_mismatch": (
        "Le varianti di calcolo dell'indicatore differiscono tra gli esercizi o le aziende "
        "confrontati."
    ),
    "period_length_differs": (
        "I periodi confrontati hanno durata diversa: i flussi non sono confrontabili."
    ),
    "input_not_computable": "Dato di input non calcolabile dal motore.",
    "input_not_interpretable": (
        "Il valore dell'indicatore è calcolato ma non è interpretabile come multiplo."
    ),
    "non_positive_base": "La base della variazione relativa non è positiva.",
    "zero_denominator": "Un denominatore della scomposizione è pari a zero.",
    "insufficient_members": "Meno di due aziende del gruppo hanno un valore calcolabile.",
    "parameter_differs": (
        "I parametri di metodo dichiarati per il calcolo differiscono tra le analisi confrontate."
    ),
    "prior_snapshot_differs": (
        "L'analisi dell'esercizio usa una versione del bilancio precedente diversa da quella "
        "dell'analisi di quell'esercizio."
    ),
    "input_warning": "L'indicatore di input ha un avviso del motore.",
    "sign_not_interpretable": (
        "Utile ante imposte o EBIT negativi: i fattori sono calcolati ma il loro significato "
        "economico non è quello abituale."
    ),
    "members_excluded": (
        "Alcune aziende del gruppo non hanno un valore calcolabile e sono escluse dalla mediana."
    ),
    "period_differs": "Le aziende confrontate hanno esercizi con date di chiusura diverse.",
    "illustrative_policy": (
        "Policy illustrativa Forge: soglie e severità non derivano da norme, principi "
        "contabili o studi."
    ),
}

# Section 4.4 points 1-4: one global rank (point 5.1 compares ranks inside one class only,
# and classes never mix after the filter of points 1-4).
_RANKED = (
    "insufficient_history",
    "analysis_blocked",
    "variant_mismatch",
    "period_length_differs",
    "input_not_computable",
    "input_not_interpretable",
    "non_positive_base",
    "zero_denominator",
    "insufficient_members",
    "parameter_differs",
    "prior_snapshot_differs",
    "input_warning",
    "sign_not_interpretable",
    "members_excluded",
    "period_differs",
    "illustrative_policy",
)
RANK: Mapping[str, int] = {code: i for i, code in enumerate(_RANKED)}
BLOCKING: frozenset[str] = frozenset(_RANKED[:9])

# Section 4.6
DECLARED: Mapping[str, tuple[str, ...]] = {
    "DUPONT3": ("ROE", "ROA", "NET_MARGIN", "REVENUE"),
    "DUPONT5": ("ROE", "ROA", "NET_MARGIN", "REVENUE", "PRE_TAX_INCOME", "EBIT", "EBIT_MARGIN"),
    "ROI2": ("ROI", "ROS", "ASSET_TURNOVER"),
    "BRIDGE": ("EBITDA",),
    "VOLMARGIN": ("EBITDA", "REVENUE", "EBITDA_MARGIN"),
}
FACTORS: Mapping[str, tuple[str, ...]] = {
    "DUPONT3": ("NM", "AT", "EM"),
    "DUPONT5": ("TAX_BURDEN", "INTEREST_BURDEN", "EBIT_MARGIN", "AT", "EM"),
    "ROI2": ("ROS", "CIN_TURNOVER"),
}
FACTOR_UNIT: Mapping[str, str] = {
    "NM": "ratio",
    "AT": "multiple",
    "EM": "multiple",
    "TAX_BURDEN": "ratio",
    "INTEREST_BURDEN": "ratio",
    "EBIT_MARGIN": "ratio",
    "ROS": "ratio",
    "CIN_TURNOVER": "multiple",
    "CHECK": "ratio",
}
BASE_METRIC: Mapping[str, str] = {"DUPONT3": "ROE", "DUPONT5": "ROE", "ROI2": "ROI"}
BASE_INDICATORS: Mapping[str, tuple[str, ...]] = {
    "DUPONT3": ("ROE", "ROA"),
    "DUPONT5": ("ROE", "ROA"),
    "ROI2": ("ROI", "ROS", "ASSET_TURNOVER"),
}
DECOMPOSITION_ORDER = ("DUPONT3", "DUPONT5", "ROI2", "BRIDGE", "VOLMARGIN")

# Section 9.4: bridge items with weight, in table order (+1 items first, then -1 items)
BRIDGE_ITEMS: Mapping[str, tuple[tuple[str, int], ...]] = {
    "ebitda_reported": (
        ("CE.A.1", 1),
        ("CE.A.2", 1),
        ("CE.A.3", 1),
        ("CE.A.4", 1),
        ("CE.A.5", 1),
        ("CE.B.6", -1),
        ("CE.B.7", -1),
        ("CE.B.8", -1),
        ("CE.B.9", -1),
        ("CE.B.11", -1),
        ("CE.B.14", -1),
    ),
    "ebitda_core": (
        ("CE.A.1", 1),
        ("CE.A.2", 1),
        ("CE.A.3", 1),
        ("CE.A.4", 1),
        ("CE.B.6", -1),
        ("CE.B.7", -1),
        ("CE.B.8", -1),
        ("CE.B.9", -1),
        ("CE.B.11", -1),
    ),
}
# Where each item is read from (section 3.4)
_ITEM_SOURCE: Mapping[str, str] = {
    "CE.A.1": "PRODUCTION_VALUE_OPERATING",
    "CE.A.2": "PRODUCTION_VALUE_OPERATING",
    "CE.A.3": "PRODUCTION_VALUE_OPERATING",
    "CE.A.4": "PRODUCTION_VALUE_OPERATING",
    "CE.B.6": "EXTERNAL_COSTS",
    "CE.B.11": "EXTERNAL_COSTS",
    "CE.B.7": "EXTERNAL_COSTS",
    "CE.B.8": "EXTERNAL_COSTS",
    "CE.A.5": "VALUE_ADDED",
    "CE.B.14": "VALUE_ADDED",
    "CE.B.9": "EBITDA",
}

# Section 16.6 point 1
VALUE_FAMILIES = (
    "DELTA_ABS",
    "DELTA_REL",
    "TREND.SLOPE",
    "TREND.WORSENING_RUN",
    "CMP.VALUE",
    "CMP.DIFF_REF",
    "CMP.MEDIAN",
    "DUPONT3",
    "DUPONT5",
    "ROI2",
    "BRIDGE",
    "VOLMARGIN",
    "SHAPLEY.DUPONT3",
    "SHAPLEY.DUPONT5",
    "SHAPLEY.ROI2",
)

# Section 12.3
ILLUSTRATIVE_SOURCE = (
    "Valore illustrativo Forge per test e dimostrazione; non deriva da norme, principi "
    "contabili o studi."
)
PROVENANCE_LABEL: Mapping[str, str] = {
    "client_policy": "policy del cliente",
    "sector_reference": "riferimento di settore dichiarato dal cliente",
    "professional_judgement": "giudizio professionale",
    "forge_illustrative": "valore illustrativo Forge",
}
SEVERITIES = ("info", "attention", "significant")


# ======================================================================================
# Input model (section 3.1, fixture format of section 16.4)
# ======================================================================================


@dataclass(frozen=True)
class EngineReason:
    code: str
    message: str


@dataclass(frozen=True)
class Lineage:
    ref: str
    period: str
    value: Fraction | None
    text: str | None


@dataclass(frozen=True)
class Metric:
    metric_id: str
    status: str
    value: Fraction | None
    text: str | None
    unit: str
    variants: tuple[tuple[str, str], ...]
    reasons: tuple[EngineReason, ...]
    inputs: tuple[Lineage, ...]

    @property
    def usable(self) -> bool:
        """Has a value that may enter an rs operation (not nc, not negative_denominator)."""
        return self.status != NOT_COMPUTABLE and not self.has_reason("negative_denominator")

    def has_reason(self, code: str) -> bool:
        return any(r.code == code for r in self.reasons)

    def variant(self, key: str) -> str:
        return dict(self.variants)[key]

    def val(self) -> Fraction:
        if self.value is None:
            raise SpecError(f"{self.metric_id}: no value")
        return self.value


def _is_twelve_months(start: date, end: date) -> bool:
    """fs-1.1.0 section 1.5: a 12-month year ends the day before the anniversary."""
    if (start.month, start.day) == (2, 29):
        anniversary = date(start.year + 1, 3, 1)
    else:
        anniversary = date(start.year + 1, start.month, start.day)
    return end == anniversary - timedelta(days=1)


@dataclass(frozen=True)
class View:
    analysis_id: str
    entity_id: str
    period_start: date
    period_end: date
    blocked: bool
    current_snapshot_id: str
    prior_snapshot_id: str | None
    formula_set: str
    results: Mapping[str, Metric]

    @property
    def period_days(self) -> int:
        return (self.period_end - self.period_start).days + 1

    @property
    def duration_class(self) -> str:
        """Section 5.3."""
        if _is_twelve_months(self.period_start, self.period_end):
            return "12m"
        return f"d{self.period_days}"

    def metric(self, metric_id: str) -> Metric:
        try:
            return self.results[metric_id]
        except KeyError:  # section 10 of fs-1.1.0: every id is always present
            raise SpecError(f"{self.analysis_id}: result {metric_id} missing") from None


def _frac(text: str | None) -> Fraction | None:
    return None if text is None else Fraction(text)


def view_from_json(data: Mapping[str, Any], formula_set: str) -> View:
    results: dict[str, Metric] = {}
    for metric_id, r in data["results"].items():
        results[metric_id] = Metric(
            metric_id=metric_id,
            status=r["status"],
            value=_frac(r["value_exact"]),
            text=r["value_exact"],
            unit=r["unit"],
            variants=tuple(sorted(r["variants"].items())),
            reasons=tuple(EngineReason(x["code"], x["message"]) for x in r["reasons"]),
            inputs=tuple(
                Lineage(i["ref"], i["period"], _frac(i["value"]), i["value"]) for i in r["inputs"]
            ),
        )
    return View(
        analysis_id=data["analysis_id"],
        entity_id=data["entity_id"],
        period_start=date.fromisoformat(data["period_start"]),
        period_end=date.fromisoformat(data["period_end"]),
        blocked=bool(data["blocked"]),
        current_snapshot_id=data["current_snapshot_id"],
        prior_snapshot_id=data["prior_snapshot_id"],
        formula_set=data.get("formula_set", formula_set),
        results=results,
    )


# ======================================================================================
# Reasons (section 4)
# ======================================================================================


@dataclass(frozen=True)
class Group:
    """An rs reason together with the engine reasons it introduces (section 4.3)."""

    code: str
    ref: tuple[str, ...]
    engine: tuple[EngineReason, ...] = ()


@dataclass(frozen=True)
class Reason:
    code: str
    source: str
    ref: tuple[str, ...]
    message: str

    def as_json(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "source": self.source,
            "ref": list(self.ref),
            "message": self.message,
        }


@dataclass(frozen=True)
class Ctx:
    """Sort context of section 4.4.5: declared inputs (4.6) and analysis/entity positions."""

    declared: tuple[str, ...]
    positions: Mapping[str, int]


def tok_metric(metric_id: str, view: View) -> str:
    return f"metric:{metric_id}@{view.analysis_id}"


def tok_analysis(view: View) -> str:
    return f"analysis:{view.analysis_id}"


def tok_entity(entity_id: str) -> str:
    return f"entity:{entity_id}"


def _token_target(token: str) -> str:
    kind, _, rest = token.partition(":")
    if kind == "metric":
        return rest.partition("@")[2]
    return rest


def _sort_key(group: Group, ctx: Ctx) -> tuple[int, int, tuple[int, ...]]:
    metrics = [t for t in group.ref if t.startswith("metric:")]
    if metrics:
        metric_id = metrics[0][len("metric:") :].partition("@")[0]
        input_pos = ctx.declared.index(metric_id)
    else:
        input_pos = 0
    chrono = tuple(ctx.positions[_token_target(t)] for t in group.ref if not t.startswith("param:"))
    return (RANK[group.code], input_pos, chrono)


def select(groups: Iterable[Group]) -> list[Group]:
    """Section 4.4 points 1-4: keep only the class of reasons that applies."""
    gs = list(groups)
    history = [g for g in gs if g.code == "insufficient_history"]
    if history:
        return history
    blocked = [g for g in gs if g.code == "analysis_blocked"]
    if blocked:
        return blocked
    blocking = [g for g in gs if g.code in BLOCKING]
    if blocking:
        return blocking
    return gs


def finalize(groups: Iterable[Group], ctx: Ctx) -> tuple[bool, list[Reason]]:
    """Select (4.4.1-4), sort (4.4.5), deduplicate (4.4.6) and expand engine reasons.

    Returns ``(blocking, reasons)``.
    """
    chosen = select(groups)
    # stable sort: groups with equal keys keep their order of production
    ordered = sorted(chosen, key=lambda g: _sort_key(g, ctx))
    seen: set[tuple[str, tuple[str, ...]]] = set()
    out: list[Reason] = []
    for g in ordered:
        quad = (g.code, g.ref)  # message and source are functions of the code here
        if quad in seen:
            continue
        seen.add(quad)
        out.append(Reason(g.code, "intelligence", g.ref, RS_MESSAGE[g.code]))
        out.extend(Reason(e.code, "engine", g.ref, e.message) for e in g.engine)
    blocking = any(g.code in BLOCKING for g in chosen)
    return blocking, out


def input_groups(view: View, metric_id: str) -> list[Group]:
    """input_not_computable / input_not_interpretable / input_warning (section 4.3)."""
    m = view.metric(metric_id)
    token = (tok_metric(metric_id, view),)
    if m.status == NOT_COMPUTABLE:
        return [Group("input_not_computable", token, m.reasons)]
    if m.status == WARNING:
        if m.has_reason("negative_denominator"):
            return [Group("input_not_interpretable", token)]
        return [Group("input_warning", token, m.reasons)]
    return []


def method_params(view: View, metric_id: str) -> dict[str, Fraction]:
    """Section 5.4: transitive closure of the current-period lineage, METHOD_PARAMS only."""
    out: dict[str, Fraction] = {}
    visited: set[str] = set()
    stack = [metric_id]
    while stack:
        current = stack.pop(0)
        if current in visited:
            continue
        visited.add(current)
        for item in view.metric(current).inputs:
            if item.period != "current":
                continue  # [L] AR-22
            if item.ref.startswith("param:"):
                name = item.ref[len("param:") :]
                if name in METHOD_PARAMS and item.value is not None:  # V-09: null = absent
                    out[name] = item.value
            elif item.ref in view.results:
                stack.append(item.ref)
    return out


def param_diff(a: View, b: View, metric_id: str) -> list[str]:
    pa, pb = method_params(a, metric_id), method_params(b, metric_id)
    names = set(pa) | set(pb)
    return sorted(n for n in names if pa.get(n) != pb.get(n))


def pair_groups(first: View, second: View, metric_id: str, *, series: bool) -> list[Group]:
    """All reasons of comparing ``metric_id`` between two analyses (sections 4.7, 5.3, 5.4).

    ``first``/``second`` must be in token order (chronological, or request order). For a
    series, ``first`` is t-1 and ``second`` is t and ``prior_snapshot_differs`` applies.
    """
    blocked = [Group("analysis_blocked", (tok_analysis(v),)) for v in (first, second) if v.blocked]
    if blocked:
        return blocked
    a, b = first.metric(metric_id), second.metric(metric_id)
    pair_ref = (tok_metric(metric_id, first), tok_metric(metric_id, second))
    out: list[Group] = []
    # [AMB-01] variants are compared also when one side is not_computable
    if a.variants != b.variants:
        out.append(Group("variant_mismatch", pair_ref))
    if metric_id in FLOW and first.duration_class != second.duration_class:
        out.append(Group("period_length_differs", pair_ref))
    out += input_groups(first, metric_id)
    out += input_groups(second, metric_id)
    diff = param_diff(first, second, metric_id)
    if diff:
        out.append(Group("parameter_differs", pair_ref + tuple(f"param:{n}" for n in diff)))
    if series:
        out += prior_snapshot_groups(first, second)
    return out


def prior_snapshot_groups(prev: View, cur: View) -> list[Group]:
    """Section 5.4: warning only if t has a prior snapshot different from t-1's current."""
    if cur.prior_snapshot_id is not None and cur.prior_snapshot_id != prev.current_snapshot_id:
        return [Group("prior_snapshot_differs", (tok_analysis(cur),))]
    return []


# ======================================================================================
# Values (sections 6-10)
# ======================================================================================


@dataclass
class ValueRow:
    result_id: str
    view: View
    status: str
    value: Fraction | None
    unit: str
    reasons: list[Reason]
    # section 16.6 sort keys
    family: str
    metric_pos: int
    component_pos: int
    analysis_pos: int

    def as_json(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "entity_id": self.view.entity_id,
            "analysis_id": self.view.analysis_id,
            "period_end": self.view.period_end.isoformat(),
            "status": self.status,
            "value": None if self.value is None else format_value(self.value),
            "value_fraction": None if self.value is None else _fraction_text(self.value),
            "unit": self.unit,
            "reasons": [r.as_json() for r in self.reasons],
        }

    def sort_key(self) -> tuple[int, int, int, int]:
        return (
            VALUE_FAMILIES.index(self.family),
            self.metric_pos,
            self.component_pos,
            self.analysis_pos,
        )


def _fraction_text(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def format_value(x: Fraction) -> str:
    """Exact decimal if it terminates within 40 places, else ROUND_HALF_EVEN at 40 places."""
    places = 40
    q = x * 10**places
    n = q.numerator // q.denominator if q.denominator == 1 else round(q)
    sign = "-" if n < 0 else ""
    digits = str(abs(n)).rjust(places + 1, "0")
    text = f"{sign}{digits[:-places]}.{digits[-places:]}".rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _row(
    result_id: str,
    view: View,
    groups: Iterable[Group],
    ctx: Ctx,
    value: Fraction | None,
    unit: str,
    family: str,
    metric_pos: int,
    component_pos: int,
    analysis_pos: int,
) -> ValueRow:
    blocking, reasons = finalize(groups, ctx)
    if blocking:
        status, out_value = NOT_COMPUTABLE, None
    else:
        if value is None:
            raise SpecError(f"{result_id}: computable without a value")
        status, out_value = (WARNING if reasons else OK), value
    return ValueRow(
        result_id,
        view,
        status,
        out_value,
        unit,
        reasons,
        family,
        metric_pos,
        component_pos,
        analysis_pos,
    )


def series_ctx(series: Sequence[View], declared: Sequence[str]) -> Ctx:
    return Ctx(tuple(declared), {v.analysis_id: i for i, v in enumerate(series)})


def validate_series(views: Sequence[View], *, minimum: int) -> list[View]:
    """Section 5.1: sort by period_end, one entity, consecutive, no duplicates."""
    if len(views) > 10:
        raise RequestError("too_many_analyses")
    if len(views) < minimum:
        raise RequestError("insufficient_periods")
    if len({v.entity_id for v in views}) > 1:
        raise RequestError("mixed_entities")
    ordered = sorted(views, key=lambda v: v.period_end)
    ends = [v.period_end for v in ordered]
    if len(set(ends)) != len(ends):
        raise RequestError("duplicate_period")
    for prev, cur in itertools.pairwise(ordered):
        if prev.period_end + timedelta(days=1) != cur.period_start:
            raise RequestError("non_consecutive_periods")
    for v in ordered:
        if v.formula_set != FORMULA_SET:
            raise RequestError("formula_set_mismatch")
    return ordered


# ---------------------------------------------------------------- section 6 (deltas)


def delta_groups(series: Sequence[View], t: int, metric_id: str) -> list[Group]:
    return pair_groups(series[t - 1], series[t], metric_id, series=True)


def delta_rows(series: Sequence[View], metric_id: str, metric_pos: int) -> list[ValueRow]:
    ctx = series_ctx(series, (metric_id,))
    unit = series[0].metric(metric_id).unit
    rows: list[ValueRow] = []
    for t in range(1, len(series)):
        prev, cur = series[t - 1], series[t]
        groups = delta_groups(series, t, metric_id)
        value_abs: Fraction | None = None
        value_rel: Fraction | None = None
        rel_groups = list(groups)
        if not prev.blocked and not cur.blocked:
            a, b = prev.metric(metric_id), cur.metric(metric_id)
            if a.usable and a.val() <= 0:
                rel_groups.append(Group("non_positive_base", (tok_metric(metric_id, prev),)))
            if a.usable and b.usable:
                value_abs = b.val() - a.val()
                if a.val() > 0:
                    value_rel = value_abs / a.val()
        rows.append(
            _row(
                f"DELTA_ABS:{metric_id}",
                cur,
                groups,
                ctx,
                value_abs,
                unit,
                "DELTA_ABS",
                metric_pos,
                0,
                t,
            )
        )
        rows.append(
            _row(
                f"DELTA_REL:{metric_id}",
                cur,
                rel_groups,
                ctx,
                value_rel,
                "ratio",
                "DELTA_REL",
                metric_pos,
                0,
                t,
            )
        )
    return rows


# ---------------------------------------------------------------- section 7 (trend)


def worsening(metric_id: str, delta: Fraction) -> bool:
    """Section 11."""
    if metric_id in HIGHER_IS_FAVOURABLE:
        return delta < 0
    if metric_id in LOWER_IS_FAVOURABLE:
        return delta > 0
    raise SpecError(f"{metric_id} has no reading direction")


def trend_slope(values: Sequence[Fraction]) -> Fraction:
    big_t = len(values)
    total = sum((Fraction(2 * t - big_t + 1) * v for t, v in enumerate(values)), start=Fraction(0))
    return 6 * total / (big_t * (big_t * big_t - 1))


def trend_rows(series: Sequence[View], metric_id: str, metric_pos: int) -> list[ValueRow]:
    big_t = len(series)
    ctx = series_ctx(series, (metric_id,))
    last = series[-1]
    unit = series[0].metric(metric_id).unit
    has_direction = metric_id in HIGHER_IS_FAVOURABLE or metric_id in LOWER_IS_FAVOURABLE
    if big_t == 2:
        groups: list[Group] = [Group("insufficient_history", (tok_analysis(last),))]
    else:
        groups = [g for t in range(1, big_t) for g in delta_groups(series, t, metric_id)]
    slope: Fraction | None = None
    run: Fraction | None = None
    blocking, _ = finalize(groups, ctx)
    if not blocking:
        values = [v.metric(metric_id).val() for v in series]
        slope = trend_slope(values)
        if has_direction:
            count = 0
            for t in range(big_t - 1, 0, -1):
                if not worsening(metric_id, values[t] - values[t - 1]):
                    break
                count += 1
            run = Fraction(count)
    rows = [
        _row(
            f"TREND.SLOPE:{metric_id}",
            last,
            groups,
            ctx,
            slope,
            unit,
            "TREND.SLOPE",
            metric_pos,
            0,
            big_t - 1,
        )
    ]
    if has_direction:
        rows.append(
            _row(
                f"TREND.WORSENING_RUN:{metric_id}",
                last,
                groups,
                ctx,
                run,
                "count",
                "TREND.WORSENING_RUN",
                metric_pos,
                0,
                big_t - 1,
            )
        )
    return rows


def run_trend(views: Sequence[View], metrics: Sequence[str]) -> list[ValueRow]:
    series = validate_series(views, minimum=2)
    rows: list[ValueRow] = []
    for pos, metric_id in enumerate(metrics):
        rows += delta_rows(series, metric_id, pos)
        rows += trend_rows(series, metric_id, pos)
    return sorted(rows, key=ValueRow.sort_key)


# ---------------------------------------------------------------- section 8 (comparison)


def median(values: Sequence[Fraction]) -> Fraction:
    xs = sorted(values)
    m = len(xs)
    if m % 2 == 1:
        return xs[(m + 1) // 2 - 1]
    return (xs[m // 2 - 1] + xs[m // 2]) / 2


def _ordered(a: View, b: View, pos: Mapping[str, int]) -> tuple[View, View]:
    return (a, b) if pos[a.analysis_id] < pos[b.analysis_id] else (b, a)


def run_comparison(
    views: Sequence[View], metrics: Sequence[str], reference_entity_id: str
) -> list[ValueRow]:
    if len(views) < 2:
        raise RequestError("group_too_small")
    if len(views) > 20:
        raise RequestError("too_many_analyses")
    if len({v.entity_id for v in views}) != len(views):
        raise RequestError("duplicate_entity")
    refs = [v for v in views if v.entity_id == reference_entity_id]
    if not refs:
        raise RequestError("reference_entity_invalid")
    r = refs[0]
    pos: dict[str, int] = {}
    for i, v in enumerate(views):
        pos[v.analysis_id] = i
        pos[v.entity_id] = i
    rows: list[ValueRow] = []
    for mpos, metric_id in enumerate(metrics):
        ctx = Ctx((metric_id,), pos)
        unit = views[0].metric(metric_id).unit
        # CMP.VALUE: copy of the engine value, status and reasons (section 4.7)
        for i, e in enumerate(views):
            m = e.metric(metric_id)
            token = (tok_metric(metric_id, e),)
            rows.append(
                ValueRow(
                    f"CMP.VALUE:{metric_id}@{e.entity_id}",
                    e,
                    m.status,
                    m.value,
                    m.unit,
                    [Reason(x.code, "engine", token, x.message) for x in m.reasons],
                    "CMP.VALUE",
                    mpos,
                    0,
                    i,
                )
            )
        # CMP.DIFF_REF
        for i, e in enumerate(views):
            if e is r:
                continue
            first, second = _ordered(e, r, pos)
            groups = pair_groups(first, second, metric_id, series=False)
            if not e.blocked and not r.blocked and e.period_end != r.period_end:
                groups.append(
                    Group(
                        "period_differs",
                        (tok_entity(first.entity_id), tok_entity(second.entity_id)),
                    )
                )
            value: Fraction | None = None
            if not e.blocked and not r.blocked:
                me, mr = e.metric(metric_id), r.metric(metric_id)
                if me.usable and mr.usable:
                    value = me.val() - mr.val()
            rows.append(
                _row(
                    f"CMP.DIFF_REF:{metric_id}@{e.entity_id}",
                    e,
                    groups,
                    ctx,
                    value,
                    unit,
                    "CMP.DIFF_REF",
                    mpos,
                    0,
                    i,
                )
            )
        rows.append(_median_row(views, r, metric_id, mpos, ctx, unit, pos))
    return sorted(rows, key=ValueRow.sort_key)


def _median_row(
    views: Sequence[View],
    r: View,
    metric_id: str,
    mpos: int,
    ctx: Ctx,
    unit: str,
    pos: Mapping[str, int],
) -> ValueRow:
    rpos = pos[r.analysis_id]
    if r.blocked:  # AR-24
        return _row(
            f"CMP.MEDIAN:{metric_id}",
            r,
            [Group("analysis_blocked", (tok_analysis(r),))],
            ctx,
            None,
            unit,
            "CMP.MEDIAN",
            mpos,
            0,
            rpos,
        )
    groups: list[Group] = []
    included: list[View] = []
    excluded: list[View] = []
    rm = r.metric(metric_id)
    for x in views:
        if x.blocked:
            excluded.append(x)
            continue
        xm = x.metric(metric_id)
        if x is not r:
            first, second = _ordered(x, r, pos)
            pair_ref = (tok_metric(metric_id, first), tok_metric(metric_id, second))
            if xm.variants != rm.variants:
                groups.append(Group("variant_mismatch", pair_ref))
            if metric_id in FLOW and x.duration_class != r.duration_class:
                groups.append(Group("period_length_differs", pair_ref))
        if xm.usable:
            included.append(x)
        else:
            excluded.append(x)
    if len(included) < 2:
        groups.append(Group("insufficient_members", ()))
    if excluded:
        ex = sorted(excluded, key=lambda v: pos[v.analysis_id])
        groups.append(Group("members_excluded", tuple(tok_entity(v.entity_id) for v in ex)))
    for x in included:
        if x is not r:
            diff = param_diff(x, r, metric_id)
            if diff:
                first, second = _ordered(x, r, pos)
                groups.append(
                    Group(
                        "parameter_differs",
                        (
                            tok_metric(metric_id, first),
                            tok_metric(metric_id, second),
                            *tuple(f"param:{n}" for n in diff),
                        ),
                    )
                )
        groups += [g for g in input_groups(x, metric_id) if g.code == "input_warning"]
    if len({v.period_end for v in views}) > 1:  # all members, blocked included [AMB-07]
        groups.append(Group("period_differs", tuple(tok_entity(v.entity_id) for v in views)))
    value = None
    if len(included) >= 2:
        value = median([x.metric(metric_id).val() for x in included])
    return _row(f"CMP.MEDIAN:{metric_id}", r, groups, ctx, value, unit, "CMP.MEDIAN", mpos, 0, rpos)


# ---------------------------------------------------------------- section 9 (decompositions)


@dataclass
class Factors:
    """Factor values of one analysis for one decomposition, or its blocking reasons."""

    blocking: list[Group]
    values: dict[str, Fraction] = field(default_factory=dict)
    warnings: dict[str, list[Group]] = field(default_factory=dict)


def _lineage(metric: Metric, ref: str, period: str) -> Fraction:
    found = [i for i in metric.inputs if i.ref == ref and i.period == period]
    if len(found) != 1 or found[0].value is None:
        raise InvariantViolation(f"lineage of {metric.metric_id}: {ref} ({period})")
    return found[0].value


def _average(metric: Metric, balance: str) -> Fraction:
    """Section 9.1: avg from the lineage of ROE (EQUITY) or ROA (TOTAL_ASSETS), section 3.4."""
    current = _lineage(metric, balance, "current")
    if metric.variant("average") == "avg_two_point":
        return (_lineage(metric, balance, "prior") + current) / 2
    if any(i.ref == balance and i.period == "prior" for i in metric.inputs):
        raise InvariantViolation(f"{metric.metric_id}: prior input with closing_only")
    return current


def _annualization(roe: Metric, roa: Metric) -> int | None:
    """Section 9.1: from ROA; ROE must agree."""
    days_roa = _lineage(roa, "param:period_days", "current")
    days_roe = _lineage(roe, "param:period_days", "current")
    ann = roa.has_reason("annualized")
    if ann != roe.has_reason("annualized") or days_roa != days_roe:
        raise InvariantViolation("ROE and ROA disagree on annualization")
    if not ann:
        return None
    if days_roa.denominator != 1:
        raise InvariantViolation("period_days not an integer")
    return int(days_roa)


def _warning_groups(view: View, metric_id: str) -> list[Group]:
    return [g for g in input_groups(view, metric_id) if g.code == "input_warning"]


def factors(view: View, decomposition: str) -> Factors:
    """Sections 9.1-9.3 for one analysis."""
    if view.blocked:
        return Factors([Group("analysis_blocked", (tok_analysis(view),))])
    required = DECLARED[decomposition]
    blocking = [
        Group("input_not_computable", (tok_metric(mid, view),), view.metric(mid).reasons)
        for mid in required
        if view.metric(mid).status == NOT_COMPUTABLE
    ]
    if decomposition == "DUPONT5":
        for mid in ("PRE_TAX_INCOME", "EBIT"):
            m = view.metric(mid)
            if m.usable and m.val() == 0:
                blocking.append(Group("zero_denominator", (tok_metric(mid, view),)))
    if blocking:
        return Factors(blocking)
    if decomposition == "ROI2":
        return _roi_factors(view)
    return _dupont_factors(view, decomposition)


def _roi_factors(view: View) -> Factors:
    roi, ros, turnover = (view.metric(m) for m in ("ROI", "ROS", "ASSET_TURNOVER"))
    values = {"ROS": ros.val(), "CIN_TURNOVER": turnover.val()}
    values["CHECK"] = values["ROS"] * values["CIN_TURNOVER"] - roi.val()
    _check_identity("ROI2.CHECK", values["CHECK"], abs(roi.val()))
    warnings = {
        "ROS": [],
        "CIN_TURNOVER": _warning_groups(view, "ASSET_TURNOVER"),
        "CHECK": _warning_groups(view, "ROI"),
    }
    return Factors([], values, warnings)


def _dupont_factors(view: View, decomposition: str) -> Factors:
    roe, roa = view.metric("ROE"), view.metric("ROA")
    revenue = view.metric("REVENUE").val()
    avg_e = _average(roe, "EQUITY")
    avg_ta = _average(roa, "TOTAL_ASSETS")
    days = _annualization(roe, roa)
    at = revenue / avg_ta if days is None else revenue * 365 / days / avg_ta
    em = avg_ta / avg_e
    values: dict[str, Fraction] = {"AT": at, "EM": em}
    warnings: dict[str, list[Group]] = {
        "AT": _warning_groups(view, "ROA"),
        "EM": [],
        "CHECK": _warning_groups(view, "ROE"),
    }
    if decomposition == "DUPONT3":
        values["NM"] = view.metric("NET_MARGIN").val()
        warnings["NM"] = _warning_groups(view, "NET_MARGIN")
        product = values["NM"] * at * em
    else:
        ebt = view.metric("PRE_TAX_INCOME").val()
        ebit = view.metric("EBIT").val()
        net_income = view.metric("NET_INCOME").val()  # [AMB-10] not a declared input
        values["TAX_BURDEN"] = net_income / ebt
        values["INTEREST_BURDEN"] = ebt / ebit
        values["EBIT_MARGIN"] = view.metric("EBIT_MARGIN").val()
        sign_ebt = (
            [Group("sign_not_interpretable", (tok_metric("PRE_TAX_INCOME", view),))]
            if ebt < 0
            else []
        )
        sign_ebit = (
            [Group("sign_not_interpretable", (tok_metric("EBIT", view),))] if ebit < 0 else []
        )
        warnings["TAX_BURDEN"] = sign_ebt
        warnings["INTEREST_BURDEN"] = sign_ebt + sign_ebit
        warnings["EBIT_MARGIN"] = _warning_groups(view, "EBIT_MARGIN")
        product = values["TAX_BURDEN"] * values["INTEREST_BURDEN"] * values["EBIT_MARGIN"] * at * em
    values["CHECK"] = product - roe.val()
    _check_identity(f"{decomposition}.CHECK", values["CHECK"], abs(roe.val()))
    return Factors([], values, warnings)


def tol(scale: Fraction) -> Fraction:
    """Section 2.8."""
    return Fraction(1, 10**20) * max(Fraction(1), scale)


def _check_identity(name: str, residual: Fraction, scale: Fraction) -> None:
    # The exact residual of an rs identity only carries the engine rounding of its inputs
    # (precision 28); the package bound TOL(M) is checked on its Decimal residual. Here we
    # assert the much weaker exact bound, which a wrong fixture would break.
    if abs(residual) > Fraction(1, 10**15) * max(Fraction(1), scale):
        raise InvariantViolation(f"{name} = {float(residual)}")


def decomposition_rows(view: View, decomposition: str, t: int, ctx: Ctx) -> list[ValueRow]:
    f = factors(view, decomposition)
    rows = []
    names = (*FACTORS[decomposition], "CHECK")
    for comp, name in enumerate(names):
        groups = f.blocking if f.blocking else f.warnings[name]
        rows.append(
            _row(
                f"{decomposition}.{name}",
                view,
                groups,
                ctx,
                f.values.get(name),
                FACTOR_UNIT[name],
                decomposition,
                0,
                comp,
                t,
            )
        )
    return rows


# ---------------------------------------------------------------- section 10 (Shapley)


def shapley(x0: Sequence[Fraction], x1: Sequence[Fraction]) -> list[Fraction]:
    """Section 10.2, exact: mask order, integer weights, one division."""
    n = len(x0)
    fact = [1]
    for i in range(1, n + 1):
        fact.append(fact[-1] * i)

    def v(mask: int) -> Fraction:
        product = Fraction(1)
        for j in range(n):
            product *= x1[j] if mask >> j & 1 else x0[j]
        return product

    phis = []
    for i in range(n):
        acc = Fraction(0)
        for mask in range(2**n):
            if mask >> i & 1:
                continue
            s = bin(mask).count("1")
            acc += fact[s] * fact[n - s - 1] * (v(mask | 1 << i) - v(mask))
        phis.append(acc / fact[n])
    return phis


def shapley_rows(series: Sequence[View], t: int, decomposition: str, ctx: Ctx) -> list[ValueRow]:
    prev, cur = series[t - 1], series[t]
    f0, f1 = factors(prev, decomposition), factors(cur, decomposition)
    names = FACTORS[decomposition]
    blocking = f0.blocking + f1.blocking
    pair_warnings: list[Group] = []
    if not prev.blocked and not cur.blocked:
        for mid in BASE_INDICATORS[decomposition]:
            a, b = prev.metric(mid), cur.metric(mid)
            pair_ref = (tok_metric(mid, prev), tok_metric(mid, cur))
            if a.variants != b.variants:
                blocking.append(Group("variant_mismatch", pair_ref))
            diff = param_diff(prev, cur, mid)
            if diff:
                pair_warnings.append(
                    Group("parameter_differs", pair_ref + tuple(f"param:{n}" for n in diff))
                )
        pair_warnings += prior_snapshot_groups(prev, cur)
    family = f"SHAPLEY.{decomposition}"
    phis: list[Fraction] = []
    residual: Fraction | None = None
    if not blocking:
        x0 = [f0.values[n] for n in names]
        x1 = [f1.values[n] for n in names]
        phis = shapley(x0, x1)
        base = BASE_METRIC[decomposition]
        delta = cur.metric(base).val() - prev.metric(base).val()
        residual = delta - sum(phis, start=Fraction(0))
        _check_identity(f"{family}.RESIDUAL", residual, Fraction(1))
    rows = []
    for comp, name in enumerate(names):
        groups = blocking or pair_warnings + f0.warnings[name] + f1.warnings[name]
        rows.append(
            _row(
                f"{family}.{name}",
                cur,
                groups,
                ctx,
                phis[comp] if phis else None,
                FACTOR_UNIT["CHECK"],
                family,
                0,
                comp,
                t,
            )
        )
    rows.append(
        _row(
            f"{family}.RESIDUAL",
            cur,
            blocking or pair_warnings,
            ctx,
            residual,
            FACTOR_UNIT["CHECK"],
            family,
            0,
            len(names),
            t,
        )
    )
    return rows


# ---------------------------------------------------------------- section 9.4 (bridge)


def bridge_items(view: View) -> tuple[str, dict[str, Fraction], Fraction | None]:
    """Items of the EBITDA of one analysis, read from the lineage (sections 3.4, 9.4)."""
    ebitda = view.metric("EBITDA")
    variant = ebitda.variant("ebitda")
    base = "ebitda_reported" if variant == "ebitda_adjusted" else variant
    items: dict[str, Fraction] = {}
    for code, _w in BRIDGE_ITEMS[base]:
        items[code] = _lineage(view.metric(_ITEM_SOURCE[code]), code, "current")
    adj: Fraction | None = None
    if variant == "ebitda_adjusted":
        entries = []
        for i in ebitda.inputs:
            if i.ref.startswith("param:ebitda_adjustments[") and i.period == "current":
                index = int(i.ref[len("param:ebitda_adjustments[") : -1])
                if i.value is None:
                    raise InvariantViolation("null EBITDA adjustment")
                entries.append((index, i.value))
        if not entries:
            raise InvariantViolation("ebitda_adjusted without adjustments")
        adj = sum((v for _, v in sorted(entries)), start=Fraction(0))
    total = sum((w * items[c] for c, w in BRIDGE_ITEMS[base]), start=Fraction(0)) + (adj or 0)
    if total != ebitda.val():
        raise InvariantViolation(f"EBITDA of {view.analysis_id} != sum of its items")
    return variant, items, adj


_BRIDGE_POS: Mapping[str, int] = {c: i for i, (c, _) in enumerate(BRIDGE_ITEMS["ebitda_reported"])}


def bridge_rows(series: Sequence[View], t: int, ctx: Ctx) -> list[ValueRow]:
    prev, cur = series[t - 1], series[t]
    groups = pair_groups(prev, cur, "EBITDA", series=True)
    blocking, _ = finalize(groups, ctx)
    # [AMB-11] rows follow the variant of a_t (the attribution analysis)
    variant_t = cur.metric("EBITDA").variant("ebitda")
    base = "ebitda_reported" if variant_t == "ebitda_adjusted" else variant_t
    codes = [c for c, _ in BRIDGE_ITEMS[base]]
    weights = dict(BRIDGE_ITEMS[base])
    values: dict[str, Fraction] = {}
    adjustment: Fraction | None = None
    residual: Fraction | None = None
    if not blocking:
        _, i0, adj0 = bridge_items(prev)
        _, i1, adj1 = bridge_items(cur)
        for c in codes:
            values[c] = weights[c] * (i1[c] - i0[c])
        total = sum((values[c] for c in codes), start=Fraction(0))
        if adj0 is not None and adj1 is not None:
            adjustment = adj1 - adj0
            total += adjustment
        delta = cur.metric("EBITDA").val() - prev.metric("EBITDA").val()
        residual = delta - total
        if residual != 0:
            raise InvariantViolation("BRIDGE.RESIDUAL != 0")
    # [AMB-13] one component position per item across variants (reported table order),
    # then ADJUSTMENTS, then RESIDUAL (section 16.6 point 3)
    rows = [
        _row(f"BRIDGE:{c}", cur, groups, ctx, values.get(c), "eur", "BRIDGE", 0, _BRIDGE_POS[c], t)
        for c in codes
    ]
    k = len(_BRIDGE_POS)
    if variant_t == "ebitda_adjusted":
        rows.append(
            _row("BRIDGE:ADJUSTMENTS", cur, groups, ctx, adjustment, "eur", "BRIDGE", 0, k, t)
        )
    k += 1
    rows.append(_row("BRIDGE.RESIDUAL", cur, groups, ctx, residual, "eur", "BRIDGE", 0, k, t))
    return rows


# ---------------------------------------------------------------- section 9.5 (volume/margin)


def volmargin_rows(series: Sequence[View], t: int, ctx: Ctx) -> list[ValueRow]:
    prev, cur = series[t - 1], series[t]
    # [AMB-12] generic pair checks on each declared input
    groups = [g for mid in DECLARED["VOLMARGIN"] for g in pair_groups(prev, cur, mid, series=True)]
    blocking, _ = finalize(groups, ctx)
    volume = margin = residual = None
    if not blocking:
        r0, r1 = prev.metric("REVENUE").val(), cur.metric("REVENUE").val()
        m0, m1 = prev.metric("EBITDA_MARGIN").val(), cur.metric("EBITDA_MARGIN").val()
        e0, e1 = prev.metric("EBITDA").val(), cur.metric("EBITDA").val()
        volume = (r1 - r0) * (m0 + m1) / 2
        margin = (m1 - m0) * (r0 + r1) / 2
        residual = (e1 - e0) - (volume + margin)
        scale = max(abs(e0), abs(e1), abs(r1 * m0), abs(r0 * m1))
        _check_identity("VOLMARGIN.RESIDUAL", residual, scale)
    return [
        _row("VOLMARGIN.VOLUME", cur, groups, ctx, volume, "eur", "VOLMARGIN", 0, 0, t),
        _row("VOLMARGIN.MARGIN", cur, groups, ctx, margin, "eur", "VOLMARGIN", 0, 1, t),
        _row("VOLMARGIN.RESIDUAL", cur, groups, ctx, residual, "eur", "VOLMARGIN", 0, 2, t),
    ]


def run_decomposition(views: Sequence[View], decompositions: Sequence[str]) -> list[ValueRow]:
    series = validate_series(views, minimum=1)
    if not decompositions or len(set(decompositions)) != len(decompositions):
        raise RequestError("decomposition_not_allowed")
    if any(d not in DECOMPOSITION_ORDER for d in decompositions):
        raise RequestError("decomposition_not_allowed")
    rows: list[ValueRow] = []
    for d in DECOMPOSITION_ORDER:
        if d not in decompositions:
            continue
        ctx = series_ctx(series, DECLARED[d])
        if d in FACTORS:
            for t, view in enumerate(series):
                rows += decomposition_rows(view, d, t, ctx)
            for t in range(1, len(series)):
                rows += shapley_rows(series, t, d, ctx)
        elif d == "BRIDGE":
            for t in range(1, len(series)):
                rows += bridge_rows(series, t, ctx)
        else:
            for t in range(1, len(series)):
                rows += volmargin_rows(series, t, ctx)
    return sorted(rows, key=ValueRow.sort_key)


# ======================================================================================
# Presentation (section 14.3)
# ======================================================================================

# form -> (base decimals, multiplier, suffix, thousands separators)
_FORMS: Mapping[str, tuple[int, int, str, bool]] = {
    "ratio": (2, 100, "%", True),
    "points": (2, 100, "", True),
    "multiple": (2, 1, "x", True),
    "days": (1, 1, " giorni", True),
    "months": (1, 1, " mesi", True),
    "eur": (0, 1, " €", True),
    "count": (0, 1, "", False),
}


def _guard_rounding(scaled: Fraction) -> None:
    """Refuse a value within 1e-12 of a rounding midpoint without being on it (AR-15)."""
    frac_part = scaled - (scaled.numerator // scaled.denominator)
    distance = abs(frac_part - Fraction(1, 2))
    if 0 < distance < _GUARD:
        raise SpecError(f"value {float(scaled)} too close to a rounding midpoint")


def _guard_threshold(value: Fraction, threshold: Fraction) -> None:
    """Refuse a value within 1e-12 of a threshold without being on it (section 16.5)."""
    if 0 < abs(value - threshold) < _GUARD:
        raise SpecError(f"value {float(value)} too close to threshold {float(threshold)}")


def _group_thousands(n: int) -> str:
    s = str(n)
    parts = []
    while len(s) > 3:
        parts.append(s[-3:])
        s = s[:-3]
    parts.append(s)
    return ".".join(reversed(parts))


def _rounded(value: Fraction, form: str, decimals: int) -> int:
    _, mult, _, _ = _FORMS[form]
    scaled = value * mult * 10**decimals
    _guard_rounding(scaled)
    rounded: int = round(scaled)  # ROUND_HALF_EVEN on the exact value
    return rounded


def fmt(value: Fraction, form: str, sign: str, decimals: int | None = None) -> str:
    """Section 14.3. ``sign`` in {"always", "minus", "none"} (section 14.2)."""
    base, _, suffix, thousands = _FORMS[form]
    d = base if decimals is None else decimals
    n = _rounded(value, form, d)  # sign decided on the rounded, canonical value
    magnitude = abs(n)
    int_part, frac_part = divmod(magnitude, 10**d)
    text = _group_thousands(int_part) if thousands else str(int_part)
    if d:
        text += "," + str(frac_part).rjust(d, "0")
    prefix = ""
    if sign == "always":
        prefix = "+" if n > 0 else "-" if n < 0 else ""
    elif sign == "minus":
        prefix = "-" if n < 0 else ""
    return prefix + text + suffix


def disambiguation_decimals(a: Fraction, b: Fraction, form: str) -> int:
    """Section 14.3: decimals to present the pair so that different values look different."""
    d = _FORMS[form][0]
    if abs(a) == abs(b):
        return d
    while d < 10 and fmt(abs(a), form, "none", d) == fmt(abs(b), form, "none", d):
        d += 1
    return d


def fmt_date(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"


# ======================================================================================
# Policies (section 12)
# ======================================================================================


@dataclass(frozen=True)
class Param:
    name: str
    text: str
    unit: str
    kind: str
    source: str
    illustrative: bool

    @property
    def value(self) -> Fraction:
        return Fraction(self.text)

    def as_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.text,
            "unit": self.unit,
            "illustrative": self.illustrative,
            "provenance": {"kind": self.kind, "source": self.source},
        }


@dataclass(frozen=True)
class RulePolicy:
    enabled: bool
    severity: str | None
    param: Param | None
    subjects: tuple[tuple[str, Param], ...] = ()


@dataclass(frozen=True)
class Policy:
    ref_text: str  # {policy_ref} of section 14.1
    illustrative: bool
    rules: Mapping[str, RulePolicy]

    @property
    def disabled_rules(self) -> list[str]:
        return [r for r in RULE_ORDER if not self.rules[r].enabled]


_ILLUSTRATIVE_TABLE: Mapping[str, tuple[str, str | tuple[tuple[str, str], ...] | None]] = {
    "LIV-01": ("attention", "1.00"),
    "LIV-02": ("attention", "0.10"),
    "LIV-03": ("attention", "1.50"),
    "LIV-04": ("attention", "1.00"),
    "LIV-05": ("attention", "4.00"),
    "LIV-06": ("attention", "12"),
    "FAT-01": ("significant", None),
    "FAT-02": ("attention", None),
    "FAT-03": ("attention", None),
    "FAT-04": ("info", None),
    "DET-01": ("attention", "2"),
    "DET-02": ("attention", (("ROE", "3"), ("EBITDA_MARGIN", "3"), ("CURRENT_RATIO", "3"))),
    "DET-03": ("attention", (("REVENUE", "0.20"), ("EBITDA", "0.30"))),
    "DET-04": ("info", "0.03"),
    "COE-01": ("info", "0.20"),
    "COE-02": ("info", "0.20"),
    "COE-03": ("info", "30"),
    "COE-04": ("info", "30"),
    "COE-05": ("info", "30"),
}


def _illustrative_param(rule_id: str, text: str) -> Param:
    name, unit = RULE_PARAM[rule_id]
    return Param(name, text, unit, "forge_illustrative", ILLUSTRATIVE_SOURCE, True)


def illustrative_policy() -> Policy:
    """Section 12.3."""
    rules: dict[str, RulePolicy] = {}
    for rule_id, (severity, spec) in _ILLUSTRATIVE_TABLE.items():
        if spec is None:
            rules[rule_id] = RulePolicy(True, severity, None)
        elif isinstance(spec, str):
            rules[rule_id] = RulePolicy(True, severity, _illustrative_param(rule_id, spec))
        else:
            subjects = tuple((m, _illustrative_param(rule_id, v)) for m, v in spec)
            rules[rule_id] = RulePolicy(True, severity, None, subjects)
    return Policy(ILLUSTRATIVE_KEY, True, rules)


def _tenant_param(rule_id: str, name: str, data: Mapping[str, Any]) -> Param:
    expected_name, unit = RULE_PARAM[rule_id]
    if name != expected_name:
        raise SpecError(f"{rule_id}: unknown parameter {name}")
    kind = data["provenance"]["kind"]
    if kind not in {"client_policy", "sector_reference", "professional_judgement"}:
        raise RequestError("provenance_not_allowed")
    return Param(name, data["value"], unit, kind, data["provenance"]["source"], False)


def policy_from_json(data: Mapping[str, Any]) -> Policy:
    """A tenant policy in the form of section 12.2 (with ``name`` and ``version``)."""
    if data["rule_set"] != RULE_SET:
        raise RequestError("rule_set_mismatch")
    rules: dict[str, RulePolicy] = {}
    for rule_id in RULE_ORDER:
        if rule_id not in data["rules"]:
            raise RequestError("policy_incomplete")
        r = data["rules"][rule_id]
        if not r["enabled"]:
            rules[rule_id] = RulePolicy(False, None, None)
            continue
        if r["severity"] not in SEVERITIES:
            raise RequestError("invalid_severity")
        if rule_id in {"DET-02", "DET-03"}:
            subjects = tuple(
                (
                    s["metric"],
                    _tenant_param(
                        rule_id,
                        "k" if rule_id == "DET-02" else "p",
                        s["parameters"]["k" if rule_id == "DET-02" else "p"],
                    ),
                )
                for s in r["subjects"]
            )
            rules[rule_id] = RulePolicy(True, r["severity"], None, subjects)
        elif rule_id in RULE_PARAM:
            name = RULE_PARAM[rule_id][0]
            param = _tenant_param(rule_id, name, r["parameters"][name])
            rules[rule_id] = RulePolicy(True, r["severity"], param)
        else:
            rules[rule_id] = RulePolicy(True, r["severity"], None)
    unknown = set(data["rules"]) - set(RULE_ORDER)
    if unknown:
        raise RequestError("unknown_rule")
    ref_text = f"«{data['name']}» versione {data['version']}"
    return Policy(ref_text, False, rules)


# ======================================================================================
# Rules (section 13)
# ======================================================================================


@dataclass
class Outcome:
    """What a rule procedure determined (before warnings, policy marking and message)."""

    outcome: str
    groups: list[Group]
    read: list[tuple[View, str]]
    derived: list[tuple[str, Fraction]] = field(default_factory=list)
    body: str = ""
    param: Param | None = None


def _value_form(unit: str) -> str:
    return unit


def _v(view: View, metric_id: str, sign: str = "minus", decimals: int | None = None) -> str:
    """{valore}-like placeholder: engine value in the unit of the indicator."""
    m = view.metric(metric_id)
    return fmt(m.val(), _value_form(m.unit), sign, decimals)


def _has_blocking(groups: Iterable[Group]) -> bool:
    return any(g.code in BLOCKING for g in groups)


def _not_evaluable(groups: list[Group], read: list[tuple[View, str]]) -> Outcome:
    return Outcome(NOT_EVALUABLE, groups, read)


def _level_groups(
    view: View, metric_ids: Sequence[str]
) -> tuple[list[Group], list[tuple[View, str]]]:
    if view.blocked:
        return [Group("analysis_blocked", (tok_analysis(view),))], []
    groups = [g for mid in metric_ids for g in input_groups(view, mid)]
    return groups, [(view, mid) for mid in metric_ids]


def _pair_groups_rule(
    series: Sequence[View], t: int, metric_ids: Sequence[str]
) -> tuple[list[Group], list[tuple[View, str]]]:
    """Steps 1-3 and 5 of section 13.1 for a rule on t-1 and t (all reasons, unfiltered)."""
    cur = series[t]
    if t == 0:
        return [Group("insufficient_history", (tok_analysis(cur),))], []
    prev = series[t - 1]
    groups = [g for mid in metric_ids for g in pair_groups(prev, cur, mid, series=True)]
    read: list[tuple[View, str]] = []
    if not prev.blocked and not cur.blocked:
        read = [(v, mid) for mid in metric_ids for v in (prev, cur)]
    return groups, read


def rule_level(
    rule_id: str, metric_id: str, series: Sequence[View], t: int, rp: RulePolicy
) -> Outcome:
    """LIV-01 ... LIV-06 (section 13.2)."""
    view = series[t]
    groups, read = _level_groups(view, [metric_id])
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    param = rp.param
    assert param is not None
    value = view.metric(metric_id).val()
    _guard_threshold(value, param.value)
    if rule_id == "LIV-05":
        hit = value > param.value
        word = "superiore al massimo di" if hit else "non superiore al massimo di"
    else:
        hit = value < param.value
        word = "inferiore al minimo di" if hit else "non inferiore al minimo di"
    form = view.metric(metric_id).unit
    d = disambiguation_decimals(value, param.value, form)
    valore = fmt(value, form, "minus", d)
    soglia = fmt(param.value, param.unit, "minus", d)
    name = NAME_IT[metric_id]
    if rule_id == "LIV-04":
        name += f", variante {view.metric(metric_id).variant('dscr')}"
    body = f"{name}: {valore}, {word} {soglia}."
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, [], body, param)


def rule_fact(rule_id: str, series: Sequence[View], t: int) -> Outcome:
    """FAT-01 ... FAT-04 (section 13.3)."""
    view = series[t]
    metric_ids = {
        "FAT-01": ["EQUITY"],
        "FAT-02": ["EBITDA"],
        "FAT-03": ["CF_OPERATING"],
        "FAT-04": [
            "NET_INCOME",
            "CF_OPERATING",
        ],
    }[rule_id]
    groups, read = _level_groups(view, metric_ids)
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    if rule_id == "FAT-04":
        ni, cf = view.metric("NET_INCOME").val(), view.metric("CF_OPERATING").val()
        hit = ni > 0 and cf < 0
        vu, vf = _v(view, "NET_INCOME"), _v(view, "CF_OPERATING")
        nu, nf = NAME_IT["NET_INCOME"], NAME_IT["CF_OPERATING"]
        if hit:
            body = f"{nu}: {vu}, positivo; {nf} (rendiconto ricostruito): {vf}, negativo."
        else:
            body = (
                f"{nu}: {vu}; {nf} (rendiconto ricostruito): {vf}. La combinazione di utile "
                "positivo e flusso negativo non si verifica."
            )
        return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, [], body)
    metric_id = metric_ids[0]
    value = view.metric(metric_id).val()
    valore = _v(view, metric_id)
    name = NAME_IT[metric_id]
    if rule_id == "FAT-02":
        hit = value <= 0
        variant = view.metric("EBITDA").variant("ebitda")
        tail = "valore non positivo." if hit else "valore positivo."
        body = f"{name}, variante {variant}: {valore}, {tail}"
    else:
        hit = value < 0
        tail = "valore negativo." if hit else "valore non negativo."
        if rule_id == "FAT-03":
            name += " (rendiconto ricostruito, OIC 10, metodo indiretto)"
        body = f"{name}: {valore}, {tail}"
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, [], body)


def rule_det01(series: Sequence[View], t: int, rp: RulePolicy) -> Outcome:
    """DET-01, iterative (section 13.4)."""
    param = rp.param
    assert param is not None
    k = int(param.value)
    read: list[tuple[View, str]] = []
    losses: list[View] = []
    for j in range(k):
        s = t - j
        if s < 0:
            return _not_evaluable([Group("insufficient_history", (tok_analysis(series[t]),))], read)
        view = series[s]
        if view.blocked:
            return _not_evaluable([Group("analysis_blocked", (tok_analysis(view),))], read)
        read.append((view, "NET_INCOME"))
        m = view.metric("NET_INCOME")
        if m.status == NOT_COMPUTABLE:
            return _not_evaluable(input_groups(view, "NET_INCOME"), read)
        if m.val() >= 0:
            groups = [g for v, mid in read for g in input_groups(v, mid)]
            body = (
                f"{NAME_IT['NET_INCOME']}: non risultano {k} esercizi consecutivi in perdita fino "
                f"a questo esercizio; l'esercizio chiuso il {fmt_date(view.period_end)} non è in "
                f"perdita ({_v(view, 'NET_INCOME')})."
            )
            return Outcome(NOT_TRIGGERED, groups, read, [("DET-01.RUN", Fraction(j))], body, param)
        losses.append(view)
    groups = [g for v, mid in read for g in input_groups(v, mid)]
    elenco = "; ".join(f"{fmt_date(v.period_end)}: {_v(v, 'NET_INCOME')}" for v in reversed(losses))
    body = f"{NAME_IT['NET_INCOME']}: perdita in {k} esercizi consecutivi ({elenco})."
    return Outcome(TRIGGERED, groups, read, [("DET-01.RUN", Fraction(k))], body, param)


def rule_det02(series: Sequence[View], t: int, metric_id: str, param: Param) -> Outcome:
    """DET-02, iterative (section 13.4)."""
    if metric_id not in HIGHER_IS_FAVOURABLE and metric_id not in LOWER_IS_FAVOURABLE:
        raise RequestError("subject_not_allowed")
    k = int(param.value)
    warnings: list[Group] = []
    read: list[tuple[View, str]] = []
    deltas: list[tuple[int, Fraction]] = []
    for j in range(k):
        lo, hi = t - j - 1, t - j
        if lo < 0:
            return _not_evaluable(
                [Group("insufficient_history", (tok_analysis(series[t]),))], _dedup(read)
            )
        groups = delta_groups(series, hi, metric_id)
        if _has_blocking(groups):
            return _not_evaluable(groups, _dedup(read))
        read += [(series[lo], metric_id), (series[hi], metric_id)]
        warnings += groups
        delta = series[hi].metric(metric_id).val() - series[lo].metric(metric_id).val()
        deltas.append((hi, delta))
        if not worsening(metric_id, delta):
            body = (
                f"{NAME_IT[metric_id]}: le ultime {k} variazioni non sono tutte peggiorative; "
                f"la variazione dal {fmt_date(series[lo].period_end)} al "
                f"{fmt_date(series[hi].period_end)} non lo è "
                f"({_v(series[lo], metric_id)} → {_v(series[hi], metric_id)})."
            )
            return Outcome(
                NOT_TRIGGERED,
                warnings,
                _dedup(read),
                _det02_derived(metric_id, deltas),
                body,
                param,
            )
    elenco = "; ".join(
        f"{fmt_date(series[s].period_end)}: {_v(series[s], metric_id)}" for s in range(t - k, t + 1)
    )
    body = (
        f"{NAME_IT[metric_id]}: peggioramento, nel verso dichiarato dal rule set, in {k} "
        f"variazioni consecutive ({elenco})."
    )
    return Outcome(
        TRIGGERED, warnings, _dedup(read), _det02_derived(metric_id, deltas), body, param
    )


def _det02_derived(
    metric_id: str, deltas: list[tuple[int, Fraction]]
) -> list[tuple[str, Fraction]]:
    return [(f"DELTA_ABS:{metric_id}", d) for _, d in sorted(deltas)]


def _dedup(read: list[tuple[View, str]]) -> list[tuple[View, str]]:
    out: list[tuple[View, str]] = []
    for item in read:
        if all(item[0] is not o[0] or item[1] != o[1] for o in out):
            out.append(item)
    return out


def _non_positive_base(view: View, metric_id: str) -> list[Group]:
    m = view.metric(metric_id)
    if m.usable and m.val() <= 0:
        return [Group("non_positive_base", (tok_metric(metric_id, view),))]
    return []


def rule_det03(series: Sequence[View], t: int, metric_id: str, param: Param) -> Outcome:
    if metric_id not in DET03_SUBJECTS:
        raise RequestError("subject_not_allowed")
    groups, read = _pair_groups_rule(series, t, [metric_id])
    if t > 0 and not series[t - 1].blocked and not series[t].blocked:
        groups += _non_positive_base(series[t - 1], metric_id)
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    prev, cur = series[t - 1], series[t]
    v0, v1 = prev.metric(metric_id).val(), cur.metric(metric_id).val()
    rel = (v1 - v0) / v0
    unfavourable = -rel if metric_id in HIGHER_IS_FAVOURABLE else rel
    _guard_threshold(unfavourable, param.value)
    hit = unfavourable > param.value
    d = disambiguation_decimals(abs(rel), param.value, "ratio")
    tail = (
        f"la variazione sfavorevole supera il limite di {fmt(param.value, 'ratio', 'minus', d)}."
        if hit
        else "la variazione non supera, nel verso sfavorevole, il limite di "
        f"{fmt(param.value, 'ratio', 'minus', d)}."
    )
    body = (
        f"{NAME_IT[metric_id]}: variazione del {fmt(rel, 'ratio', 'always', d)} rispetto "
        f"all'esercizio precedente ({_v(prev, metric_id)} → {_v(cur, metric_id)}); {tail}"
    )
    derived = [(f"DELTA_REL:{metric_id}", rel)]
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, derived, body, param)


def rule_det04(series: Sequence[View], t: int, param: Param) -> Outcome:
    metric_id = "EBITDA_MARGIN"
    groups, read = _pair_groups_rule(series, t, [metric_id])
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    prev, cur = series[t - 1], series[t]
    m0, m1 = prev.metric(metric_id).val(), cur.metric(metric_id).val()
    decline = m0 - m1
    _guard_threshold(decline, param.value)
    hit = decline > param.value
    d = disambiguation_decimals(decline, param.value, "points")
    soglia_pp = fmt(param.value, "points", "none", d)
    values = f"({_v(prev, metric_id)} → {_v(cur, metric_id)})"
    name = NAME_IT[metric_id]
    if hit:
        body = (
            f"{name}: calo di {fmt(decline, 'points', 'none', d)} punti percentuali {values}, "
            f"oltre il limite di {soglia_pp} punti."
        )
    else:
        body = (
            f"{name}: variazione di {fmt(m1 - m0, 'points', 'always', d)} punti percentuali "
            f"{values}, entro il limite di {soglia_pp} punti di calo."
        )
    derived = [("DET-04.DECLINE", decline)]
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, derived, body, param)


def rule_coe_growth(rule_id: str, series: Sequence[View], t: int, param: Param) -> Outcome:
    """COE-01, COE-02 (section 13.5)."""
    x_id = "TRADE_RECEIVABLES" if rule_id == "COE-01" else "INVENTORIES"
    groups, read = _pair_groups_rule(series, t, [x_id, "REVENUE"])
    if t > 0 and not series[t - 1].blocked and not series[t].blocked:
        groups += _non_positive_base(series[t - 1], x_id)
        groups += _non_positive_base(series[t - 1], "REVENUE")
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    prev, cur = series[t - 1], series[t]
    if rule_id == "COE-01":
        groups += _vat_warning(prev, cur)
    x0, x1 = prev.metric(x_id).val(), cur.metric(x_id).val()
    r0, r1 = prev.metric("REVENUE").val(), cur.metric("REVENUE").val()
    g_x = (x1 - x0) / x0
    g_r = (r1 - r0) / r0
    gap = g_x - g_r
    _guard_threshold(gap, param.value)
    hit = gap > param.value
    d = disambiguation_decimals(gap, param.value, "points")
    verb = "supera" if hit else "non supera"
    body = (
        f"{NAME_IT[x_id]}: {fmt(g_x, 'ratio', 'always')}; {NAME_IT['REVENUE']}: "
        f"{fmt(g_r, 'ratio', 'always')}. La differenza di {fmt(gap, 'points', 'always', d)} punti "
        f"percentuali {verb} il limite di {fmt(param.value, 'points', 'none', d)} punti."
    )
    derived = [(f"g_{x_id}", g_x), ("g_REVENUE", g_r), (f"{rule_id}.GAP", gap)]
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, derived, body, param)


def _vat_param(view: View) -> Fraction | None:
    for item in view.metric("DSO").inputs:
        if item.ref == "param:vat_rate" and item.period == "current":
            return item.value  # null = absent (V-09)
    return None


def _vat_warning(prev: View, cur: View) -> list[Group]:
    """COE-01 auxiliary input (section 13.5, AR-18): never blocking."""
    a, b = _vat_param(prev), _vat_param(cur)
    if a != b:
        return [
            Group(
                "parameter_differs",
                (tok_metric("DSO", prev), tok_metric("DSO", cur), "param:vat_rate"),
            )
        ]
    return []


def rule_coe_days(rule_id: str, series: Sequence[View], t: int, param: Param) -> Outcome:
    """COE-03, COE-04, COE-05 (section 13.5)."""
    metric_id = {"COE-03": "DSO", "COE-04": "DIO", "COE-05": "DPO"}[rule_id]
    groups, read = _pair_groups_rule(series, t, [metric_id])
    if _has_blocking(groups):
        return _not_evaluable(groups, read)
    prev, cur = series[t - 1], series[t]
    delta = cur.metric(metric_id).val() - prev.metric(metric_id).val()
    _guard_threshold(abs(delta), param.value)
    hit = abs(delta) > param.value
    d = disambiguation_decimals(delta, param.value, "days")
    verb = "superiore" if hit else "non superiore"
    body = (
        f"{NAME_IT[metric_id]}: da {_v(prev, metric_id)} a {_v(cur, metric_id)} "
        f"({fmt(delta, 'days', 'always', d)}), variazione {verb} a "
        f"{fmt(param.value, 'days', 'minus', d)}."
    )
    derived = [(f"DELTA_ABS:{metric_id}", delta)]
    return Outcome(TRIGGERED if hit else NOT_TRIGGERED, groups, read, derived, body, param)


LEVEL_METRIC: Mapping[str, str] = {
    "LIV-01": "CURRENT_RATIO",
    "LIV-02": "EQUITY_RATIO",
    "LIV-03": "ICR",
    "LIV-04": "DSCR",
    "LIV-05": "PFN_EBITDA",
    "LIV-06": "CASH_RUNWAY",
}


def rule_declared(rule_id: str, subject: str | None) -> tuple[str, ...]:
    """Appendix A.2 metrics in order, auxiliary inputs last (section 4.6)."""
    table: Mapping[str, tuple[str, ...]] = {
        "FAT-01": ("EQUITY",),
        "FAT-02": ("EBITDA",),
        "FAT-03": ("CF_OPERATING",),
        "FAT-04": ("NET_INCOME", "CF_OPERATING"),
        "DET-01": ("NET_INCOME",),
        "DET-04": ("EBITDA_MARGIN",),
        "COE-01": ("TRADE_RECEIVABLES", "REVENUE", "DSO"),
        "COE-02": ("INVENTORIES", "REVENUE"),
        "COE-03": ("DSO",),
        "COE-04": ("DIO",),
        "COE-05": ("DPO",),
    }
    if rule_id in LEVEL_METRIC:
        return (LEVEL_METRIC[rule_id],)
    if rule_id in {"DET-02", "DET-03"}:
        assert subject is not None
        return (subject,)
    return table[rule_id]


def evaluate(
    rule_id: str,
    subject: str | None,
    param: Param | None,
    series: Sequence[View],
    t: int,
    rp: RulePolicy,
) -> Outcome:
    if rule_id in LEVEL_METRIC:
        return rule_level(rule_id, LEVEL_METRIC[rule_id], series, t, rp)
    if rule_id.startswith("FAT"):
        return rule_fact(rule_id, series, t)
    if rule_id == "DET-01":
        return rule_det01(series, t, rp)
    assert param is not None
    if rule_id == "DET-02":
        assert subject is not None
        return rule_det02(series, t, subject, param)
    if rule_id == "DET-03":
        assert subject is not None
        return rule_det03(series, t, subject, param)
    if rule_id == "DET-04":
        return rule_det04(series, t, param)
    if rule_id in {"COE-01", "COE-02"}:
        return rule_coe_growth(rule_id, series, t, param)
    return rule_coe_days(rule_id, series, t, param)


def message(
    rule_id: str, view: View, outcome: Outcome, reasons: Sequence[Reason], policy: Policy
) -> str:
    """Section 14.1 and appendix B."""
    prefix = f"[{rule_id} v{RULE_VERSION} · {RULE_SET}] "
    head = f"Esercizio chiuso il {fmt_date(view.period_end)}. "
    if outcome.outcome == NOT_EVALUABLE:
        motivi = " ".join(r.message for r in reasons)
        body = f"La regola «{RULE_NAME_IT[rule_id]}» non è valutabile. Motivi: {motivi}"
        if not motivi.endswith("."):
            body += "."
        return prefix + head + body
    tail = ""
    if outcome.param is not None:
        label = PROVENANCE_LABEL[outcome.param.kind]
        tail = f" Parametro dalla policy {policy.ref_text} ({label})."
    suffix = ""
    if any(r.code == "illustrative_policy" for r in reasons):
        suffix = " " + RS_MESSAGE["illustrative_policy"]
    return prefix + head + outcome.body + tail + suffix


def evaluation_json(
    rule_id: str,
    subject: str | None,
    series: Sequence[View],
    t: int,
    outcome: Outcome,
    rp: RulePolicy,
    param: Param | None,
    policy: Policy,
) -> dict[str, Any]:
    view = series[t]
    groups = list(outcome.groups)
    if outcome.outcome != NOT_EVALUABLE and policy.illustrative:
        groups.append(Group("illustrative_policy", ()))
    declared = rule_declared(rule_id, subject)
    ctx = series_ctx(series, declared)
    blocking, reasons = finalize(groups, ctx)
    if blocking != (outcome.outcome == NOT_EVALUABLE):
        raise SpecError(f"{rule_id}: outcome and reasons disagree")
    read = sorted(
        _dedup(outcome.read),
        key=lambda item: (declared.index(item[1]), ctx.positions[item[0].analysis_id]),
    )
    template = (
        "common.not_evaluable.v1"
        if outcome.outcome == NOT_EVALUABLE
        else f"{rule_id}.{outcome.outcome}.v{RULE_VERSION}"
    )
    params: list[Param] = [param] if param is not None else []
    return {
        "rule_id": rule_id,
        "rule_version": RULE_VERSION,
        "rule_set": RULE_SET,
        "subject": subject,
        "entity_id": view.entity_id,
        "analysis_id": view.analysis_id,
        "period_end": view.period_end.isoformat(),
        "outcome": outcome.outcome,
        "severity": rp.severity if outcome.outcome == TRIGGERED else None,
        "inputs": [
            {
                "analysis_id": v.analysis_id,
                "metric_id": mid,
                "period_end": v.period_end.isoformat(),
                "status": v.metric(mid).status,
                "value_exact": v.metric(mid).text,
            }
            for v, mid in read
        ],
        "derived": []
        if outcome.outcome == NOT_EVALUABLE
        else [
            {"id": name, "value": format_value(x), "value_fraction": _fraction_text(x)}
            for name, x in outcome.derived
        ],
        "parameters": [p.as_json() for p in params],
        "reasons": [r.as_json() for r in reasons],
        "template_id": template,
        "message_it": message(rule_id, view, outcome, reasons, policy),
    }


def run_alerts(views: Sequence[View], policy: Policy) -> dict[str, Any]:
    series = validate_series(views, minimum=1)
    evaluations: list[dict[str, Any]] = []
    for rule_id in RULE_ORDER:
        rp = policy.rules[rule_id]
        if not rp.enabled:
            continue
        subjects: Sequence[tuple[str | None, Param | None]]
        if rule_id in {"DET-02", "DET-03"}:
            subjects = [(m, p) for m, p in rp.subjects]
        else:
            subjects = [(None, rp.param)]
        for subject, param in subjects:
            for t in range(len(series)):
                outcome = evaluate(rule_id, subject, param, series, t, rp)
                evaluations.append(
                    evaluation_json(rule_id, subject, series, t, outcome, rp, param, policy)
                )
    return {"disabled_rules": policy.disabled_rules, "evaluations": evaluations}


# ======================================================================================
# Fixture driver (section 16.4)
# ======================================================================================


def load_fixture_views(fixture: Mapping[str, Any]) -> dict[str, View]:
    formula_set = fixture["formula_set"]
    return {a["analysis_id"]: view_from_json(a, formula_set) for a in fixture["analyses"]}


def run_request(fixture: Mapping[str, Any], request: Mapping[str, Any]) -> dict[str, Any]:
    """Expected output of one request of a fixture."""
    views = load_fixture_views(fixture)
    try:
        selected = [views[a] for a in request["analysis_ids"]]
    except KeyError:
        raise RequestError("analysis_not_found") from None
    kind = request["kind"]
    out: dict[str, Any] = {"request_id": request["request_id"], "kind": kind}
    if kind == "trend":
        out["values"] = [r.as_json() for r in run_trend(selected, request["metrics"])]
    elif kind == "decomposition":
        rows = run_decomposition(selected, request["decompositions"])
        out["values"] = [r.as_json() for r in rows]
    elif kind == "entity_comparison":
        rows = run_comparison(selected, request["metrics"], request["reference_entity_id"])
        out["values"] = [r.as_json() for r in rows]
    elif kind == "alert_evaluation":
        out.update(run_alerts(selected, resolve_policy(fixture, request["policy"])))
    else:
        raise RequestError("unknown_kind")
    return out


def resolve_policy(fixture: Mapping[str, Any], ref: Mapping[str, Any]) -> Policy:
    if ref.get("key") == ILLUSTRATIVE_KEY:
        return illustrative_policy()
    for p in fixture.get("policies", []):
        if p["id"] == ref.get("id") and p["version"] == ref.get("version"):
            return policy_from_json(p)
    raise RequestError("policy_not_found")
