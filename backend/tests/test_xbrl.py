"""XBRL instances of the Italian GAAP taxonomy PCI 2018-11-04 (M3.3, M3_PROPOSAL §9.1).

Two kinds of test:

- the synthetic instances in ``tests/fixtures/xbrl``, written independently of the parser
  from the taxonomy and the canonical chart, must be read back exactly (exit criterion
  M3.3: 100% of the expected values on at least 6 instances);
- hand-built instances for the rules and the hostile cases: what is refused at upload,
  what is rejected in the job, what is reported and ignored. Issues name codes, concepts
  and contexts, never values.
"""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from forge.finance.engine.chart import NODES, Schema
from forge.ingestion import documents as documents_module
from forge.ingestion import pci_2018_11_04 as pci
from forge.ingestion import xbrl
from forge.ingestion.documents import (
    EXTENSIONS,
    XBRL,
    kind_for,
    normalize_filename,
)
from forge.ingestion.parsed import DocumentRejectedError, ParsedStatement
from forge.ingestion.storage import LocalDocumentStore
from tests.conftest import Actor
from tests.test_documents import (
    _assert_no_partial_effect,
    _document,
    _drain,
    _owner,
    _statement,
    _workbook,
)

FIXTURES = Path(__file__).parent / "fixtures" / "xbrl"
CASES = sorted(p.name.removesuffix(".expected.json") for p in FIXTURES.glob("*.expected.json"))
XML = "application/xml"

# --- the independent synthetic instances -------------------------------------------------


def test_enough_independent_instances() -> None:
    assert len(CASES) >= 6, CASES


@pytest.mark.parametrize("case", CASES)
def test_fixture_values_read_exactly(case: str) -> None:
    expected = json.loads((FIXTURES / f"{case}.expected.json").read_text(encoding="utf-8"))
    parsed = xbrl.read_instance((FIXTURES / f"{case}.xbrl").read_bytes())
    assert not parsed.has_errors, parsed.issues
    assert parsed.schema is Schema(expected["schema"])
    assert parsed.complete is True
    assert parsed.period_start is not None and parsed.period_end is not None
    assert parsed.period_start.isoformat() == expected["period_start"]
    assert parsed.period_end.isoformat() == expected["period_end"]
    assert parsed.values == {k: Decimal(v) for k, v in expected["values"].items()}
    assert parsed.comparative == {k: Decimal(v) for k, v in expected["comparative"].items()}
    for (column, code), source in parsed.sources.items():
        assert column in ("current", "comparative")
        assert code in NODES
        assert source["concept"].startswith("itcc-ci:")
        assert source["context"]


# --- the derived mapping table ----------------------------------------------------------


def test_mapping_table_is_consistent() -> None:
    codes = list(pci.MAPPED.values())
    assert len(codes) == len(set(codes)), "one canonical code per concept"
    assert set(codes) <= set(NODES)
    assert not set(pci.MAPPED) & pci.DETAIL
    assert not set(pci.MAPPED) & set(pci.UNMAPPED)
    assert not pci.DETAIL & set(pci.UNMAPPED)
    assert pci.NAMESPACE.endswith(pci.TAXONOMY_VERSION)
    assert len(pci.PACKAGE_SHA256) == 64


# --- hand-built instances ----------------------------------------------------------------

NS = (
    'xmlns:xbrli="http://www.xbrl.org/2003/instance" '
    'xmlns:link="http://www.xbrl.org/2003/linkbase" '
    'xmlns:xlink="http://www.w3.org/1999/xlink" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xmlns:iso4217="http://www.xbrl.org/2003/iso4217" '
    f'xmlns:itcc-ci="{pci.NAMESPACE}"'
)
ENTITY = (
    '<xbrli:entity><xbrli:identifier scheme="http://www.infocamere.it">'
    "FORGE-TEST-X</xbrli:identifier></xbrli:entity>"
)


def _duration(cid: str, start: str, end: str, *, segment: str = "") -> str:
    entity = ENTITY.replace("</xbrli:entity>", f"{segment}</xbrli:entity>")
    return (
        f'<xbrli:context id="{cid}">{entity}<xbrli:period><xbrli:startDate>{start}'
        f"</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate></xbrli:period></xbrli:context>"
    )


def _instant(cid: str, day: str) -> str:
    return (
        f'<xbrli:context id="{cid}">{ENTITY}<xbrli:period><xbrli:instant>{day}'
        "</xbrli:instant></xbrli:period></xbrli:context>"
    )


