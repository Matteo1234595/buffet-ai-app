"""Independent check of the canonical chart of accounts against the civil code (review R-07).

The expected schedules below are transcribed from the law, not from ``chart.py``:

- art. 2424 c.c. (stato patrimoniale), art. 2425 c.c. (conto economico), as amended by
  D.Lgs. 139/2015 (no extraordinary area E; derivatives in B.III.4, C.III.5, B.3 of the
  liabilities and A.VII; development costs B.I.2; 5-ter imposte anticipate; 11-bis and 3-bis
  lines for companies under common control; A.X negative reserve for own shares);
- art. 2435-bis c.c. (bilancio abbreviato) and art. 2435-ter c.c. (micro-imprese, which use
  the abbreviated schedules).

Only the naming convention of the canonical codes is shared with the chart (``SP.B.II.2``,
``CE.C.17bis``, ``.E``/``.O`` leaves for "entro"/"oltre", memo nodes ``*.OLTRE``): a code
convention is needed to compare at all. The arithmetic, the list of items, the parent/child
relations and the abbreviated lines are written here from the law.

Deviations of the chart from the law are findings (C-nn, listed in README.md, "Verifica del
piano dei conti"); each one is an ``xfail(strict=True)`` test that states what the law
requires, so the suite stays green while the finding is open and fails as soon as the chart
changes, forcing this file and the README to be updated.
"""

from __future__ import annotations

from collections.abc import Iterator
from fractions import Fraction

import pytest

from forge.finance.engine.chart import MAY_BE_NEGATIVE, NODES, SCHEMA_LINES, Schema

Children = tuple[tuple[str, int], ...]


def _plus(*codes: str) -> Children:
    return tuple((code, 1) for code in codes)


def _entro_oltre(code: str) -> Children:
    return ((f"{code}.E", 1), (f"{code}.O", 1))


# --------------------------------------------------------------------------------------
# Art. 2424 c.c. - ATTIVO
# --------------------------------------------------------------------------------------

# Letters a), b), c), d), d-bis) of B.III.1 (partecipazioni in) and B.III.2 (crediti verso).
_GROUP_LETTERS = ("a", "b", "c", "d", "dbis")

ASSETS: dict[str, Children] = {
    # A) Crediti verso soci per versamenti ancora dovuti: a single line.
    # B) Immobilizzazioni
    "SP.B.I": _plus(*(f"SP.B.I.{n}" for n in range(1, 8))),  # 1) ... 7) altre
    "SP.B.II": _plus(*(f"SP.B.II.{n}" for n in range(1, 6))),  # 1) ... 5) in corso e acconti
    "SP.B.III.1": _plus(*(f"SP.B.III.1.{x}" for x in _GROUP_LETTERS)),
    "SP.B.III.2": _plus(*(f"SP.B.III.2.{x}" for x in _GROUP_LETTERS)),
    # 3) altri titoli; 4) strumenti finanziari derivati attivi
    "SP.B.III": _plus("SP.B.III.1", "SP.B.III.2", "SP.B.III.3", "SP.B.III.4"),
    "SP.B": _plus("SP.B.I", "SP.B.II", "SP.B.III"),
    # C) Attivo circolante
    "SP.C.I": _plus(*(f"SP.C.I.{n}" for n in range(1, 6))),  # 1) materie ... 5) acconti
    # C.II: "con separata indicazione, per ciascuna voce, degli importi esigibili oltre
    # l'esercizio successivo"
    "SP.C.II": _plus(
        *(f"SP.C.II.{n}" for n in ("1", "2", "3", "4", "5", "5bis", "5ter", "5quater"))
    ),
    "SP.C.III": _plus(*(f"SP.C.III.{n}" for n in ("1", "2", "3", "3bis", "4", "5", "6"))),
    "SP.C.IV": _plus("SP.C.IV.1", "SP.C.IV.2", "SP.C.IV.3"),  # depositi, assegni, danaro
    "SP.C": _plus("SP.C.I", "SP.C.II", "SP.C.III", "SP.C.IV"),
    # D) Ratei e risconti: a single line.
    "SP.TOT_ATTIVO": _plus("SP.A", "SP.B", "SP.C", "SP.D"),
}
C_II_ITEMS = ("1", "2", "3", "4", "5", "5bis", "5ter", "5quater")
for _item in C_II_ITEMS:
    ASSETS[f"SP.C.II.{_item}"] = _entro_oltre(f"SP.C.II.{_item}")

