"""Reason codes, canonical ``ref`` tokens and the ordering of reasons (RULES §4.3 - §4.7).

A reason is ``{code, source, ref, message}``. Engine reasons are copied unchanged (``code``,
``message``) with ``source = engine`` and the ``ref`` of the rs reason that introduces them
(``input_not_computable`` or ``input_warning``); they follow it immediately and are removed
with it. Internally an rs reason and the engine reasons it introduces form a ``ReasonGroup``.

``finalize`` applies, in order:

1. the filter of §4.4.1 - 4: ``insufficient_history`` alone; else every ``analysis_blocked``
   alone; else every blocking reason; else the warnings;
2. the single ordering rule of §4.4.5 (code rank, position of the first ``metric:`` token's
   indicator among the declared inputs, tuple of the positions of the analyses of the
   tokens), with a stable sort;
3. the de-duplication of §4.4.6 on the quadruple of the rs reason.

The result does not depend on the order in which the groups were collected, except for
groups that tie on the whole key, which never happens for the groups this package builds.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

from forge.finance.engine.model import Reason
from forge.finance.intelligence.errors import InvariantViolation

Source = Literal["intelligence", "engine"]


class ReasonCode(StrEnum):
    INSUFFICIENT_HISTORY = "insufficient_history"
    ANALYSIS_BLOCKED = "analysis_blocked"
    VARIANT_MISMATCH = "variant_mismatch"
    PERIOD_LENGTH_DIFFERS = "period_length_differs"
    INPUT_NOT_COMPUTABLE = "input_not_computable"
    INPUT_NOT_INTERPRETABLE = "input_not_interpretable"
    NON_POSITIVE_BASE = "non_positive_base"
    ZERO_DENOMINATOR = "zero_denominator"
    INSUFFICIENT_MEMBERS = "insufficient_members"
    PARAMETER_DIFFERS = "parameter_differs"
    PRIOR_SNAPSHOT_DIFFERS = "prior_snapshot_differs"
    INPUT_WARNING = "input_warning"
    SIGN_NOT_INTERPRETABLE = "sign_not_interpretable"
    MEMBERS_EXCLUDED = "members_excluded"
    PERIOD_DIFFERS = "period_differs"
    ILLUSTRATIVE_POLICY = "illustrative_policy"


class ReasonKind(StrEnum):
    BLOCKING = "B"
    WARNING = "W"


@dataclass(frozen=True)
class ReasonSpec:
    code: ReasonCode
    kind: ReasonKind
    message: str


_B, _W = ReasonKind.BLOCKING, ReasonKind.WARNING
_RC = ReasonCode

REASON_SPECS: Final = (
    ReasonSpec(
        _RC.INSUFFICIENT_HISTORY,
        _B,
        "La serie richiesta non contiene abbastanza esercizi precedenti consecutivi.",
    ),
    ReasonSpec(
        _RC.ANALYSIS_BLOCKED,
        _B,
        "L'analisi dell'esercizio ha errori bloccanti di validazione: nessun valore è disponibile.",
    ),
    ReasonSpec(
        _RC.VARIANT_MISMATCH,
        _B,
        "Le varianti di calcolo dell'indicatore differiscono tra gli esercizi "
        "o le aziende confrontati.",
    ),
    ReasonSpec(
        _RC.PERIOD_LENGTH_DIFFERS,
        _B,
        "I periodi confrontati hanno durata diversa: i flussi non sono confrontabili.",
    ),
    ReasonSpec(_RC.INPUT_NOT_COMPUTABLE, _B, "Dato di input non calcolabile dal motore."),
    ReasonSpec(
        _RC.INPUT_NOT_INTERPRETABLE,
        _B,
        "Il valore dell'indicatore è calcolato ma non è interpretabile come multiplo.",
    ),
    ReasonSpec(_RC.NON_POSITIVE_BASE, _B, "La base della variazione relativa non è positiva."),
    ReasonSpec(_RC.ZERO_DENOMINATOR, _B, "Un denominatore della scomposizione è pari a zero."),
    ReasonSpec(
        _RC.INSUFFICIENT_MEMBERS,
        _B,
        "Meno di due aziende del gruppo hanno un valore calcolabile.",
    ),
    ReasonSpec(
        _RC.PARAMETER_DIFFERS,
        _W,
        "I parametri di metodo dichiarati per il calcolo differiscono tra le analisi confrontate.",
    ),
    ReasonSpec(
        _RC.PRIOR_SNAPSHOT_DIFFERS,
        _W,
        "L'analisi dell'esercizio usa una versione del bilancio precedente diversa da quella "
        "dell'analisi di quell'esercizio.",
    ),
    ReasonSpec(_RC.INPUT_WARNING, _W, "L'indicatore di input ha un avviso del motore."),
    ReasonSpec(
        _RC.SIGN_NOT_INTERPRETABLE,
        _W,
        "Utile ante imposte o EBIT negativi: i fattori sono calcolati ma il loro significato "
        "economico non è quello abituale.",
    ),
    ReasonSpec(
        _RC.MEMBERS_EXCLUDED,
        _W,
        "Alcune aziende del gruppo non hanno un valore calcolabile e sono escluse dalla mediana.",
    ),
    ReasonSpec(
        _RC.PERIOD_DIFFERS,
        _W,
        "Le aziende confrontate hanno esercizi con date di chiusura diverse.",
    ),
    ReasonSpec(
        _RC.ILLUSTRATIVE_POLICY,
        _W,
        "Policy illustrativa Forge: soglie e severità non derivano da norme, principi "
        "contabili o studi.",
    ),
)
"""In rank order: §4.4.1, §4.4.2, then the blocking codes of §4.4.3, then the warnings of
§4.4.4 (the rank is the position in this tuple)."""

SPECS: Final = MappingProxyType({spec.code: spec for spec in REASON_SPECS})
RANK: Final = MappingProxyType({spec.code: rank for rank, spec in enumerate(REASON_SPECS)})
EMPTY_REF_CODES: Final = frozenset({_RC.INSUFFICIENT_MEMBERS, _RC.ILLUSTRATIVE_POLICY})

# --- canonical ref tokens (RULES §4.5) ----------------------------------------------------
METRIC_PREFIX: Final = "metric:"
RESULT_PREFIX: Final = "result:"
ANALYSIS_PREFIX: Final = "analysis:"
ENTITY_PREFIX: Final = "entity:"
PARAM_PREFIX: Final = "param:"
TOKEN_FORMATS: Final = (
    "metric:<metric_id>@<analysis_id>",
    "result:<result_id>@<analysis_id>",
    "analysis:<analysis_id>",
    "entity:<entity_id>",
    "param:<nome>",
)


def metric_token(metric_id: str, analysis_id: str) -> str:
    return f"{METRIC_PREFIX}{metric_id}@{analysis_id}"


def result_token(result_id: str, analysis_id: str) -> str:
    return f"{RESULT_PREFIX}{result_id}@{analysis_id}"


def analysis_token(analysis_id: str) -> str:
    return f"{ANALYSIS_PREFIX}{analysis_id}"


def entity_token(entity_id: str) -> str:
    return f"{ENTITY_PREFIX}{entity_id}"


def param_token(name: str) -> str:
    return f"{PARAM_PREFIX}{name}"


@dataclass(frozen=True)
class IntelligenceReason:
    code: str
    source: Source
    ref: tuple[str, ...]
    message: str

    def as_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "source": self.source,
            "ref": list(self.ref),
            "message": self.message,
        }


@dataclass(frozen=True)
class ReasonGroup:
    """An rs reason followed by the engine reasons it introduces (RULES §4.3)."""

    reason: IntelligenceReason
    engine: tuple[IntelligenceReason, ...] = ()

    @property
    def code(self) -> ReasonCode:
        return ReasonCode(self.reason.code)

    @property
    def blocking(self) -> bool:
        return SPECS[self.code].kind is ReasonKind.BLOCKING


def reason(code: ReasonCode, ref: Sequence[str], engine: Iterable[Reason] = ()) -> ReasonGroup:
    """An rs reason with its registry message; engine reasons get the same ``ref``."""
    tokens = tuple(ref)
    if not tokens and code not in EMPTY_REF_CODES:
        raise InvariantViolation("empty ref")
    return ReasonGroup(
        IntelligenceReason(code.value, "intelligence", tokens, SPECS[code].message),
        tuple(IntelligenceReason(r.code, "engine", tokens, r.message) for r in engine),
    )


@dataclass(frozen=True)
class OrderingContext:
    """What the ordering key of §4.4.5 needs for one result.

    ``positions`` maps an analysis id to its index in the series (chronological) or in the
    request (entity comparison); ``entity_positions`` maps an entity id to the index of its
    analysis in the request (used for ``entity:`` tokens)."""

    declared_inputs: tuple[str, ...]
    positions: Mapping[str, int]
    entity_positions: Mapping[str, int] = MappingProxyType({})


def _token_position(token: str, ctx: OrderingContext) -> int | None:
    if token.startswith((METRIC_PREFIX, RESULT_PREFIX)):
        _, _, analysis_id = token.partition("@")
        return ctx.positions[analysis_id]
    if token.startswith(ANALYSIS_PREFIX):
        return ctx.positions[token.removeprefix(ANALYSIS_PREFIX)]
    if token.startswith(ENTITY_PREFIX):
        return ctx.entity_positions[token.removeprefix(ENTITY_PREFIX)]
    return None  # param: tokens have no analysis


def sort_key(group: ReasonGroup, ctx: OrderingContext) -> tuple[int, int, tuple[int, ...]]:
    """RULES §4.4.5: (code rank, declared input position, chronological tuple)."""
    ref = group.reason.ref
    input_position = 0
    for token in ref:
        if token.startswith(METRIC_PREFIX):
            metric_id = token.removeprefix(METRIC_PREFIX).partition("@")[0]
            if metric_id not in ctx.declared_inputs:
                raise InvariantViolation("reason on an undeclared input")
            input_position = ctx.declared_inputs.index(metric_id)
            break
    chronological = tuple(
        position for token in ref if (position := _token_position(token, ctx)) is not None
    )
    return RANK[group.code], input_position, chronological


def select(groups: Iterable[ReasonGroup]) -> list[ReasonGroup]:
    """RULES §4.4.1 - 4: keep only the reasons that survive the precedence filter."""
    collected = list(groups)
    history = [g for g in collected if g.code is ReasonCode.INSUFFICIENT_HISTORY]
    if history:
        return history
    blocked = [g for g in collected if g.code is ReasonCode.ANALYSIS_BLOCKED]
    if blocked:
        return blocked
    blocking = [g for g in collected if g.blocking]
    return blocking or collected


@dataclass(frozen=True)
class Outcome:
    blocked: bool
    reasons: tuple[IntelligenceReason, ...]


def finalize(groups: Iterable[ReasonGroup], ctx: OrderingContext) -> Outcome:
    """Filter, order and de-duplicate the reasons of one result (RULES §4.4)."""
    kept = sorted(select(groups), key=lambda g: sort_key(g, ctx))
    seen: set[IntelligenceReason] = set()
    flat: list[IntelligenceReason] = []
    is_blocked = False
    for group in kept:
        if group.reason in seen:
            continue
        seen.add(group.reason)
        is_blocked = is_blocked or group.blocking
        flat.append(group.reason)
        flat.extend(group.engine)
    return Outcome(is_blocked, tuple(flat))