BASE_CONTEXTS = (
    _duration("d2025", "2025-01-01", "2025-12-31")
    + _instant("i2025", "2025-12-31")
    + _duration("d2024", "2024-01-01", "2024-12-31")
    + _instant("i2024", "2024-12-31")
)
EUR = '<xbrli:unit id="eur"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit>'


def _fact(concept: str, value: str, context: str = "d2025", unit: str = "eur", **attrs: str) -> str:
    extra = "".join(f' {k.replace("_", ":")}="{v}"' for k, v in attrs.items())
    return (
        f'<itcc-ci:{concept} contextRef="{context}" unitRef="{unit}" decimals="2"{extra}>'
        f"{value}</itcc-ci:{concept}>"
    )


def _instance(
    *facts: str,
    entry: str = "itcc-ci-ese-2018-11-04.xsd",
    contexts: str = BASE_CONTEXTS,
    units: str = EUR,
    head: str = '<?xml version="1.0" encoding="UTF-8"?>',
    schema_refs: int = 1,
) -> bytes:
    ref = (
        '<link:schemaRef xlink:type="simple" '
        f'xlink:href="http://www.infocamere.it/itnn/fr/itcc/ci/2018-11-04/{entry}"/>'
    )
    return (
        f"{head}<xbrli:xbrl {NS}>{ref * schema_refs}{contexts}{units}{''.join(facts)}</xbrli:xbrl>"
    ).encode()


def _concept(code: str) -> str:
    return next(c for c, k in pci.MAPPED.items() if k == code)


PROFIT = _concept("CE.21")
TOTAL_ASSETS = _concept("SP.TOT_ATTIVO")
REVENUE = _concept("CE.A.1")


def _read(data: bytes) -> ParsedStatement:
    return xbrl.read_instance(data)


def _codes(parsed: ParsedStatement) -> list[str]:
    return [i.code for i in parsed.issues]


def test_current_and_comparative_columns() -> None:
    parsed = _read(
        _instance(
            _fact(REVENUE, "1000.50"),
            _fact(REVENUE, "900", "d2024"),
            _fact(TOTAL_ASSETS, "5000", "i2025"),
            _fact(TOTAL_ASSETS, "4000.00", "i2024"),
            _fact(PROFIT, "-12.30"),
        )
    )
    assert not parsed.issues
    assert (parsed.period_start.isoformat(), parsed.period_end.isoformat()) == (  # type: ignore[union-attr]
        "2025-01-01",
        "2025-12-31",
    )
    assert parsed.values == {
        "CE.A.1": Decimal("1000.50"),
        "SP.TOT_ATTIVO": Decimal("5000.00"),
        "CE.21": Decimal("-12.30"),
    }
    assert parsed.comparative == {"CE.A.1": Decimal("900.00"), "SP.TOT_ATTIVO": Decimal("4000.00")}
    assert parsed.sources[("comparative", "SP.TOT_ATTIVO")] == {
        "concept": f"itcc-ci:{TOTAL_ASSETS}",
        "context": "i2024",
    }


