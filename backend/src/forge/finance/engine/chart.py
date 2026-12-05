"""Canonical chart of accounts (Italian civil code schedules) — CONTRACT for fs-1.0.0.

Sources [F]: art. 2424 (stato patrimoniale), art. 2425 (conto economico), art. 2435-bis
(bilancio abbreviato), art. 2435-ter (micro-imprese) c.c., as amended by D.Lgs. 139/2015.

Structure: a DAG of nodes. A node's value is the weighted sum of its children. Receivables
(C.II.x) and payables (D.x) are split into ``.E`` (esigibili entro l'esercizio successivo)
and ``.O`` (oltre) leaves; the memo nodes ``SP.C.II.OLTRE`` and ``SP.P.D.OLTRE`` sum the
``.O`` leaves and are not part of any total.

Sign convention: every line is stored **as presented in the schedule** (costs, interest,
taxes and write-downs as positive amounts). Weights apply the arithmetic of the schedule
(e.g. CE.AB = CE.A - CE.B). Lines that can legitimately be negative are listed in
``MAY_BE_NEGATIVE``.

Pure data module: no I/O, no float.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class Schema(StrEnum):
    ORDINARIO = "ordinario"  # art. 2424/2425
    ABBREVIATO = "abbreviato"  # art. 2435-bis
    MICRO = "micro"  # art. 2435-ter (uses the abbreviated schedules)


@dataclass(frozen=True)
class Node:
    code: str
    label: str
    children: tuple[tuple[str, int], ...] = ()  # (child code, weight +1/-1)
    memo: bool = False  # memo nodes are not children of any total

    @property
    def is_leaf(self) -> bool:
        return not self.children


_nodes: dict[str, Node] = {}


def _add(
    code: str, label: str, children: tuple[tuple[str, int], ...] = (), *, memo: bool = False
) -> None:
    if code in _nodes:
        raise ValueError(f"duplicate canonical code {code}")
    _nodes[code] = Node(code, label, children, memo)


def _sum(*codes: str) -> tuple[tuple[str, int], ...]:
    return tuple((c, 1) for c in codes)


def _split(code: str, label: str) -> str:
    """A receivable/payable line with entro (.E) and oltre (.O) leaves."""
    _add(f"{code}.E", f"{label} — esigibili entro l'esercizio successivo")
    _add(f"{code}.O", f"{label} — esigibili oltre l'esercizio successivo")
    _add(code, label, _sum(f"{code}.E", f"{code}.O"))
    return code


def _leaves(prefix: str, items: list[tuple[str, str]]) -> list[str]:
    codes = []
    for suffix, label in items:
        code = f"{prefix}.{suffix}"
        _add(code, label)
        codes.append(code)
    return codes


_GROUP = [
    ("a", "imprese controllate"),
    ("b", "imprese collegate"),
    ("c", "imprese controllanti"),
    ("d", "imprese sottoposte al controllo delle controllanti"),
    ("dbis", "altre imprese / altri"),
]

# --- STATO PATRIMONIALE — ATTIVO (art. 2424) -----------------------------------------
_add("SP.A", "Crediti verso soci per versamenti ancora dovuti")

bi = _leaves(
    "SP.B.I",
    [
        ("1", "Costi di impianto e di ampliamento"),
        ("2", "Costi di sviluppo"),
        ("3", "Diritti di brevetto industriale e di utilizzazione delle opere dell'ingegno"),
        ("4", "Concessioni, licenze, marchi e diritti simili"),
        ("5", "Avviamento"),
        ("6", "Immobilizzazioni immateriali in corso e acconti"),
        ("7", "Altre immobilizzazioni immateriali"),
    ],
)
_add("SP.B.I", "Immobilizzazioni immateriali", _sum(*bi))
bii = _leaves(
    "SP.B.II",
    [
        ("1", "Terreni e fabbricati"),
        ("2", "Impianti e macchinario"),
        ("3", "Attrezzature industriali e commerciali"),
        ("4", "Altri beni"),
        ("5", "Immobilizzazioni materiali in corso e acconti"),
    ],
)
_add("SP.B.II", "Immobilizzazioni materiali", _sum(*bii))
b3_1 = _leaves("SP.B.III.1", [(s, f"Partecipazioni in {lab}") for s, lab in _GROUP])
_add("SP.B.III.1", "Partecipazioni", _sum(*b3_1))
b3_2 = _leaves("SP.B.III.2", [(s, f"Crediti immobilizzati verso {lab}") for s, lab in _GROUP])
_add("SP.B.III.2", "Crediti immobilizzati", _sum(*b3_2))
_add("SP.B.III.3", "Altri titoli immobilizzati")
_add("SP.B.III.4", "Strumenti finanziari derivati attivi (immobilizzati)")
_add(
    "SP.B.III",
    "Immobilizzazioni finanziarie",
    _sum("SP.B.III.1", "SP.B.III.2", "SP.B.III.3", "SP.B.III.4"),
)
_add("SP.B", "Immobilizzazioni", _sum("SP.B.I", "SP.B.II", "SP.B.III"))

ci = _leaves(
    "SP.C.I",
    [
        ("1", "Materie prime, sussidiarie e di consumo"),
        ("2", "Prodotti in corso di lavorazione e semilavorati"),
        ("3", "Lavori in corso su ordinazione"),
        ("4", "Prodotti finiti e merci"),
        ("5", "Acconti (rimanenze)"),
    ],
)
_add("SP.C.I", "Rimanenze", _sum(*ci))
C2_ITEMS = [
    ("1", "Crediti verso clienti"),
    ("2", "Crediti verso imprese controllate"),
    ("3", "Crediti verso imprese collegate"),
    ("4", "Crediti verso controllanti"),
    ("5", "Crediti verso imprese sottoposte al controllo delle controllanti"),
    ("5bis", "Crediti tributari"),
    ("5ter", "Imposte anticipate"),
    ("5quater", "Crediti verso altri"),
]
cii = [_split(f"SP.C.II.{s}", lab) for s, lab in C2_ITEMS]
_add("SP.C.II", "Crediti (attivo circolante)", _sum(*cii))
_add(
    "SP.C.II.OLTRE",
    "Crediti esigibili oltre l'esercizio successivo (memo)",
    _sum(*(f"{c}.O" for c in cii)),
    memo=True,
)
ciii = _leaves(
    "SP.C.III",
    [
        ("1", "Partecipazioni in imprese controllate (non immobilizzate)"),
        ("2", "Partecipazioni in imprese collegate (non immobilizzate)"),
        ("3", "Partecipazioni in imprese controllanti (non immobilizzate)"),
        ("3bis", "Partecipazioni in imprese sottoposte al controllo delle controllanti"),
        ("4", "Altre partecipazioni (non immobilizzate)"),
        ("5", "Strumenti finanziari derivati attivi (circolante)"),
        ("6", "Altri titoli (non immobilizzati)"),
    ],
)
_add("SP.C.III", "Attività finanziarie che non costituiscono immobilizzazioni", _sum(*ciii))
civ = _leaves(
    "SP.C.IV",
    [
        ("1", "Depositi bancari e postali"),
        ("2", "Assegni"),
        ("3", "Danaro e valori in cassa"),
    ],
)
_add("SP.C.IV", "Disponibilità liquide", _sum(*civ))
_add("SP.C", "Attivo circolante", _sum("SP.C.I", "SP.C.II", "SP.C.III", "SP.C.IV"))
_add("SP.D", "Ratei e risconti attivi")
_add("SP.TOT_ATTIVO", "Totale attivo", _sum("SP.A", "SP.B", "SP.C", "SP.D"))

# --- STATO PATRIMONIALE — PASSIVO (art. 2424) ----------------------------------------
pa = _leaves(
    "SP.P.A",
    [
        ("I", "Capitale"),
        ("II", "Riserva da soprapprezzo delle azioni"),
        ("III", "Riserve di rivalutazione"),
        ("IV", "Riserva legale"),
        ("V", "Riserve statutarie"),
        ("VI", "Altre riserve"),
        ("VII", "Riserva per operazioni di copertura dei flussi finanziari attesi"),
        ("VIII", "Utili (perdite) portati a nuovo"),
        ("IX", "Utile (perdita) dell'esercizio"),
        ("X", "Riserva negativa per azioni proprie in portafoglio"),
    ],
)
_add("SP.P.A", "Patrimonio netto", _sum(*pa))
pb = _leaves(
    "SP.P.B",
    [
        ("1", "Fondi per trattamento di quiescenza e obblighi simili"),
        ("2", "Fondi per imposte, anche differite"),
        ("3", "Strumenti finanziari derivati passivi"),
        ("4", "Altri fondi per rischi e oneri"),
    ],
)
_add("SP.P.B", "Fondi per rischi e oneri", _sum(*pb))
_add("SP.P.C", "Trattamento di fine rapporto di lavoro subordinato")
D_ITEMS = [
    ("1", "Obbligazioni"),
    ("2", "Obbligazioni convertibili"),
    ("3", "Debiti verso soci per finanziamenti"),
    ("4", "Debiti verso banche"),
    ("5", "Debiti verso altri finanziatori"),
    ("6", "Acconti"),
    ("7", "Debiti verso fornitori"),
    ("8", "Debiti rappresentati da titoli di credito"),
    ("9", "Debiti verso imprese controllate"),
    ("10", "Debiti verso imprese collegate"),
    ("11", "Debiti verso controllanti"),
    ("11bis", "Debiti verso imprese sottoposte al controllo delle controllanti"),
    ("12", "Debiti tributari"),
    ("13", "Debiti verso istituti di previdenza e di sicurezza sociale"),
    ("14", "Altri debiti"),
]
pd = [_split(f"SP.P.D.{s}", lab) for s, lab in D_ITEMS]
_add("SP.P.D", "Debiti", _sum(*pd))
_add(
    "SP.P.D.OLTRE",
    "Debiti esigibili oltre l'esercizio successivo (memo)",
    _sum(*(f"{c}.O" for c in pd)),
    memo=True,
)
_add("SP.P.E", "Ratei e risconti passivi")
_add(
    "SP.TOT_PASSIVO",
    "Totale passivo e patrimonio netto",
    _sum("SP.P.A", "SP.P.B", "SP.P.C", "SP.P.D", "SP.P.E"),
)

# --- CONTO ECONOMICO (art. 2425) ------------------------------------------------------
cea = _leaves(
    "CE.A",
    [
        ("1", "Ricavi delle vendite e delle prestazioni"),
        (
            "2",
            "Variazioni delle rimanenze di prodotti in corso di lavorazione, semilavorati e finiti",
        ),
        ("3", "Variazioni dei lavori in corso su ordinazione"),
        ("4", "Incrementi di immobilizzazioni per lavori interni"),
        ("5", "Altri ricavi e proventi"),
    ],
)
_add("CE.A", "Valore della produzione", _sum(*cea))
_add("CE.B.6", "Costi per materie prime, sussidiarie, di consumo e di merci")
_add("CE.B.7", "Costi per servizi")
_add("CE.B.8", "Costi per godimento di beni di terzi")
b9 = _leaves(
    "CE.B.9",
    [
        ("a", "Salari e stipendi"),
        ("b", "Oneri sociali"),
        ("c", "Trattamento di fine rapporto"),
        ("d", "Trattamento di quiescenza e simili"),
        ("e", "Altri costi del personale"),
    ],
)
_add("CE.B.9", "Costi per il personale", _sum(*b9))
b10 = _leaves(
    "CE.B.10",
    [
        ("a", "Ammortamento delle immobilizzazioni immateriali"),
        ("b", "Ammortamento delle immobilizzazioni materiali"),
        ("c", "Altre svalutazioni delle immobilizzazioni"),
        ("d", "Svalutazioni dei crediti dell'attivo circolante e delle disponibilità liquide"),
    ],
)
_add("CE.B.10", "Ammortamenti e svalutazioni", _sum(*b10))
_add("CE.B.11", "Variazioni delle rimanenze di materie prime, sussidiarie, di consumo e merci")
_add("CE.B.12", "Accantonamenti per rischi")
_add("CE.B.13", "Altri accantonamenti")
_add("CE.B.14", "Oneri diversi di gestione")
_add(
    "CE.B",
    "Costi della produzione",
    _sum(
        "CE.B.6",
        "CE.B.7",
        "CE.B.8",
        "CE.B.9",
        "CE.B.10",
        "CE.B.11",
        "CE.B.12",
        "CE.B.13",
        "CE.B.14",
    ),
)
_add("CE.AB", "Differenza tra valore e costi della produzione (A - B)", (("CE.A", 1), ("CE.B", -1)))
_add("CE.C.15", "Proventi da partecipazioni")
_add("CE.C.16", "Altri proventi finanziari")
_add("CE.C.17", "Interessi e altri oneri finanziari")
_add("CE.C.17bis", "Utili e perdite su cambi")
_add(
    "CE.C",
    "Proventi e oneri finanziari (15 + 16 - 17 ± 17-bis)",
    (("CE.C.15", 1), ("CE.C.16", 1), ("CE.C.17", -1), ("CE.C.17bis", 1)),
)
_add("CE.D.18", "Rivalutazioni di attività e passività finanziarie")
_add("CE.D.19", "Svalutazioni di attività e passività finanziarie")
_add(
    "CE.D",
    "Rettifiche di valore di attività e passività finanziarie (18 - 19)",
    (("CE.D.18", 1), ("CE.D.19", -1)),
)
_add("CE.PRE_TAX", "Risultato prima delle imposte (A - B ± C ± D)", _sum("CE.AB", "CE.C", "CE.D"))
_add("CE.20", "Imposte sul reddito dell'esercizio, correnti, differite e anticipate")
_add("CE.21", "Utile (perdita) dell'esercizio", (("CE.PRE_TAX", 1), ("CE.20", -1)))

NODES: Final = MappingProxyType(dict(_nodes))

MAY_BE_NEGATIVE: Final = frozenset(
    {
        "CE.A.2",
        "CE.A.3",
        "CE.B.11",
        "CE.C.17bis",
        "CE.20",
        "CE.21",
        "CE.AB",
        "CE.C",
        "CE.D",
        "CE.PRE_TAX",
        "CE.A",
        "SP.P.A",
        "SP.P.A.III",
        "SP.P.A.VI",
        "SP.P.A.VII",
        "SP.P.A.VIII",
        "SP.P.A.IX",
        "SP.P.A.X",
    }
)

_ORDINARIO_LEAVES = frozenset(c for c, n in NODES.items() if n.is_leaf)
_ABBREVIATO_LEAVES = frozenset(
    {
        "SP.A",
        "SP.B.I",
        "SP.B.II",
        "SP.B.III",
        "SP.C.I",
        "SP.C.II",
        "SP.C.II.OLTRE",
        "SP.C.III",
        "SP.C.IV",
        "SP.D",
        *pa,
        "SP.P.B",
        "SP.P.C",
        "SP.P.D",
        "SP.P.D.OLTRE",
        "SP.P.E",
        *cea,
        "CE.B.6",
        "CE.B.7",
        "CE.B.8",
        "CE.B.9",
        "CE.B.10",
        "CE.B.10.d",
        "CE.B.11",
        "CE.B.12",
        "CE.B.13",
        "CE.B.14",
        "CE.C.15",
        "CE.C.16",
        "CE.C.17",
        "CE.C.17bis",
        "CE.D.18",
        "CE.D.19",
        "CE.20",
    }
)

SCHEMA_LINES: Final = MappingProxyType(
    {
        Schema.ORDINARIO: _ORDINARIO_LEAVES,
        Schema.ABBREVIATO: _ABBREVIATO_LEAVES,
        Schema.MICRO: _ABBREVIATO_LEAVES,
    }
)
"""Lines that make up each schedule. In a statement declared ``complete``, a line of its
schema that is absent is zero: art. 2423-ter c.c. and OIC 12 allow omitting lines whose
amount is zero. A line outside the schema that is absent is UNKNOWN, never zero."""


def parents_of(code: str) -> tuple[str, ...]:
    return tuple(p for p, n in NODES.items() if any(c == code for c, _ in n.children))


def _check() -> None:
    for node in NODES.values():
        for child, weight in node.children:
            if child not in NODES or weight not in (1, -1):
                raise ValueError(f"invalid child {child} of {node.code}")
    for schema, lines in SCHEMA_LINES.items():
        missing = lines - NODES.keys()
        if missing:
            raise ValueError(f"{schema}: unknown lines {sorted(missing)}")


_check()