# --------------------------------------------------------------------------------------
# Art. 2424 c.c. - PASSIVO
# --------------------------------------------------------------------------------------

_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
D_ITEMS = (*(str(n) for n in range(1, 12)), "11bis", "12", "13", "14")

LIABILITIES: dict[str, Children] = {
    "SP.P.A": _plus(*(f"SP.P.A.{r}" for r in _ROMAN)),  # I capitale ... X azioni proprie
    "SP.P.B": _plus("SP.P.B.1", "SP.P.B.2", "SP.P.B.3", "SP.P.B.4"),
    # C) TFR: a single line.
    # D) Debiti: "con separata indicazione, per ciascuna voce, degli importi esigibili oltre
    # l'esercizio successivo"
    "SP.P.D": _plus(*(f"SP.P.D.{n}" for n in D_ITEMS)),
    # E) Ratei e risconti: a single line.
    "SP.TOT_PASSIVO": _plus("SP.P.A", "SP.P.B", "SP.P.C", "SP.P.D", "SP.P.E"),
}
for _item in D_ITEMS:
    LIABILITIES[f"SP.P.D.{_item}"] = _entro_oltre(f"SP.P.D.{_item}")

# --------------------------------------------------------------------------------------
# Art. 2425 c.c. - CONTO ECONOMICO (values stored as presented: costs positive)
# --------------------------------------------------------------------------------------

INCOME: dict[str, Children] = {
    "CE.A": _plus(*(f"CE.A.{n}" for n in range(1, 6))),
    "CE.B.9": _plus(*(f"CE.B.9.{x}" for x in ("a", "b", "c", "d", "e"))),
    "CE.B.10": _plus(*(f"CE.B.10.{x}" for x in ("a", "b", "c", "d"))),
    "CE.B": _plus(*(f"CE.B.{n}" for n in range(6, 15))),  # 6) ... 14) in legal order
    "CE.AB": (("CE.A", 1), ("CE.B", -1)),  # Differenza tra valore e costi (A - B)
    "CE.C": (
        ("CE.C.15", 1),
        ("CE.C.16", 1),
        ("CE.C.17", -1),
        ("CE.C.17bis", 1),
    ),  # 15 + 16 - 17 +/- 17-bis
    "CE.D": (("CE.D.18", 1), ("CE.D.19", -1)),  # Totale delle rettifiche (18 - 19)
    "CE.PRE_TAX": _plus("CE.AB", "CE.C", "CE.D"),  # Risultato prima delle imposte
    "CE.21": (("CE.PRE_TAX", 1), ("CE.20", -1)),  # 21) Utile (perdite) dell'esercizio
}