@pytest.mark.parametrize(
    ("entry", "schema"),
    [
        ("itcc-ci-ese-2018-11-04.xsd", Schema.ORDINARIO),
        ("itcc-ci-abb-2018-11-04.xsd", Schema.ABBREVIATO),
        ("ITCC-CI-MICR-2018-11-04.XSD", Schema.MICRO),
    ],
)
def test_schema_from_the_entry_point(entry: str, schema: Schema) -> None:
    assert _read(_instance(_fact(REVENUE, "1"), entry=entry)).schema is schema


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (
            _instance(_fact(REVENUE, "1"), entry="itcc-ci-cons-2018-11-04.xsd"),
            "consolidated_not_supported",
        ),
        (
            _instance(_fact(REVENUE, "1"), entry="itcc-ci-ese-2017-07-06.xsd"),
            "taxonomy_unsupported",
        ),
        (_instance(_fact(REVENUE, "1"), entry="ifrs-full.xsd"), "taxonomy_unsupported"),
        (_instance(_fact(REVENUE, "1"), schema_refs=0), "taxonomy_unsupported"),
        (_instance(_fact(REVENUE, "1"), schema_refs=2), "taxonomy_unsupported"),
        (b'<html xmlns="http://www.w3.org/1999/xhtml"><body>ix</body></html>', "not_xbrl"),
        (b"<xbrl/>", "not_xbrl"),
        (b"<xbrli:xbrl", "xml_malformed"),
        (
            b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
            b'<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance">&e;</xbrli:xbrl>',
            "xml_dtd",
        ),
        (
            _instance(
                _fact(REVENUE, "1"),
                contexts=BASE_CONTEXTS + _duration("bad", "2025-02-30", "2025-12-31"),
            ),
            "context_invalid",
        ),
        (
            _instance(
                _fact(REVENUE, "1"),
                contexts=BASE_CONTEXTS + _duration("rev", "2025-12-31", "2025-01-01"),
            ),
            "context_invalid",
        ),
        (
            _instance(
                _fact(REVENUE, "1"), contexts=BASE_CONTEXTS + _instant("d2025", "2025-12-31")
            ),
            "context_invalid",
        ),
        (
            _instance(
                _fact(REVENUE, "1"),
                contexts=BASE_CONTEXTS
                + _duration("dt", "2025-01-01T00:00:00", "2025-12-31T00:00:00"),
            ),
            "context_invalid",
        ),
        (
            _instance(
                _fact(REVENUE, "1"),
                contexts="".join(
                    _instant(f"c{n}", "2025-12-31") for n in range(xbrl.MAX_CONTEXTS + 1)
                ),
            ),
            "too_many_contexts",
        ),
        (
            _instance(
                _fact(REVENUE, "1"),
                units=EUR
                + "".join(
                    f'<xbrli:unit id="u{n}"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
                    for n in range(xbrl.MAX_UNITS)
                ),
            ),
            "too_many_units",
        ),
        (
            _instance(
                *['<itcc-ci:TotaleAttivo contextRef="i2025" unitRef="eur">1</itcc-ci:TotaleAttivo>']
                * (xbrl.MAX_FACTS + 1)
            ),
            "too_many_facts",
        ),
    ],
    ids=lambda v: v if isinstance(v, str) else None,
)
def test_whole_file_refusals(data: bytes, code: str) -> None:
    with pytest.raises(xbrl.XbrlRejectedError) as exc:
        _read(data)
    assert exc.value.code == code


def test_parse_timeout() -> None:
    with pytest.raises(DocumentRejectedError) as exc:
        xbrl.read_instance(_instance(_fact(REVENUE, "1")), seconds=-1)
    assert exc.value.code == "parse_timeout"


@pytest.mark.parametrize(
    ("fact", "code"),
    [
        (_fact(REVENUE, "1.005"), "value_precision"),
        (_fact(REVENUE, "1e3"), "value_not_numeric"),
        (_fact(REVENUE, "1,5"), "value_not_numeric"),
        (_fact(REVENUE, " "), "value_not_numeric"),
        (_fact(REVENUE, "NaN"), "value_not_numeric"),
        (_fact(REVENUE, "1" * 41), "value_not_numeric"),
        (_fact(REVENUE, "1" + "0" * 18), "value_out_of_range"),
        (
            f'<itcc-ci:{REVENUE} contextRef="d2025" unitRef="eur"><x>1</x></itcc-ci:{REVENUE}>',
            "value_not_numeric",
        ),
        (_fact(REVENUE, "1", context="nowhere"), "context_missing"),
        (_fact(REVENUE, "1", unit="nowhere"), "unit_not_eur"),
        (_fact(REVENUE, "1", unit="usd"), "unit_not_eur"),
        (_fact(REVENUE, "1", unit="ratio"), "unit_not_eur"),
    ],
)
def test_fact_errors(fact: str, code: str) -> None:
    units = (
        EUR
        + '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
        + '<xbrli:unit id="ratio"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:EUR'
        "</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>"
        "xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>"
    )
    parsed = _read(_instance(fact, _fact(PROFIT, "5"), units=units))
    assert parsed.has_errors
    assert (code, "error") in [(i.code, i.severity) for i in parsed.issues]
    assert "CE.A.1" not in parsed.values
    for issue in parsed.issues:  # positions, never values
        assert "1.005" not in issue.location and "1e3" not in issue.location


def test_euro_prefix_must_resolve_to_iso4217_only() -> None:
    """A prefix bound anywhere to another namespace is ambiguous: no euro unit (fails
    closed, unit_not_eur), never a guess."""
    fake = EUR.replace('<xbrli:unit id="eur">', '<xbrli:unit id="eur" xmlns:iso4217="urn:not-iso">')
    parsed = _read(_instance(_fact(REVENUE, "1"), units=fake))
    assert "unit_not_eur" in _codes(parsed) and not parsed.values
    other = EUR.replace("iso4217:EUR", "cur:EUR").replace(
        '<xbrli:unit id="eur">', f'<xbrli:unit id="eur" xmlns:cur="{xbrl.ISO4217}">'
    )
    assert _read(_instance(_fact(REVENUE, "1"), units=other)).values == {"CE.A.1": Decimal("1.00")}


