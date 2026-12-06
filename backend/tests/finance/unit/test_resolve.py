"""Resolution rules (spec §2)."""

from __future__ import annotations

from decimal import Decimal

from forge.finance.engine.chart import Schema
from forge.finance.engine.resolve import Resolver, tolerance

from .builders import stmt


def test_provided_value_wins_over_children() -> None:
    res = Resolver(stmt({"SP.C.IV": 10, "SP.C.IV.1": 4}))
    assert res.resolve("SP.C.IV") == Decimal(10)


def test_sum_of_children_when_all_resolvable() -> None:
    res = Resolver(stmt({"SP.C.IV.1": 4, "SP.C.IV.3": 3}, complete=False))
    assert res.resolve("SP.C.IV.1") == 4
    assert res.resolve("SP.C.IV.2") is None  # incomplete: absent leaf is unknown
    assert res.resolve("SP.C.IV") is None  # one child unknown -> unknown, never zero
    complete = Resolver(stmt({"SP.C.IV.1": 4, "SP.C.IV.3": 3}))
    assert complete.resolve("SP.C.IV") == 7


def test_weighted_children() -> None:
    res = Resolver(stmt({"CE.A.1": 100, "CE.B.7": 30}))
    assert res.resolve("CE.AB") == 70
    assert res.resolve("CE.C") == 0
    assert res.resolve("CE.21") == 70


def test_complete_absent_schema_line_is_zero() -> None:
    res = Resolver(stmt({}))
    assert res.resolve("SP.D") == 0
    assert res.resolve("SP.TOT_ATTIVO") == 0


def test_abbreviated_detail_outside_schema_is_unknown() -> None:
    res = Resolver(stmt({"SP.C.II": 50, "CE.B.10": 9}, schema=Schema.ABBREVIATO))
    assert res.resolve("SP.C.II") == 50
    assert res.resolve("SP.C.II.1") is None  # detail not in the abbreviated schedule
    assert res.resolve("SP.P.D.4") is None
    assert res.resolve("SP.P.D") == 0  # schema line, complete, absent
    assert res.resolve("CE.B.10.d") == 0  # line of the abbreviated schedule
    assert res.resolve("SP.C.II.OLTRE") == 0  # memo line of the abbreviated schedule
    assert res.resolve("CE.B.9") == 0  # sub-items unknown -> schema line zero


def test_abbreviated_detail_provided_is_used() -> None:
    res = Resolver(stmt({"SP.C.II.1": 20}, schema=Schema.MICRO))
    assert res.resolve("SP.C.II.1") == 20
    assert res.resolve("SP.C.II") == 0  # other children unknown -> schema line rule


def test_memo_nodes_resolve_like_any_node() -> None:
    res = Resolver(stmt({"SP.P.D.4.O": 30, "SP.P.D.3.O": 5}))
    assert res.resolve("SP.P.D.OLTRE") == 35
    incomplete = Resolver(stmt({"SP.P.D.4.O": 30}, complete=False))
    assert incomplete.resolve("SP.P.D.OLTRE") is None


def test_resolution_is_memoised_and_stable() -> None:
    res = Resolver(stmt({"SP.D": 3}))
    assert res.resolve("SP.TOT_ATTIVO") == res.resolve("SP.TOT_ATTIVO") == 3


def test_tolerance_by_source() -> None:
    assert tolerance(stmt({}, source="pdf")) == 1
    for source in ("xbrl", "excel", "manual"):
        assert tolerance(stmt({}, source=source)) == 0