# Leaves of the law (lines without sub-items at the granularity modelled by the chart: see
# finding C-01 for 16 a-d, 18 a-d, 19 a-d).
LEGAL_LEAVES = frozenset(
    {
        "SP.A",
        "SP.D",
        *(f"SP.B.I.{n}" for n in range(1, 8)),
        *(f"SP.B.II.{n}" for n in range(1, 6)),
        *(f"SP.B.III.1.{x}" for x in _GROUP_LETTERS),
        *(f"SP.B.III.2.{x}" for x in _GROUP_LETTERS),
        "SP.B.III.3",
        "SP.B.III.4",
        *(f"SP.C.I.{n}" for n in range(1, 6)),
        *(f"SP.C.II.{n}.{eo}" for n in C_II_ITEMS for eo in ("E", "O")),
        *(f"SP.C.III.{n}" for n in ("1", "2", "3", "3bis", "4", "5", "6")),
        "SP.C.IV.1",
        "SP.C.IV.2",
        "SP.C.IV.3",
        *(f"SP.P.A.{r}" for r in _ROMAN),
        "SP.P.B.1",
        "SP.P.B.2",
        "SP.P.B.3",
        "SP.P.B.4",
        "SP.P.C",
        *(f"SP.P.D.{n}.{eo}" for n in D_ITEMS for eo in ("E", "O")),
        "SP.P.E",
        *(f"CE.A.{n}" for n in range(1, 6)),
        "CE.B.6",
        "CE.B.7",
        "CE.B.8",
        *(f"CE.B.9.{x}" for x in ("a", "b", "c", "d", "e")),
        *(f"CE.B.10.{x}" for x in ("a", "b", "c", "d")),
        *(f"CE.B.{n}" for n in range(11, 15)),
        "CE.C.15",
        "CE.C.16",
        "CE.C.17",
        "CE.C.17bis",
        "CE.D.18",
        "CE.D.19",
        "CE.20",
    }
)

AGGREGATES: dict[str, Children] = {**ASSETS, **LIABILITIES, **INCOME}

# Memo nodes required by "separata indicazione degli importi esigibili oltre l'esercizio
# successivo" (C.II attivo, D passivo): sums of the .O leaves, outside every total.
MEMO: dict[str, Children] = {
    "SP.C.II.OLTRE": _plus(*(f"SP.C.II.{n}.O" for n in C_II_ITEMS)),
    "SP.P.D.OLTRE": _plus(*(f"SP.P.D.{n}.O" for n in D_ITEMS)),
}

# Lines that can legitimately be negative in a filed statement: variations (A.2, A.3, B.11),
# exchange gains/losses (17-bis), taxes (20: deferred tax income can exceed current taxes),
# results and differences (A-B, C, D, before taxes, 21), the value of production when the
# variations prevail, equity and its components that can be negative: A.VI (it includes the
# "riserva da arrotondamento"), A.VII (cash-flow hedge reserve), A.VIII, A.IX, A.X (always
# negative: "riserva negativa per azioni proprie").
LEGAL_MAY_BE_NEGATIVE = frozenset(
    {
        "CE.A.2",
        "CE.A.3",
        "CE.B.11",
        "CE.C.17bis",
        "CE.20",
        "CE.A",
        "CE.AB",
        "CE.C",
        "CE.D",
        "CE.PRE_TAX",
        "CE.21",
        "SP.P.A",
        "SP.P.A.VI",
        "SP.P.A.VII",
        "SP.P.A.VIII",
        "SP.P.A.IX",
        "SP.P.A.X",
    }
)

# Art. 2435-bis c. 2: the abbreviated balance sheet "comprende solo le voci contrassegnate
# nell'articolo 2424 con lettere maiuscole e con numeri romani"; A and D of the assets may be
# included in C.II and E of the liabilities in D (so they stay lines that may be zero);
# C.II and D must show separately the amounts due beyond the next year (memo nodes).
ABBREVIATED_BALANCE_SHEET = frozenset(
    {
        "SP.A",
        "SP.B.I",
        "SP.B.II",
        "SP.B.III",
        "SP.C.I",
        "SP.C.II",
        "SP.C.III",
        "SP.C.IV",
        "SP.D",
        *(f"SP.P.A.{r}" for r in _ROMAN),
        "SP.P.B",
        "SP.P.C",
        "SP.P.D",
        "SP.P.E",
        "SP.C.II.OLTRE",
        "SP.P.D.OLTRE",
    }
)