def test_inconsistent_duplicate_facts() -> None:
    same = _read(_instance(_fact(REVENUE, "10"), _fact(REVENUE, "10.00")))
    assert not same.issues and same.values == {"CE.A.1": Decimal("10.00")}
    different = _read(_instance(_fact(REVENUE, "10"), _fact(REVENUE, "11")))
    assert ("fact_inconsistent", f"itcc-ci:{REVENUE}") in [
        (i.code, i.location) for i in different.issues
    ]


def test_dimensional_forever_and_foreign_contexts_are_reported_and_ignored() -> None:
    contexts = (
        BASE_CONTEXTS
        + _duration(
            "dim",
            "2025-01-01",
            "2025-12-31",
            segment='<xbrli:segment><x:m xmlns:x="urn:forge-test">a</x:m></xbrli:segment>',
        )
        + f'<xbrli:context id="ever">{ENTITY}<xbrli:period><xbrli:forever/></xbrli:period>'
        "</xbrli:context>" + _instant("mid", "2025-06-30")
    )
    parsed = _read(
        _instance(
            _fact(REVENUE, "1"),
            _fact(REVENUE, "99", "dim"),
            _fact(REVENUE, "98", "ever"),
            _fact(TOTAL_ASSETS, "96", "mid"),
            contexts=contexts,
        )
    )
    assert not parsed.has_errors
    assert parsed.values == {"CE.A.1": Decimal("1.00")}
    assert parsed.comparative == {}
    ignored = {i.location for i in parsed.issues if i.code == "context_ignored"}
    assert ignored == {"context:dim", "context:ever", "context:mid"}


def test_nil_detail_and_other_concepts_are_skipped() -> None:
    detail = sorted(pci.DETAIL)[0]
    parsed = _read(
        _instance(
            _fact(REVENUE, "1"),
            _fact(PROFIT, "", xsi_nil="true"),
            _fact(detail, "123"),
            '<itcc-ci:DatiAnagraficiDenominazione contextRef="d2025">FORGE-TEST'
            "</itcc-ci:DatiAnagraficiDenominazione>",
            '<x:Other xmlns:x="urn:forge-test" contextRef="d2025" unitRef="eur">7</x:Other>',
        )
    )
    assert not parsed.issues
    assert parsed.values == {"CE.A.1": Decimal("1.00")}


def test_unmapped_concept_is_reported_when_not_zero() -> None:
    concept = next(iter(pci.UNMAPPED))
    zero = _read(_instance(_fact(REVENUE, "1"), _fact(concept, "0", "i2025")))
    assert not zero.issues
    some = _read(_instance(_fact(REVENUE, "1"), _fact(concept, "5", "i2025")))
    assert [(i.code, i.severity, i.location) for i in some.issues] == [
        ("concept_unmapped", "warning", f"itcc-ci:{concept}")
    ]


def test_deferred_tax_assets_without_maturity_split() -> None:
    concept = xbrl.IMPOSTE_ANTICIPATE
    assert pci.MAPPED[concept] == "SP.C.II.5ter"
    parsed = _read(_instance(_fact(REVENUE, "1"), _fact(concept, "40", "i2025")))
    assert [(i.code, i.severity) for i in parsed.issues] == [("breakdown_missing", "warning")]
    abbreviato = _read(
        _instance(
            _fact(REVENUE, "1"), _fact(concept, "40", "i2025"), entry="itcc-ci-abb-2018-11-04.xsd"
        )
    )
    assert not abbreviato.issues


@pytest.mark.parametrize(
    ("contexts", "code"),
    [
        (_instant("i2025", "2025-12-31"), "period_missing"),
        (
            BASE_CONTEXTS + _duration("d2", "2025-07-01", "2025-12-31"),
            "period_ambiguous",
        ),
        (_duration("long", "2023-01-01", "2025-01-01"), "period_invalid"),
    ],
)
def test_period_errors(contexts: str, code: str) -> None:
    facts = [_fact(TOTAL_ASSETS, "1", "i2025")]
    if "d2" in contexts:
        facts += [_fact(REVENUE, "1"), _fact(PROFIT, "1", "d2")]
    if "long" in contexts:
        facts = [_fact(REVENUE, "1", "long")]
    parsed = _read(_instance(*facts, contexts=contexts))
    assert code in _codes(parsed)
    assert parsed.has_errors


