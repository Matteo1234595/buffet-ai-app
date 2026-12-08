"""XBRL instances of Italian GAAP annual accounts (taxonomy PCI 2018-11-04), standard library.

Only what the canonical statement needs is read: the taxonomy entry point (schema), the
contexts (periods), the euro units and the numeric facts of the balance sheet and income
statement schedules. Everything else in the instance (company data, notes, cash flow
statement) is ignored. The taxonomy itself is never loaded: concepts are recognised by
name through the derived table :mod:`forge.ingestion.pci_2018_11_04`.

Rules (docs/XBRL_PCI.md):

- schema from the ``schemaRef`` entry point (``ese`` ordinario, ``abb`` abbreviato,
  ``micr`` micro); consolidated accounts and other taxonomies are refused;
- contexts, units and facts are children of the root; ids are ASCII names; one entity;
  balance sheet concepts on instants, income statement concepts on durations;
- current period: the duration context with the latest end used by schedule facts;
  balance sheet facts at its end. Comparative: the duration ending the day before the
  current start, and the balance sheet at that day. Any other duration is an error (it
  could move the year, review M3.3 F-02); instants at other dates and dimensional
  contexts are reported and ignored;
- amounts in euro, exact decimals with at most 2 decimal places, never rounded; the
  ``decimals`` attribute is a precision statement, not an instruction to round;
- a filed schedule is complete: art. 2423-ter c.c. allows omitting lines whose amount
  is zero.

Issues carry codes and positions (concept, context), never values (C4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from forge.finance.engine.chart import Schema
from forge.finance.persistence.snapshots import period_too_long
from forge.ingestion import pci_2018_11_04 as pci
from forge.ingestion import safe_xml
from forge.ingestion.parsed import Deadline, DocumentRejectedError, Issue, ParsedStatement
from forge.ingestion.safe_xml import Element

PARSER_VERSION = "xbrl-pci-2018-11-04-1"
MEDIA_TYPES = frozenset({"application/xml", "text/xml", "application/xbrl+xml"})
XBRLI = "http://www.xbrl.org/2003/instance"
LINK = "http://www.xbrl.org/2003/linkbase"
XLINK = "http://www.w3.org/1999/xlink"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
ISO4217 = "http://www.xbrl.org/2003/iso4217"
ROOT = f"{{{XBRLI}}}xbrl"
MAX_XBRL_BYTES = 5 * 1024 * 1024  # filed instances are well under 1 MB (review M3.3 F-01)
MAX_ELEMENTS = 150_000
MAX_FACTS = 50_000
MAX_CONTEXTS = 2_000
MAX_UNITS = 200
MAX_ISSUES = 200
PARSE_SECONDS = 10.0

_V = pci.TAXONOMY_VERSION
ENTRY_POINTS = {
    f"itcc-ci-ese-{_V}.xsd": Schema.ORDINARIO,
    f"itcc-ci-abb-{_V}.xsd": Schema.ABBREVIATO,
    f"itcc-ci-micr-{_V}.xsd": Schema.MICRO,
}
CONSOLIDATED = f"itcc-ci-cons-{_V}.xsd"
IMPOSTE_ANTICIPATE = "CreditiImposteAnticipateTotaleImposteAnticipate"

_CI = f"{{{pci.NAMESPACE}}}"
_ITCC_CI = "{http://www.infocamere.it/itnn/fr/itcc/ci/"  # any version of the taxonomy
_KNOWN = frozenset(pci.MAPPED) | pci.DETAIL | frozenset(pci.UNMAPPED)
_BY_LOWER = {c.lower(): c for c in _KNOWN}
_NCNAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_MAX_VALUE_TEXT = 40
_AMOUNT_LIMIT = Decimal(10) ** 18
_CENT = Decimal("0.01")
_ONE_DAY = timedelta(days=1)


class XbrlRejectedError(DocumentRejectedError):
    """The file is not an acceptable XBRL instance of the supported taxonomy."""


def _xml_error(exc: ValueError) -> XbrlRejectedError:
    if isinstance(exc, safe_xml.UnsafeXmlError):
        return XbrlRejectedError("xml_dtd")
    if isinstance(exc, safe_xml.XmlLimitError):
        return XbrlRejectedError("xml_limits")
    return XbrlRejectedError("xml_malformed")


def check_upload(data: bytes, *, seconds: float = PARSE_SECONDS) -> None:
    """Check at upload: well-formed XML within the limits of the job, no DTD, root
    ``xbrli:xbrl`` (review M3.3 F-06). No tree is built; the facts are read in the job."""
    if len(data) > MAX_XBRL_BYTES:
        raise XbrlRejectedError("too_large")
    try:
        tag = safe_xml.scan(
            data,
            max_bytes=MAX_XBRL_BYTES,
            max_elements=MAX_ELEMENTS,
            deadline=Deadline(seconds).check,
        )
    except (safe_xml.UnsafeXmlError, safe_xml.MalformedXmlError) as exc:
        raise _xml_error(exc) from exc
    if tag != ROOT:
        raise XbrlRejectedError("not_xbrl")


@dataclass(frozen=True)
class _Context:
    id: str
    start: date | None  # None for an instant
    end: date  # the instant, or the last day of the duration
    dimensional: bool
    entity: tuple[str, str]  # identifier scheme and value: compared, never shown

    @property
    def is_instant(self) -> bool:
        return self.start is None


@dataclass(frozen=True)
class _Fact:
    concept: str
    context: _Context
    value: Decimal


class _Issues:
    def __init__(self, out: list[Issue]) -> None:
        self._out = out
        self._seen: set[Issue] = set()

    def add(self, code: str, severity: str, location: str) -> None:
        issue = Issue(code, severity, location)
        if issue in self._seen:
            return
        self._seen.add(issue)
        if len(self._out) < MAX_ISSUES:
            self._out.append(issue)
        elif len(self._out) == MAX_ISSUES:
            self._out.append(Issue("issues_truncated", "warning", ""))


def _id(raw: str | None) -> str:
    """An id from the file, or ``""``: ASCII names only, so that ids shown in issues and
    ``source_ref`` cannot carry text, control or bidi characters (review M3.3 F-05)."""
    text = (raw or "").strip()
    return text if _NCNAME.fullmatch(text) else ""


def _children(root: Element, tag: str) -> list[Element]:
    return [el for el in root if el.tag == tag]


def _date(el: Element | None) -> date:
    text = (el.text or "").strip() if el is not None else ""
    if not _DATE.fullmatch(text):
        raise XbrlRejectedError("context_invalid")  # dateTime periods are not used by PCI
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise XbrlRejectedError("context_invalid") from exc


def _context(el: Element) -> _Context | None:
    """None for a ``forever`` period, never used by the schedules."""
    context_id = _id(el.get("id"))
    entity = el.find(f"{{{XBRLI}}}entity")
    period = el.find(f"{{{XBRLI}}}period")
    identifier = entity.find(f"{{{XBRLI}}}identifier") if entity is not None else None
    if not context_id or identifier is None or period is None:
        raise XbrlRejectedError("context_invalid")
    who = ((identifier.get("scheme") or "").strip(), (identifier.text or "").strip())
    dimensional = (
        entity is None  # unreachable: no identifier without an entity
        or entity.find(f"{{{XBRLI}}}segment") is not None
        or el.find(f"{{{XBRLI}}}scenario") is not None
    )
    instant = period.find(f"{{{XBRLI}}}instant")
    if instant is not None:
        return _Context(context_id, None, _date(instant), dimensional, who)
    if period.find(f"{{{XBRLI}}}forever") is not None:
        return None
    start = _date(period.find(f"{{{XBRLI}}}startDate"))
    end = _date(period.find(f"{{{XBRLI}}}endDate"))
    if end < start:
        raise XbrlRejectedError("context_invalid")
    return _Context(context_id, start, end, dimensional, who)


def _contexts(root: Element) -> dict[str, _Context | None]:
    out: dict[str, _Context | None] = {}
    elements = _children(root, f"{{{XBRLI}}}context")
    if len(elements) > MAX_CONTEXTS:
        raise XbrlRejectedError("too_many_contexts")
    for el in elements:
        context = _context(el)
        context_id = _id(el.get("id"))
        if context_id in out:
            raise XbrlRejectedError("context_invalid")
        out[context_id] = context
    return out


def _euro_units(root: Element, namespaces: dict[str, set[str]]) -> set[str]:
    """Ids of the units whose only measure is ``iso4217:EUR`` (prefix resolved)."""
    euro: set[str] = set()
    seen: set[str] = set()
    units = _children(root, f"{{{XBRLI}}}unit")
    if len(units) > MAX_UNITS:
        raise XbrlRejectedError("too_many_units")
    for unit in units:
        unit_id = _id(unit.get("id"))
        if not unit_id or unit_id in seen:
            raise XbrlRejectedError("unit_invalid")  # duplicate ids (review M3.3 F-03)
        seen.add(unit_id)
        measures = list(unit.iter(f"{{{XBRLI}}}measure"))
        if len(measures) != 1 or len(unit) != 1:
            continue  # divide or several measures: not a currency
        prefix, sep, local = (measures[0].text or "").strip().rpartition(":")
        if sep and local == "EUR" and namespaces.get(prefix) == {ISO4217}:
            euro.add(unit_id)
    return euro


def _schema(root: Element) -> Schema:
    refs = _children(root, f"{{{LINK}}}schemaRef")
    if len(refs) != len(list(root.iter(f"{{{LINK}}}schemaRef"))):
        raise XbrlRejectedError("taxonomy_unsupported")
    if len(refs) != 1:
        raise XbrlRejectedError("taxonomy_unsupported")
    href = (refs[0].get(f"{{{XLINK}}}href") or "").strip()
    name = href.rsplit("/", 1)[-1].lower()
    if name == CONSOLIDATED:
        raise XbrlRejectedError("consolidated_not_supported")
    schema = ENTRY_POINTS.get(name)
    if schema is None:
        raise XbrlRejectedError("taxonomy_unsupported")
    return schema


def _amount(text: str) -> tuple[str, Decimal | None]:
    """The error code for a fact value, or ``""`` and its exact value."""
    if len(text) > _MAX_VALUE_TEXT or not _DECIMAL.fullmatch(text):
        return "value_not_numeric", None
    value = Decimal(text)
    if value.copy_abs() >= _AMOUNT_LIMIT:
        return "value_out_of_range", None
    if value != value.quantize(_CENT):
        return "value_precision", None
    value = value.quantize(_CENT)
    return "", value.copy_abs() if value.is_zero() else value


def _check_structure(root: Element) -> None:
    """Facts of the taxonomy only as children of the root (PCI has no tuples), and only
    of the supported version (review M3.3 F-04)."""
    direct = 0
    for el in root:
        if el.tag.startswith(_ITCC_CI):
            direct += 1
    nested = 0
    for el in root.iter():
        if el.tag.startswith(_ITCC_CI):
            if not el.tag.startswith(_CI):
                raise XbrlRejectedError("taxonomy_unsupported")
            nested += 1
    if nested != direct:
        raise XbrlRejectedError("fact_nested")


def _nil(el: Element, where: str, issues: _Issues) -> bool | None:
    """True for a nil fact, False for a fact with a value, None for an invalid one."""
    nil = (el.get(f"{{{XSI}}}nil") or "").strip()
    if nil in ("", "false", "0"):
        return False
    if nil in ("true", "1") and not (el.text or "").strip() and len(el) == 0:
        return True
    issues.add("value_not_numeric", "error", where)
    return None


def _period_type_ok(concept: str, context: _Context) -> bool:
    """Balance sheet concepts are instants, income statement concepts durations."""
    code = pci.MAPPED.get(concept)
    if code is None:
        return True  # DETAIL and UNMAPPED carry no value
    return context.is_instant == code.startswith("SP.")


def _fact(
    el: Element,
    concept: str,
    contexts: dict[str, _Context | None],
    euro: set[str],
    issues: _Issues,
) -> _Fact | None:
    """The fact with its value, or None (nil, ignored or in error: issues say which)."""
    where = f"itcc-ci:{concept}"
    if _nil(el, where, issues) is not False:
        return None
    context_ref = _id(el.get("contextRef"))
    context = contexts.get(context_ref)
    problem: tuple[str, str, str]
    if context_ref not in contexts:
        problem = ("context_missing", "error", where)
    elif context is None or context.dimensional:
        problem = ("context_ignored", "warning", f"context:{context_ref}")
    elif not _period_type_ok(concept, context):
        problem = ("period_type_invalid", "error", where)
    elif _id(el.get("unitRef")) not in euro:
        problem = ("unit_not_eur", "error", where)
    else:
        code, value = (
            _amount((el.text or "").strip()) if len(el) == 0 else ("value_not_numeric", None)
        )
        if value is not None:
            return _Fact(concept, context, value)
        problem = (code, "error", where)
    issues.add(*problem)
    return None


def _facts(
    root: Element,
    contexts: dict[str, _Context | None],
    euro: set[str],
    issues: _Issues,
    deadline: Deadline,
) -> list[_Fact]:
    children = list(root)
    if len(children) > MAX_FACTS:
        raise XbrlRejectedError("too_many_facts")
    facts: list[_Fact] = []
    for n, el in enumerate(children):
        if n % 1000 == 0:
            deadline.check()
        if not el.tag.startswith(_CI):
            continue
        concept = el.tag[len(_CI) :]
        if concept not in _KNOWN:
            known = _BY_LOWER.get(concept.lower())
            if known is not None:  # a schedule concept with the wrong case: never dropped
                issues.add("concept_unknown", "error", f"itcc-ci:{known}")
            continue  # company data, notes, cash flow statement: not read
        fact = _fact(el, concept, contexts, euro, issues)
        if fact is not None:
            facts.append(fact)
    if len({f.context.entity for f in facts}) > 1:  # review M3.3 F-03
        issues.add("entity_mixed", "error", "")
    return facts


def _periods(
    facts: list[_Fact], issues: _Issues
) -> tuple[tuple[date, date] | None, tuple[date, date] | None]:
    """(current start, end) and the comparative (start, end) if present."""
    durations: set[tuple[date, date]] = set()
    for fact in facts:
        if fact.context.start is not None:
            durations.add((fact.context.start, fact.context.end))
    if not durations:
        issues.add("period_missing", "error", "")
        return None, None
    end = max(e for _, e in durations)
    current = [p for p in durations if p[1] == end]
    if len(current) > 1:
        issues.add("period_ambiguous", "error", "")
        return None, None
    prior_end = current[0][0] - _ONE_DAY
    prior = [p for p in durations if p[1] == prior_end]
    if len(prior) > 1 or len(durations) > 1 + len(prior):
        # Any other duration could be the real year: never guess (review M3.3 F-02).
        issues.add("period_ambiguous", "error", "")
        return None, None
    if prior and period_too_long(*prior[0]):
        issues.add("period_invalid", "error", "")
        return None, None
    return current[0], (prior[0] if prior else None)


def _column(context: _Context, current: tuple[date, date], prior_end: date) -> str | None:
    if context.is_instant:
        if context.end == current[1]:
            return "current"
        return "comparative" if context.end == prior_end else None
    if (context.start, context.end) == current:
        return "current"
    return "comparative" if context.end == prior_end else None


def _assign(
    facts: list[_Fact], current: tuple[date, date], out: ParsedStatement, issues: _Issues
) -> None:
    prior_end = current[0] - _ONE_DAY
    columns = {"current": out.values, "comparative": out.comparative}
    for fact in facts:
        where = f"itcc-ci:{fact.concept}"
        column = _column(fact.context, current, prior_end)
        if column is None:
            issues.add("context_ignored", "warning", f"context:{fact.context.id}")
            continue
        if fact.concept in pci.DETAIL:
            continue
        if fact.concept in pci.UNMAPPED:
            if not fact.value.is_zero():
                issues.add("concept_unmapped", "warning", where)
            continue
        code = pci.MAPPED[fact.concept]
        values = columns[column]
        if code in values and values[code] != fact.value:
            issues.add("fact_inconsistent", "error", where)
            continue
        values[code] = fact.value
        out.sources[(column, code)] = {"concept": where, "context": fact.context.id}


def _check_current(out: ParsedStatement, issues: _Issues) -> None:
    """The current column must look like a year of accounts: some non-zero value, and
    the balance sheet at its end if the comparative has one (review M3.3 F-02)."""
    if not any(not v.is_zero() for v in out.values.values()):
        issues.add("no_statement_facts", "error", "")
    elif any(c.startswith("SP.") for c in out.comparative) and not any(
        c.startswith("SP.") for c in out.values
    ):
        issues.add("period_ambiguous", "error", "")


def read_instance(data: bytes, *, seconds: float = PARSE_SECONDS) -> ParsedStatement:
    """Read an instance. Problems with the file as a whole raise ``XbrlRejectedError``;
    problems with its content are issues of the returned statement."""
    deadline = Deadline(seconds)
    namespaces: dict[str, set[str]] = {}
    try:
        root = safe_xml.parse(
            data,
            max_bytes=MAX_XBRL_BYTES,
            max_elements=MAX_ELEMENTS,
            namespaces=namespaces,
            deadline=deadline.check,
        )
    except (safe_xml.UnsafeXmlError, safe_xml.MalformedXmlError) as exc:
        raise _xml_error(exc) from exc
    if root.tag != ROOT:
        raise XbrlRejectedError("not_xbrl")
    deadline.check()
    _check_structure(root)
    out = ParsedStatement(schema=_schema(root), complete=True)
    issues = _Issues(out.issues)
    facts = _facts(root, _contexts(root), _euro_units(root, namespaces), issues, deadline)
    current, _ = _periods(facts, issues)
    if current is not None and period_too_long(*current):
        issues.add("period_invalid", "error", "")
    elif current is not None:
        out.period_start, out.period_end = current
        _assign(facts, current, out, issues)
        _check_current(out, issues)
    if out.schema is Schema.ORDINARIO:
        # The taxonomy has no maturity split for C.II.5-ter (pci_2018_11_04 docstring).
        for column in (out.values, out.comparative):
            value = column.get("SP.C.II.5ter")
            if value is not None and not value.is_zero():
                issues.add("breakdown_missing", "warning", f"itcc-ci:{IMPOSTE_ANTICIPATE}")
    return out