# Art. 2435-bis c. 3: in the abbreviated income statement these items "possono essere tra
# loro raggruppate": A2 and A3; B9(c), B9(d), B9(e); B10(a), B10(b), B10(c); C16(b) and C16(c);
# D18(a)-(d); D19(a)-(d). Every other item of art. 2425 stays. With the chart's codes, the
# lines that a complete abbreviated statement must be read from are therefore: B.10 with
# B.10.d separate (a-c may be grouped, d may not), B.9 as a whole (c-e may be grouped and have
# no own code, see C-03), 16, 18 and 19 as whole items, every other numbered item.
ABBREVIATED_INCOME_STATEMENT = frozenset(
    {
        *(f"CE.A.{n}" for n in range(1, 6)),
        "CE.B.6",
        "CE.B.7",
        "CE.B.8",
        "CE.B.9",
        "CE.B.10",
        "CE.B.10.d",
        *(f"CE.B.{n}" for n in range(11, 15)),
        "CE.C.15",
        "CE.C.16",
        "CE.C.17",
        "CE.C.17bis",
        "CE.D.18",
        "CE.D.19",
        "CE.20",
    }
)


def _children(code: str) -> set[tuple[str, int]]:
    return set(NODES[code].children)


def _all_legal_codes() -> set[str]:
    codes = set(LEGAL_LEAVES) | set(AGGREGATES) | set(MEMO)
    for children in (*AGGREGATES.values(), *MEMO.values()):
        codes.update(child for child, _ in children)
    return codes


def _leaf_weights(code: str) -> dict[str, int]:
    """Expansion of a chart node into its leaves with the product of the weights."""
    node = NODES[code]
    if not node.children:
        return {code: 1}
    out: dict[str, int] = {}
    for child, weight in node.children:
        for leaf, w in _leaf_weights(child).items():
            out[leaf] = out.get(leaf, 0) + weight * w
    return {leaf: w for leaf, w in out.items() if w}


# --------------------------------------------------------------------------------------
# Structure: items, parents, weights
# --------------------------------------------------------------------------------------


def test_expected_schedule_is_well_formed() -> None:
    """Self-check of the transcription: every child is a leaf or an aggregate of the law."""
    known = LEGAL_LEAVES | set(AGGREGATES) | set(MEMO)
    for children in (*AGGREGATES.values(), *MEMO.values()):
        for child, weight in children:
            assert child in known, child
            assert weight in (1, -1)
    assert not LEGAL_LEAVES & set(AGGREGATES)


def test_chart_has_every_legal_line_and_nothing_else() -> None:
    legal = _all_legal_codes()
    assert sorted(legal - set(NODES)) == [], "legal lines missing from the chart"
    assert sorted(set(NODES) - legal) == [], "chart lines with no basis in the law"


@pytest.mark.parametrize("code", sorted(AGGREGATES))
def test_aggregate_children_and_signs(code: str) -> None:
    assert _children(code) == set(AGGREGATES[code])
    assert not NODES[code].memo


@pytest.mark.parametrize("code", sorted(LEGAL_LEAVES))
def test_legal_leaf_is_a_chart_leaf(code: str) -> None:
    assert NODES[code].is_leaf, f"{code} has children in the chart"


def test_every_chart_node_has_a_single_parent_except_roots_and_memo_leaves() -> None:
    """A DAG where only the .O leaves are shared (with the memo nodes)."""
    parents: dict[str, list[str]] = {}
    for code, node in NODES.items():
        for child, _ in node.children:
            parents.setdefault(child, []).append(code)
    roots = {"SP.TOT_ATTIVO", "SP.TOT_PASSIVO", "CE.21", *MEMO}
    assert {c for c in NODES if c not in parents} == roots
    for child, owners in parents.items():
        if child.endswith(".O") and child.startswith(("SP.C.II.", "SP.P.D.")):
            assert len(owners) == 2 and any(o in MEMO for o in owners), child
        else:
            assert len(owners) == 1, (child, owners)


# --------------------------------------------------------------------------------------
# Entro / oltre split and memo nodes
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "code", [f"SP.C.II.{n}" for n in C_II_ITEMS] + [f"SP.P.D.{n}" for n in D_ITEMS]
)
def test_receivables_and_payables_split_entro_oltre(code: str) -> None:
    assert _children(code) == {(f"{code}.E", 1), (f"{code}.O", 1)}