def test_short_year_and_no_statement_facts() -> None:
    contexts = _duration("d", "2025-04-15", "2025-12-31") + _instant("i", "2025-12-31")
    parsed = _read(
        _instance(_fact(REVENUE, "1", "d"), _fact(TOTAL_ASSETS, "2", "i"), contexts=contexts)
    )
    assert not parsed.issues
    assert parsed.period_start is not None and parsed.period_start.isoformat() == "2025-04-15"
    detail_only = _read(_instance(_fact(sorted(pci.DETAIL)[0], "1")))
    assert "no_statement_facts" in _codes(detail_only)


def test_issues_are_capped() -> None:
    facts = [_fact(REVENUE, "1")] + [
        _fact(REVENUE, "1", context=f"missing{n}") for n in range(xbrl.MAX_ISSUES + 50)
    ]
    # one location per concept: dedupe keeps one issue, so vary the concept as well
    concepts = sorted(set(pci.MAPPED) | pci.DETAIL)[: xbrl.MAX_ISSUES + 5]
    facts += [_fact(c, "1.001") for c in concepts]
    parsed = _read(_instance(*facts))
    assert len(parsed.issues) == xbrl.MAX_ISSUES + 1
    assert parsed.issues[-1].code == "issues_truncated"


def test_upload_check_reads_the_whole_document() -> None:
    """Review M3.3 F-06: well-formedness and the limits of the job are checked at upload."""
    for data, code in [
        (_instance(_fact(REVENUE, "1")) + b"<garbage", "xml_malformed"),
        (_instance(_fact(REVENUE, "1")) + b"\0" * 1000, "xml_malformed"),
        (b"<x/>" + b" " * xbrl.MAX_XBRL_BYTES, "too_large"),
        (b"\xef\xbb\xbf" + _instance(_fact(REVENUE, "1")), None),
        (b"<root/>", "not_xbrl"),
        (b"%PDF-1.7", "xml_malformed"),
        (b'<!DOCTYPE x SYSTEM "http://forge-test.invalid/x.dtd"><x/>', "xml_dtd"),
        (b" " * (2 * 1024 * 1024) + b"<x/>", "not_xbrl"),
    ]:
        if code is None:
            xbrl.check_upload(data)
            continue
        with pytest.raises(xbrl.XbrlRejectedError) as exc:
            xbrl.check_upload(data)
        assert exc.value.code == code


def test_kind_and_file_names() -> None:
    assert kind_for("application/xml") == XBRL
    assert kind_for("application/xbrl+xml") == XBRL
    assert kind_for("text/html") is None
    assert normalize_filename("C:\\x\\FORGE-TEST.XBRL", EXTENSIONS[XBRL]) == "FORGE-TEST.XBRL"
    assert normalize_filename("FORGE-TEST.xml", EXTENSIONS[XBRL]) == "FORGE-TEST.xml"
    long = normalize_filename("a" * 300 + ".xbrl", EXTENSIONS[XBRL])
    assert len(long) == 200 and long.endswith(".xbrl")
    for bad in ("FORGE-TEST.xlsx", ".xbrl", "FORGE-TEST.xbrl.exe"):
        with pytest.raises(ValueError, match=r"xbrl or \.xml"):
            normalize_filename(bad, EXTENSIONS[XBRL])


# --- upload and job ----------------------------------------------------------------------


def _upload_xbrl(
    actor: Actor, entity: str, data: bytes, *, name: str = "FORGE-TEST bilancio.xbrl", ct: str = XML
) -> Any:
    headers = {**actor.headers(), "Content-Type": ct, "X-Forge-Filename": name}
    return actor.client.post(f"/api/v1/entities/{entity}/documents", content=data, headers=headers)


def test_upload_and_extract_an_instance(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    owner, entity = _owner(new_actor)
    data = _instance(
        _fact(REVENUE, "1000"), _fact(REVENUE, "900", "d2024"), _fact(PROFIT, "-12.30")
    )
    resp = _upload_xbrl(owner, entity, data, ct="application/xbrl+xml; charset=utf-8")
    assert resp.status_code == 202, resp.text
    assert resp.json()["kind"] == "xbrl"
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    extraction = doc["extraction"]
    assert extraction["outcome"] == "succeeded", extraction
    assert extraction["method"] == "xbrl"
    assert extraction["parser_version"] == xbrl.PARSER_VERSION
    assert (extraction["schema"], extraction["complete"]) == ("ordinario", True)
    items = {(i["column"], i["code"]): i for i in extraction["items"]}
    assert Decimal(items[("current", "CE.21")]["value"]) == Decimal("-12.30")
    assert items[("comparative", "CE.A.1")]["source_ref"] == {
        "concept": f"itcc-ci:{REVENUE}",
        "context": "d2024",
    }
    assert doc["status"] in ("needs_confirmation", "needs_review")


@pytest.mark.parametrize("case", CASES)
def test_fixture_through_upload_and_job(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore, case: str
) -> None:
    expected = json.loads((FIXTURES / f"{case}.expected.json").read_text(encoding="utf-8"))
    owner, entity = _owner(new_actor)
    resp = _upload_xbrl(owner, entity, (FIXTURES / f"{case}.xbrl").read_bytes())
    assert resp.status_code == 202, resp.text
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    extraction = doc["extraction"]
    assert extraction["outcome"] == "succeeded", extraction
    items = extraction["items"]
    for column, key in (("current", "values"), ("comparative", "comparative")):
        got = {i["code"]: Decimal(i["value"]) for i in items if i["column"] == column}
        assert got == {k: Decimal(v) for k, v in expected[key].items()}
    assert doc["status"] in ("needs_confirmation", "needs_review")


JOB_REJECTIONS = {
    "value_precision": _instance(_fact(REVENUE, "1.005")),
    "value_not_numeric:exponent": _instance(_fact(REVENUE, "1e3")),
    "value_not_numeric:nan": _instance(_fact(REVENUE, "NaN")),
    "value_not_numeric:comma": _instance(_fact(REVENUE, "1,5")),
    "concept_unknown:case_variant": _instance(
        _fact(REVENUE, "1"), _fact(PROFIT[0].lower() + PROFIT[1:], "2")
    ),
    "consolidated_not_supported": _instance(
        _fact(REVENUE, "1"), entry="itcc-ci-cons-2018-11-04.xsd"
    ),
    "period_type_invalid": _instance(_fact(REVENUE, "1"), _fact(TOTAL_ASSETS, "5")),
}


@pytest.mark.parametrize("case", sorted(JOB_REJECTIONS))
def test_xbrl_content_errors_reject_the_document(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore, case: str
) -> None:
    """M3.5: errors found only by the job end in ``rejected`` with no partial effect."""
    code = case.split(":", maxsplit=1)[0]
    owner, entity = _owner(new_actor)
    resp = _upload_xbrl(owner, entity, JOB_REJECTIONS[case])
    assert resp.status_code == 202, resp.text
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    found = [i["code"] for i in doc["extraction"]["issues"]] + [doc["extraction"].get("error_code")]
    assert code in found, (code, doc["extraction"])
    _assert_no_partial_effect(owner, entity, doc, worker_engine)
    assert "1.005" not in json.dumps(doc)


def test_unknown_concepts_are_skipped_and_missing_lines_surface(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """M3.5, documented in XBRL_PCI.md: a concept outside the table is not an error (real
    filings carry hundreds of note concepts), but a statement line lost that way does not
    pass unnoticed: the mapped total no longer matches its components (V-02)."""
    total, part, lost = _concept("SP.B.I"), _concept("SP.B.I.1"), _concept("SP.B.I.7")
    misspelled = lost + "ForgeTest"
    assert misspelled not in pci.MAPPED and misspelled.lower() not in {
        c.lower() for c in pci.MAPPED
    }
    data = _instance(
        _fact(REVENUE, "1"),
        _fact(total, "100", "i2025"),
        _fact(part, "40", "i2025"),
        _fact(misspelled, "60", "i2025"),
    )
    parsed = _read(data)
    assert not parsed.issues
    assert parsed.values == {
        "CE.A.1": Decimal("1.00"),
        "SP.B.I": Decimal("100.00"),
        "SP.B.I.1": Decimal("40.00"),
    }
    owner, entity = _owner(new_actor)
    resp = _upload_xbrl(owner, entity, data)
    assert resp.status_code == 202, resp.text
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    assert doc["status"] == "needs_review"
    mismatches = [v for v in doc["review"]["validation"] if v["code"] == "V-02"]
    assert any("SP.B.I" in v["refs"] for v in mismatches), doc["review"]["validation"]
    assert doc["review"]["blocking"] is True


_VALID = _instance(_fact(REVENUE, "1"))


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><x>&a;</x>", "xml_dtd"),
        (
            _VALID.replace(
                b"<xbrli:xbrl ",
                b'<!DOCTYPE xbrli:xbrl [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><xbrli:xbrl ',
            ).replace(b"FORGE-TEST-X", b"&xxe;"),
            "xml_dtd",
        ),
        (
            _VALID.replace(
                b"<xbrli:xbrl ",
                b'<!DOCTYPE xbrli:xbrl [<!ENTITY a "aaaaaaaaaa">'
                b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
                b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">'
                b'<!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;&c;&c;">]><xbrli:xbrl ',
            ).replace(b"FORGE-TEST-X", b"&d;"),
            "xml_dtd",
        ),
        (_VALID[: len(_VALID) // 2], "xml_malformed"),
        (b'<html xmlns="http://www.w3.org/1999/xhtml"/>', "not_xbrl"),
        (b"PK\x03\x04 FORGE-TEST", "xml_malformed"),
    ],
    ids=["internal_entity", "xxe", "billion_laughs", "truncated", "xhtml", "zip"],
)
def test_xbrl_upload_refusals_leave_nothing_behind(
    new_actor: Any, document_store: LocalDocumentStore, data: bytes, code: str
) -> None:
    owner, entity = _owner(new_actor)
    resp = _upload_xbrl(owner, entity, data)
    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["code"] == code
    assert owner.request("GET", f"/api/v1/entities/{entity}/documents").json() == []
    assert not (Path(document_store._root) / str(owner.tenant_id)).exists()


def test_xbrl_request_checks(
    new_actor: Any, document_store: LocalDocumentStore, caplog: pytest.LogCaptureFixture
) -> None:
    owner, entity = _owner(new_actor)
    data = _instance(_fact(REVENUE, "1"))
    assert _upload_xbrl(owner, entity, data, ct="text/html").status_code == 415
    bad = _upload_xbrl(owner, entity, data, name="FORGE-TEST.xlsx")
    assert (bad.status_code, bad.json()["code"]) == (422, "bad_filename")
    with caplog.at_level(logging.WARNING, logger="forge.security"):
        _upload_xbrl(owner, entity, b"<!DOCTYPE x><x/>")
    assert [
        r.error_code  # type: ignore[attr-defined]
        for r in caplog.records
        if getattr(r, "event", None) == "security.upload_refused"
    ] == ["xml_dtd"]


# --- review M3.3 regressions -------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        b'<a xmlns:xbrli="http://www.xbrl.org/2003/instance">'
        + b"".join(b'<b xmlns:p%d="urn:x"/>' % n for n in range(1_100))
        + b"</a>",
        b"<a " + b" ".join(b'a%d="1"' % n for n in range(100)) + b"/>",
    ],
    ids=["namespaces", "attributes"],
)
def test_xml_limits_hold_at_upload_and_in_the_job(data: bytes) -> None:
    """F-01: namespace declarations and attributes are bounded, so memory is too."""
    for check in (xbrl.check_upload, xbrl.read_instance):
        with pytest.raises(xbrl.XbrlRejectedError) as exc:
            check(data)
        assert exc.value.code == "xml_limits"