@pytest.mark.parametrize("code", sorted(MEMO))
def test_memo_nodes(code: str) -> None:
    node = NODES[code]
    assert node.memo
    assert _children(code) == set(MEMO[code])


def test_only_the_two_legal_memo_nodes_exist() -> None:
    assert {c for c, n in NODES.items() if n.memo} == set(MEMO)


@pytest.mark.xfail(
    strict=True,
    reason="C-02: art. 2424 B.III.2 requires the amounts due within the next year for each "
    "receivable; the chart has no entro/oltre split for crediti immobilizzati",
)
def test_financial_fixed_receivables_show_amounts_due_within_the_year() -> None:
    for letter in _GROUP_LETTERS:
        code = f"SP.B.III.2.{letter}"
        assert _children(code) == {(f"{code}.E", 1), (f"{code}.O", 1)}


@pytest.mark.xfail(
    strict=True,
    reason="C-01: art. 2425 items 16, 18, 19 have sub-items a)-d); the chart keeps them as "
    "single lines (while it details 9 a-e and 10 a-d)",
)
def test_financial_income_items_have_their_legal_sub_items() -> None:
    for item in ("CE.C.16", "CE.D.18", "CE.D.19"):
        assert _children(item) == {(f"{item}.{x}", 1) for x in ("a", "b", "c", "d")}


# --------------------------------------------------------------------------------------
# Arithmetic of the schedules, checked numerically
# --------------------------------------------------------------------------------------


def _sample_values() -> Iterator[dict[str, Fraction]]:
    """Two deterministic assignments of distinct values (one with negative variations)."""
    leaves = sorted(c for c, n in NODES.items() if n.is_leaf)
    yield {code: Fraction(i * 37 + 11, 4) for i, code in enumerate(leaves)}
    yield {
        code: Fraction(-(i * 13 + 7) if code in LEGAL_MAY_BE_NEGATIVE else i * 101 + 3, 2)
        for i, code in enumerate(leaves)
    }


def _evaluate(code: str, leaves: dict[str, Fraction]) -> Fraction:
    return sum((Fraction(w) * leaves[leaf] for leaf, w in _leaf_weights(code).items()), Fraction(0))


@pytest.mark.parametrize("leaves", list(_sample_values()), ids=["positive", "mixed"])
def test_income_statement_arithmetic(leaves: dict[str, Fraction]) -> None:
    v = leaves.__getitem__
    a = sum((v(f"CE.A.{n}") for n in range(1, 6)), Fraction(0))
    b9 = sum((v(f"CE.B.9.{x}") for x in "abcde"), Fraction(0))
    b10 = sum((v(f"CE.B.10.{x}") for x in "abcd"), Fraction(0))
    b = v("CE.B.6") + v("CE.B.7") + v("CE.B.8") + b9 + b10
    b += v("CE.B.11") + v("CE.B.12") + v("CE.B.13") + v("CE.B.14")
    c = v("CE.C.15") + v("CE.C.16") - v("CE.C.17") + v("CE.C.17bis")
    d = v("CE.D.18") - v("CE.D.19")
    before_taxes = a - b + c + d
    assert _evaluate("CE.A", leaves) == a
    assert _evaluate("CE.B", leaves) == b
    assert _evaluate("CE.AB", leaves) == a - b
    assert _evaluate("CE.C", leaves) == c
    assert _evaluate("CE.D", leaves) == d
    assert _evaluate("CE.PRE_TAX", leaves) == before_taxes
    assert _evaluate("CE.21", leaves) == before_taxes - v("CE.20")