def test_parse_deadline_runs_inside_the_parser() -> None:
    data = _instance(*[_fact(REVENUE, "1")] * 3_000)
    with pytest.raises(DocumentRejectedError) as exc:
        xbrl.check_upload(data, seconds=-1)
    assert exc.value.code == "parse_timeout"


def test_a_later_period_cannot_move_the_year() -> None:
    """F-02: one zero fact in 2026 must not turn 2025 into the comparative."""
    contexts = BASE_CONTEXTS + _duration("d2026", "2026-01-01", "2026-12-31")
    facts = [
        _fact(REVENUE, "1000"),
        _fact(TOTAL_ASSETS, "5000", "i2025"),
        _fact(REVENUE, "900", "d2024"),
        _fact(TOTAL_ASSETS, "4000", "i2024"),
    ]
    three = _read(_instance(*facts, _fact(PROFIT, "0", "d2026"), contexts=contexts))
    assert "period_ambiguous" in _codes(three) and three.has_errors
    two = _read(_instance(*facts[:2], _fact(PROFIT, "0", "d2026"), contexts=contexts))
    assert two.has_errors
    assert {"no_statement_facts", "period_ambiguous"} & set(_codes(two))
    some = _read(_instance(*facts[:2], _fact(PROFIT, "7", "d2026"), contexts=contexts))
    assert "period_ambiguous" in _codes(some)  # no balance sheet at the end of 2026
    long_prior = BASE_CONTEXTS.replace("2024-01-01", "2022-01-01")
    assert "period_invalid" in _codes(_read(_instance(*facts, contexts=long_prior)))


def test_structural_rules() -> None:
    """F-03, F-04: units, contexts, period types, entities, nesting, case, nil, version."""
    dup_units = EUR + EUR.replace("iso4217:EUR", "iso4217:USD")
    with pytest.raises(xbrl.XbrlRejectedError) as exc:
        _read(_instance(_fact(REVENUE, "1"), units=dup_units))
    assert exc.value.code == "unit_invalid"

    inner = _duration("d2025", "2025-01-01", "2025-12-31")
    hidden = f"<x:wrap xmlns:x='urn:forge-test'>{inner}</x:wrap>"
    assert "context_missing" in _codes(_read(_instance(_fact(REVENUE, "1"), contexts=hidden)))

    wrong_type = _read(_instance(_fact(REVENUE, "1", "i2025"), _fact(PROFIT, "1")))
    assert ("period_type_invalid", f"itcc-ci:{REVENUE}") in [
        (i.code, i.location) for i in wrong_type.issues
    ]

    other = _instant("other", "2025-12-31").replace("FORGE-TEST-X", "FORGE-TEST-Y")
    mixed = _read(
        _instance(
            _fact(REVENUE, "1"), _fact(TOTAL_ASSETS, "2", "other"), contexts=BASE_CONTEXTS + other
        )
    )
    assert "entity_mixed" in _codes(mixed)

    nested = f'<x:t xmlns:x="urn:forge-test">{_fact(REVENUE, "5")}</x:t>'
    for data, code in [
        (_instance(_fact(PROFIT, "1"), nested), "fact_nested"),
        (
            _instance(_fact(PROFIT, "1")).replace(
                b"</xbrli:xbrl>",
                b'<o:TotaleAttivo xmlns:o="http://www.infocamere.it/itnn/fr/itcc/ci/2017-07-06"'
                b' contextRef="i2025" unitRef="eur">1</o:TotaleAttivo></xbrli:xbrl>',
            ),
            "taxonomy_unsupported",
        ),
    ]:
        with pytest.raises(xbrl.XbrlRejectedError) as exc:
            _read(data)
        assert exc.value.code == code

    case = _read(_instance(_fact(PROFIT, "1"), _fact(REVENUE.lower(), "5")))
    assert ("concept_unknown", f"itcc-ci:{REVENUE}") in [(i.code, i.location) for i in case.issues]

    for nil in (_fact(REVENUE, "5", xsi_nil="true"), _fact(REVENUE, "", xsi_nil="maybe")):
        assert "value_not_numeric" in _codes(_read(_instance(_fact(PROFIT, "1"), nil)))


@pytest.mark.parametrize("cid", ["d\u202e1", "a b", "1abc", "x" * 65, "d\n1"])
def test_context_ids_are_ascii_names(cid: str) -> None:
    """F-05: ids from the file reach issues and source_ref, so only ASCII names."""
    with pytest.raises(xbrl.XbrlRejectedError) as exc:
        _read(_instance(_fact(REVENUE, "1"), contexts=BASE_CONTEXTS + _instant(cid, "2025-12-31")))
    assert exc.value.code == "context_invalid"


def test_pending_documents_are_limited(
    new_actor: Any, document_store: LocalDocumentStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-06: an upload costs a stored file and a job, so pending ones are capped."""
    monkeypatch.setattr(documents_module, "MAX_PENDING_DOCUMENTS", 2)
    owner, entity = _owner(new_actor)
    data = _instance(_fact(REVENUE, "1"))
    assert [_upload_xbrl(owner, entity, data).status_code for _ in range(3)] == [202, 202, 429]
    assert _upload_xbrl(owner, entity, data).json()["code"] == "too_many_pending"


def test_xlsx_sent_as_xml_is_not_a_security_event(
    new_actor: Any, document_store: LocalDocumentStore, caplog: pytest.LogCaptureFixture
) -> None:
    """F-07: a wrong file type is a mistake; a malformed part inside an .xlsx is not."""
    owner, entity = _owner(new_actor)
    with caplog.at_level(logging.WARNING, logger="forge.security"):
        resp = _upload_xbrl(owner, entity, _workbook(_statement("GD-03")))
    assert resp.json()["code"] == "xml_malformed"
    assert not [r for r in caplog.records if getattr(r, "event", None) == "security.upload_refused"]


def test_engine_failure_ends_in_a_final_state(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-08: an engine defect on accepted content still rejects the document."""

    def broken(*_: Any) -> Any:
        raise ArithmeticError

    monkeypatch.setattr(documents_module, "analyze", broken)
    owner, entity = _owner(new_actor)
    resp = _upload_xbrl(owner, entity, _instance(_fact(REVENUE, "1")))
    _drain(worker_engine, document_store)
    doc = _document(owner, resp.json()["id"])
    assert (doc["status"], doc["extraction"]["error_code"]) == ("rejected", "internal_error")