@pytest.mark.parametrize("leaves", list(_sample_values()), ids=["positive", "mixed"])
def test_balance_sheet_totals_arithmetic(leaves: dict[str, Fraction]) -> None:
    """Totals are plain sums of every leaf on their side, each leaf counted once (the memo
    nodes are outside the totals)."""
    liability_leaves = [code for code in LEGAL_LEAVES if code.startswith("SP.P.")]
    asset_leaves = [
        code for code in LEGAL_LEAVES if code.startswith("SP.") and code not in liability_leaves
    ]
    assert _evaluate("SP.TOT_ATTIVO", leaves) == sum(leaves[c] for c in asset_leaves)
    assert _evaluate("SP.TOT_PASSIVO", leaves) == sum(leaves[c] for c in liability_leaves)
    oltre = sum(leaves[f"SP.P.D.{n}.O"] for n in D_ITEMS)
    assert _evaluate("SP.P.D.OLTRE", leaves) == oltre


# --------------------------------------------------------------------------------------
# Lines that may be negative (V-05)
# --------------------------------------------------------------------------------------


def test_lines_that_may_legitimately_be_negative_are_accepted() -> None:
    assert sorted(LEGAL_MAY_BE_NEGATIVE - MAY_BE_NEGATIVE) == []


def test_no_other_line_is_accepted_as_negative() -> None:
    assert sorted(MAY_BE_NEGATIVE - LEGAL_MAY_BE_NEGATIVE) == []


# --------------------------------------------------------------------------------------
# Abbreviated (art. 2435-bis) and micro (art. 2435-ter) schedules
# --------------------------------------------------------------------------------------


def test_ordinary_schedule_lines_are_the_legal_leaves() -> None:
    assert SCHEMA_LINES[Schema.ORDINARIO] == LEGAL_LEAVES


def test_abbreviated_balance_sheet_lines() -> None:
    lines = {c for c in SCHEMA_LINES[Schema.ABBREVIATO] if c.startswith("SP.")}
    assert lines == ABBREVIATED_BALANCE_SHEET


def test_abbreviated_income_statement_lines() -> None:
    lines = {c for c in SCHEMA_LINES[Schema.ABBREVIATO] if c.startswith("CE.")}
    assert lines == ABBREVIATED_INCOME_STATEMENT
    # B.10 d) may not be grouped with a)-c): it must stay a separate line.
    assert "CE.B.10.d" in lines


def test_abbreviated_lines_do_not_overlap() -> None:
    """No line is an ancestor of another line, except B.10 / B.10.d (B.10 - B.10.d is the
    legal group a-c) and the memo nodes over C.II and D."""
    allowed = {("CE.B.10", "CE.B.10.d"), ("SP.C.II", "SP.C.II.OLTRE"), ("SP.P.D", "SP.P.D.OLTRE")}
    lines = SCHEMA_LINES[Schema.ABBREVIATO]
    for upper in lines:
        below = set(_leaf_weights(upper))
        for lower in lines - {upper}:
            if set(_leaf_weights(lower)) <= below and (upper, lower) not in allowed:
                pytest.fail(f"abbreviated line {lower} is contained in {upper}")


@pytest.mark.xfail(
    strict=True,
    reason="C-03: art. 2435-bis c. 3 groupings A2+A3, B9(c)-(e) and C16(b)+(c) have no "
    "canonical code; B.9 a) and b), which may not be grouped, are not abbreviated lines",
)
def test_every_permitted_abbreviated_grouping_has_a_code() -> None:
    groups = [
        {"CE.A.2": 1, "CE.A.3": 1},
        {"CE.B.9.c": 1, "CE.B.9.d": 1, "CE.B.9.e": 1},
        {"CE.C.16.b": 1, "CE.C.16.c": 1},
    ]
    expansions = [_leaf_weights(code) for code in NODES]
    for group in groups:
        assert group in expansions, sorted(group)
    lines = SCHEMA_LINES[Schema.ABBREVIATO]
    assert {"CE.B.9.a", "CE.B.9.b"} <= lines


def test_micro_uses_the_abbreviated_schedules() -> None:
    assert SCHEMA_LINES[Schema.MICRO] == SCHEMA_LINES[Schema.ABBREVIATO]
