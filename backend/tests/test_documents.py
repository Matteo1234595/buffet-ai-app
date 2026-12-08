"""Document upload and Excel template extraction (M3.2, M3_PROPOSAL §7 and §9.2).

Every refusal leaves nothing behind; every accepted file is read back exactly; messages
and issues name codes and cells, never values.
"""

from __future__ import annotations

import io
import json
import logging
import os
import struct
import threading
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from forge import worker
from forge.api.app import create_app
from forge.api.routes import documents as documents_route
from forge.config import ConfigError
from forge.finance.engine.analysis import analyze
from forge.finance.engine.chart import Schema
from forge.finance.engine.model import AnalysisParameters, Statement
from forge.ingestion import excel_template, safe_xml, xlsx
from forge.ingestion.documents import XLSX_MEDIA_TYPE, normalize_filename
from forge.ingestion.storage import (
    LocalDocumentStore,
    StorageError,
    StorageIntegrityError,
    StorageUnavailableError,
    sha256_hex,
)
from forge.platform.db import tenant_transaction
from forge.platform.jobs.queue import run_once
from forge.worker import handlers
from tests.conftest import Actor, add_member

DATASETS = Path(__file__).parent / "finance" / "golden" / "datasets"
SHEET = "xl/worksheets/sheet1.xml"


def _statement(name: str, role: str = "current") -> dict[str, Any]:
    data: dict[str, Any] = json.loads((DATASETS / f"{name}.json").read_text(encoding="utf-8"))
    statement: dict[str, Any] = data[role]
    return statement


def _workbook(statement: dict[str, Any]) -> bytes:
    comparative = statement.get("comparative") or {}
    codes = sorted(set(statement["values"]) | set(comparative))
    return excel_template.build_workbook(
        period_start=date.fromisoformat(statement["period_start"]),
        period_end=date.fromisoformat(statement["period_end"]),
        schema=statement["schema"],
        complete=statement["complete"],
        lines=[
            (
                code,
                f"FORGE-TEST voce {code}",
                Decimal(statement["values"][code]) if code in statement["values"] else None,
                Decimal(comparative[code]) if code in comparative else None,
            )
            for code in codes
        ],
    )


def _rewrite(data: bytes, replace: dict[str, str | bytes], *, drop: tuple[str, ...] = ()) -> bytes:
    """Copy of an archive with some parts replaced or added."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as src,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst,
    ):
        for info in src.infolist():
            if info.filename in drop or info.filename in replace:
                continue
            dst.writestr(info.filename, src.read(info.filename))
        for name, content in replace.items():
            dst.writestr(name, content)
    return out.getvalue()


def _sheet(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(SHEET).decode()


def _owner(new_actor: Any) -> tuple[Actor, str]:
    owner = new_actor()
    owner.create_tenant()
    return owner, owner.create_entity()


def _upload(
    actor: Actor,
    entity: str,
    data: bytes,
    *,
    name: str = "FORGE-TEST bilancio.xlsx",
    content_type: str = XLSX_MEDIA_TYPE,
) -> Any:
    headers = {**actor.headers(), "Content-Type": content_type, "X-Forge-Filename": name}
    return actor.client.post(f"/api/v1/entities/{entity}/documents", content=data, headers=headers)


def _drain(worker_engine: Engine, store: LocalDocumentStore) -> None:
    jobs = handlers(store)
    for _ in range(200):
        if not run_once(worker_engine, "FORGE-TEST-worker", jobs):
            return
    raise AssertionError("job queue did not drain")  # pragma: no cover


def _document(actor: Actor, document_id: str) -> dict[str, Any]:
    resp = actor.request("GET", f"/api/v1/documents/{document_id}")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _process(
    actor: Actor, entity: str, data: bytes, worker_engine: Engine, store: LocalDocumentStore
) -> dict[str, Any]:
    resp = _upload(actor, entity, data)
    assert resp.status_code == 202, resp.text
    assert resp.json()["status"] == "uploaded"
    _drain(worker_engine, store)
    return _document(actor, resp.json()["id"])


def _assert_no_partial_effect(
    actor: Actor, entity: str, doc: dict[str, Any], engine: Engine
) -> None:
    """M3.5 (M3_PROPOSAL §9.2): a rejected file leaves no value anywhere a later step could
    use: no extracted item, no snapshot, and the document can never be confirmed."""
    assert doc["status"] == "rejected"
    assert doc["snapshot_id"] is None
    assert doc["extraction"]["items"] == []
    assert actor.request("GET", f"/api/v1/entities/{entity}/snapshots").json() == []
    confirm = actor.request(
        "POST", f"/api/v1/documents/{doc['id']}/confirm", json={"review_token": "0" * 64}
    )
    assert confirm.status_code == 409, confirm.text
    assert actor.tenant_id is not None
    with tenant_transaction(engine, UUID(actor.tenant_id)) as conn:
        items = conn.execute(
            text("SELECT count(*) FROM extracted_item WHERE document_id = :d"),
            {"d": doc["id"]},
        ).scalar_one()
    assert items == 0


# --- exactness (exit criterion: ≥ 4 synthetic Excel files) ----------------------------------


@pytest.mark.parametrize("name", ["GD-01", "GD-03", "GD-06", "GD-07", "GD-08", "GD-14"])
def test_template_values_extracted_exactly(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore, name: str
) -> None:
    statement = _statement(name)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(statement), worker_engine, document_store)
    extraction = doc["extraction"]
    assert extraction["outcome"] == "succeeded", extraction
    assert extraction["period_start"] == statement["period_start"]
    assert extraction["period_end"] == statement["period_end"]
    assert extraction["schema"] == statement["schema"]
    assert extraction["complete"] == statement["complete"]
    items = extraction["items"]
    current = {i["code"]: Decimal(i["value"]) for i in items if i["column"] == "current"}
    comparative = {i["code"]: Decimal(i["value"]) for i in items if i["column"] == "comparative"}
    assert current == {k: Decimal(v) for k, v in statement["values"].items()}
    assert comparative == {k: Decimal(v) for k, v in (statement.get("comparative") or {}).items()}
    for item in items:
        column = "C" if item["column"] == "current" else "D"
        assert item["source_ref"]["sheet"] == "Bilancio"
        assert item["source_ref"]["cell"].startswith(column)
    expected = analyze(
        Statement(
            entity_ref=entity,
            period_start=date.fromisoformat(statement["period_start"]),
            period_end=date.fromisoformat(statement["period_end"]),
            schema=Schema(statement["schema"]),
            source_kind="excel",
            complete=statement["complete"],
            values={k: Decimal(v) for k, v in statement["values"].items()},
            comparative={k: Decimal(v) for k, v in statement["comparative"].items()}
            if statement.get("comparative")
            else None,
        ),
        None,
        AnalysisParameters(),
    ).validation
    assert doc["status"] == ("needs_review" if expected.blocking else "needs_confirmation")
    assert [v["code"] for v in extraction["validation"]] == [i.code for i in expected.items]


def test_shared_strings_dates_and_formulas(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """Codes as shared strings, dates as Excel serial numbers (1904 system), a formula
    with its cached value: all read, the formula reported as a warning."""
    statement = _statement("GD-03")
    data = _workbook(statement)
    sheet = _sheet(data)
    codes = sorted(statement["values"])
    first = codes[0]
    strings = "".join(f"<si><t>{c}</t></si>" for c in codes)
    for n, code in enumerate(codes):
        sheet = sheet.replace(
            f'<c r="A{9 + n}" t="inlineStr"><is><t>{code}</t></is></c>',
            f'<c r="A{9 + n}" t="s"><v>{n}</v></c>',
        )
    # 2024-01-01 and 2024-12-31 in the 1904 date system.
    start, end = (
        (date(2024, 1, 1) - date(1904, 1, 1)).days,
        (date(2024, 12, 31) - date(1904, 1, 1)).days,
    )
    sheet = sheet.replace(
        '<c r="B3" t="inlineStr"><is><t>2024-01-01</t></is></c>', f'<c r="B3"><v>{start}</v></c>'
    ).replace(
        '<c r="B4" t="inlineStr"><is><t>2024-12-31</t></is></c>', f'<c r="B4"><v>{end}</v></c>'
    )
    value = format(Decimal(statement["values"][first]), "f")
    sheet = sheet.replace(
        f'<c r="C9"><v>{value}</v></c>', f'<c r="C9"><f>SUM(E1:E2)</f><v>{value}</v></c>'
    )
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        wb = (
            archive.read("xl/workbook.xml")
            .decode()
            .replace("<sheets>", '<workbookPr date1904="1"/><sheets>')
        )
        rels = (
            archive.read("xl/_rels/workbook.xml.rels")
            .decode()
            .replace(
                "</Relationships>",
                '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>',
            )
        )
    workbook = _rewrite(
        data,
        {
            SHEET: sheet,
            "xl/workbook.xml": wb,
            "xl/_rels/workbook.xml.rels": rels,
            "xl/sharedStrings.xml": (
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"{strings}</sst>"
            ),
        },
    )
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, workbook, worker_engine, document_store)
    extraction = doc["extraction"]
    assert extraction["outcome"] == "succeeded", extraction
    assert (extraction["period_start"], extraction["period_end"]) == ("2024-01-01", "2024-12-31")
    assert {i["code"] for i in extraction["items"]} == set(codes)
    assert extraction["issues"] == [
        {"code": "formula_cached_value", "severity": "warning", "location": "Bilancio!C9"}
    ]


def test_blocking_validation_needs_review(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    statement = json.loads(json.dumps(_statement("GD-03")))
    leaf = next(code for code in sorted(statement["values"]) if code.startswith("SP.C."))
    statement["values"][leaf] = str(Decimal(statement["values"][leaf]) + 1000)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(statement), worker_engine, document_store)
    assert doc["status"] == "needs_review"
    assert any(v["severity"] == "error" for v in doc["extraction"]["validation"])
    assert doc["extraction"]["items"]  # values are kept for the review (M3.4)


# --- content errors: rejected in the job, with cells, without values ------------------------


def _content_case(statement: dict[str, Any], case: str) -> tuple[bytes, str]:
    """A workbook with one content error, and the cell the issue must name."""
    data = _workbook(statement)
    sheet = _sheet(data)
    first, second = sorted(statement["values"])[:2]
    cell = f'<c r="C9"><v>{format(Decimal(statement["values"][first]), "f")}</v></c>'
    changes: dict[str, tuple[str, str, str]] = {
        "value_precision": (cell, '<c r="C9"><v>0.30000000000000004</v></c>', "C9"),
        "value_not_numeric": (cell, '<c r="C9" t="inlineStr"><is><t>mille</t></is></c>', "C9"),
        "formula_without_value": (cell, '<c r="C9"><f>A1*2</f></c>', "C9"),
        "cell_error": (cell, '<c r="C9" t="e"><v>#DIV/0!</v></c>', "C9"),
        "value_out_of_range": (cell, '<c r="C9"><v>1E+18</v></c>', "C9"),
        "code_unknown": (f"<t>{first}</t>", "<t>SP.XX.NONEXISTENT</t>", "A9"),
        "code_duplicate": (f"<t>{second}</t>", f"<t>{first}</t>", "A10"),
        "template_version": (excel_template.TEMPLATE_ID, "altro-modello", "B1"),
        "schema_invalid": ("<t>ordinario</t>", "<t>consolidato</t>", "B5"),
        "period_invalid": ("<t>2024-12-31</t>", "<t>31/12/2024</t>", "B4"),
        # Review M3.2 F-06: only ASCII decimal numbers; periods shorter than 24 months.
        "value_not_numeric:underscore": (cell, '<c r="C9"><v>1_000.50</v></c>', "C9"),
        "value_not_numeric:fullwidth": (cell, '<c r="C9"><v>\uff11\uff10</v></c>', "C9"),
        "value_not_numeric:arabic_indic": (cell, '<c r="C9"><v>\u0661\u0662</v></c>', "C9"),
        "value_not_numeric:nan": (cell, '<c r="C9"><v>NaN</v></c>', "C9"),
        "period_invalid:too_long": ("<t>2024-12-31</t>", "<t>2026-01-01</t>", "B4"),
    }
    old, new, where = changes[case]
    assert old in sheet
    return _rewrite(data, {SHEET: sheet.replace(old, new, 1)}), where


@pytest.mark.parametrize(
    "case",
    [
        "value_precision",
        "value_not_numeric",
        "formula_without_value",
        "cell_error",
        "value_out_of_range",
        "code_unknown",
        "code_duplicate",
        "template_version",
        "schema_invalid",
        "period_invalid",
        "value_not_numeric:underscore",
        "value_not_numeric:fullwidth",
        "value_not_numeric:arabic_indic",
        "value_not_numeric:nan",
        "period_invalid:too_long",
    ],
)
def test_content_errors_reject_the_document(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore, case: str
) -> None:
    statement = _statement("GD-03")
    data, cell = _content_case(statement, case)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, data, worker_engine, document_store)
    assert doc["status"] == "rejected"
    extraction = doc["extraction"]
    assert extraction["outcome"] == "failed"
    assert extraction["error_code"] == "content_errors"
    code = case.split(":", maxsplit=1)[0]
    assert {"code": code, "severity": "error", "location": f"Bilancio!{cell}"} in extraction[
        "issues"
    ]
    assert extraction["items"] == []
    assert extraction["period_start"] is None
    _assert_no_partial_effect(owner, entity, doc, worker_engine)
    # No value of the statement appears anywhere in the response.
    raw = json.dumps(doc)
    assert all(v not in raw for v in statement["values"].values() if len(v) > 4)


SHEET_DOCTYPES = {
    "xxe": '<!DOCTYPE worksheet [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>',
    "billion_laughs": (
        '<!DOCTYPE worksheet [<!ENTITY lol "lol">'
        '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
        '<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">]>'
    ),
    "parameter_entity": (
        '<!DOCTYPE worksheet [<!ENTITY % ext SYSTEM "http://forge-test.invalid/x.dtd"> %ext;]>'
    ),
}


@pytest.mark.parametrize("case", sorted(SHEET_DOCTYPES))
def test_dtd_inside_a_sheet_is_refused_by_the_job(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore, case: str
) -> None:
    """The sheet is read only by the job: a DTD there (external entity, entity expansion,
    parameter entity) ends in ``rejected`` before any entity is resolved or expanded."""
    data = _workbook(_statement("GD-03"))
    sheet = _sheet(data).replace("<worksheet ", SHEET_DOCTYPES[case] + "<worksheet ", 1)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _rewrite(data, {SHEET: sheet}), worker_engine, document_store)
    assert doc["extraction"]["error_code"] == "xml_dtd"
    _assert_no_partial_effect(owner, entity, doc, worker_engine)


def test_altered_stored_file_is_an_integrity_incident(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    owner, entity = _owner(new_actor)
    resp = _upload(owner, entity, _workbook(_statement("GD-03")))
    document_id = resp.json()["id"]
    path = Path(document_store._root) / str(owner.tenant_id) / document_id
    path.write_bytes(path.read_bytes() + b"x")
    with caplog.at_level(logging.ERROR, logger="forge.security"):
        _drain(worker_engine, document_store)
    doc = _document(owner, document_id)
    assert doc["status"] == "rejected"
    assert doc["extraction"]["error_code"] == "storage_integrity"
    assert "security.document_integrity" in [getattr(r, "event", None) for r in caplog.records]


def _upload_ok(owner: Actor, entity: str, data: bytes) -> str:
    resp = _upload(owner, entity, data)
    assert resp.status_code == 202, resp.text
    document_id: str = resp.json()["id"]
    return document_id


def test_corrupt_sheet_and_bad_shared_string_are_rejected_by_the_job(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Review M3.2 F-02/F-06: errors of parts read only by the job end in ``rejected``
    with a code and a security event, never in a job stuck on retries."""
    data = _workbook(_statement("GD-03"))
    owner, entity = _owner(new_actor)
    # The sheet is stored, not deflated: damage its bytes so the CRC check fails.
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            compress = zipfile.ZIP_STORED if info.filename == SHEET else zipfile.ZIP_DEFLATED
            dst.writestr(info.filename, src.read(info.filename), compress_type=compress)
    raw = out.getvalue()
    at = raw.find(b"<sheetData>")
    corrupt = raw[:at] + b"<sheetDatb>" + raw[at + 11 :]
    shared = _sheet(data).replace(
        '<c r="A9" t="inlineStr">', '<c r="A9" t="s"><v>-1</v></c><c r="Z9" t="inlineStr">', 1
    )
    ids = {
        "corrupt_archive": _upload_ok(owner, entity, corrupt),
        "bad_shared_string": _upload_ok(owner, entity, _rewrite(data, {SHEET: shared})),
    }
    with caplog.at_level(logging.WARNING, logger="forge.security"):
        _drain(worker_engine, document_store)
    for code, document_id in ids.items():
        doc = _document(owner, document_id)
        assert (doc["status"], doc["extraction"]["error_code"]) == ("rejected", code)
        _assert_no_partial_effect(owner, entity, doc, worker_engine)
    refused = [
        r.error_code  # type: ignore[attr-defined]
        for r in caplog.records
        if getattr(r, "event", None) == "security.upload_refused"
    ]
    assert sorted(refused) == sorted(ids)


def test_parser_defect_ends_in_a_final_state(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    owner, entity = _owner(new_actor)
    document_id = _upload_ok(owner, entity, _workbook(_statement("GD-03")))

    def broken(_: bytes) -> Any:
        raise LookupError("FORGE-TEST")

    monkeypatch.setattr(excel_template, "read_statement", broken)
    with caplog.at_level(logging.ERROR, logger="forge.security"):
        _drain(worker_engine, document_store)
    doc = _document(owner, document_id)
    assert (doc["status"], doc["extraction"]["error_code"]) == ("rejected", "internal_error")
    events = [r for r in caplog.records if getattr(r, "event", None) == "security.parser_failure"]
    assert len(events) == 1
    # Review M3 closing F-05: the event names the tenant, the entity and the job.
    assert getattr(events[0], "tenant_id", None) == owner.tenant_id
    assert getattr(events[0], "entity_id", None) == entity
    assert getattr(events[0], "job_id", None)
    assert all("FORGE-TEST" not in r.getMessage() for r in caplog.records)


def test_unreadable_store_is_retried_not_rejected(
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review M3.2 F-05: a disk failure is not an integrity incident; the job is retried
    and the document stays ``uploaded`` until it can be read."""
    owner, entity = _owner(new_actor)
    document_id = _upload_ok(owner, entity, _workbook(_statement("GD-03")))

    def unreadable(_: Path) -> bytes:
        raise PermissionError("FORGE-TEST")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", unreadable)
        assert run_once(worker_engine, "FORGE-TEST-worker", handlers(document_store))
    doc = _document(owner, document_id)
    assert (doc["status"], doc["extraction"]) == ("uploaded", None)
    with tenant_transaction(worker_engine, UUID(str(owner.tenant_id))) as conn:
        job = conn.execute(
            text("SELECT status, attempts, last_error FROM job WHERE payload->>'document_id' = :d"),
            {"d": document_id},
        ).one()
    assert (job.status, job.attempts, job.last_error) == (
        "queued",
        1,
        "StorageUnavailableError",
    )


# --- refused at upload: nothing stored --------------------------------------------------------


def _flag_encrypted(data: bytes) -> bytes:
    raw = bytearray(data)
    central = raw.find(b"PK\x01\x02")
    (flags,) = struct.unpack_from("<H", raw, central + 8)
    struct.pack_into("<H", raw, central + 8, flags | 0x1)
    return bytes(raw)


def _duplicate_entry(data: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            dst.writestr(info.filename, src.read(info.filename))
        with pytest.warns(UserWarning):
            dst.writestr(SHEET, src.read(SHEET))
    return out.getvalue()


def _many_entries(data: bytes) -> bytes:
    return _rewrite(data, {f"xl/media/image{n}.xml": "<a/>" for n in range(250)})


def _bomb(data: bytes) -> bytes:
    return _rewrite(data, {"xl/worksheets/sheet2.xml": b"<a>" + b" " * (8 * 1024 * 1024) + b"</a>"})


def _bad_name(data: bytes) -> bytes:
    return _rewrite(data, {"../evil.xml": "<a/>"})


def _content_types(data: bytes, extra: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        types = archive.read("[Content_Types].xml").decode()
    return _rewrite(data, {"[Content_Types].xml": types.replace("</Types>", f"{extra}</Types>")})


BILLION_LAUGHS = (
    '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
    '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
    '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">&lol3;</Types>'
)

UPLOAD_REFUSALS: dict[str, Any] = {
    "not_xlsx": lambda d: b"%PDF-1.7 FORGE-TEST",
    "corrupt_archive": lambda d: d[: len(d) // 2],
    "encrypted": _flag_encrypted,
    "duplicate_entry": _duplicate_entry,
    "too_many_entries": _many_entries,
    "compression_ratio": _bomb,
    "bad_entry_name": _bad_name,
    "active_content:macro": lambda d: _rewrite(d, {"xl/vbaProject.bin": b"\x00macro"}),
    "active_content:embedding": lambda d: _rewrite(d, {"xl/embeddings/oleObject1.bin": b"\x00"}),
    "active_content:external": lambda d: _rewrite(
        d, {"xl/externalLinks/externalLink1.xml": "<a/>"}
    ),
    "active_content:macro_type": lambda d: _content_types(
        d,
        '<Override PartName="/xl/x.xml" '
        'ContentType="application/vnd.ms-excel.sheet.macroEnabled.main+xml"/>',
    ),
    "external_link": lambda d: _rewrite(
        d,
        {
            "xl/worksheets/_rels/sheet1.xml.rels": (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="t" Target="http://forge-test.invalid/x" '
                'TargetMode="External"/></Relationships>'
            )
        },
    ),
    "xml_dtd:xxe": lambda d: _rewrite(
        d,
        {
            "[Content_Types].xml": (
                '<?xml version="1.0"?><!DOCTYPE Types [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                "&xxe;</Types>"
            )
        },
    ),
    "xml_dtd:billion_laughs": lambda d: _rewrite(d, {"[Content_Types].xml": BILLION_LAUGHS}),
    "not_xlsx:no_workbook": lambda d: _rewrite(
        d,
        {
            "[Content_Types].xml": (
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="xml" ContentType="application/xml"/></Types>'
            )
        },
    ),
}


# Review M3.2 F-01/F-02/F-03: hostile containers seen by the independent review.
RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
SHEET_RELS = "xl/worksheets/_rels/sheet1.xml.rels"


def _sheet_rels(body: str) -> dict[str, str]:
    return {SHEET_RELS: f'<Relationships xmlns="{RELS_NS}">{body}</Relationships>'}


def _patch_eocd(data: bytes, *, total: int) -> bytes:
    raw = bytearray(data)
    pos = raw.rfind(b"PK\x05\x06")
    struct.pack_into("<HH", raw, pos + 8, total, total)
    return bytes(raw)


def _flag(bit: int) -> Any:
    def apply(data: bytes) -> bytes:
        raw = bytearray(data)
        central = raw.find(b"PK\x01\x02")
        (flags,) = struct.unpack_from("<H", raw, central + 8)
        struct.pack_into("<H", raw, central + 8, flags | bit)
        return bytes(raw)

    return apply


def _corrupt_deflate(data: bytes) -> bytes:
    """Damage the compressed bytes of the first entry ([Content_Types].xml), which the
    upload check reads: zlib or CRC errors must become a refusal, not a 500."""
    raw = bytearray(data)
    (size,) = struct.unpack_from("<I", raw, 18)
    name_len, extra_len = struct.unpack_from("<HH", raw, 26)
    start = 30 + name_len + extra_len
    for i in range(start + size // 3, start + size // 3 + 8):
        raw[i] ^= 0xFF
    return bytes(raw)


def _declared_encoding(encoding: str) -> Any:
    def apply(data: bytes) -> bytes:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            types = archive.read("[Content_Types].xml").decode()
        types = types.replace('encoding="UTF-8"', f'encoding="{encoding}"', 1)
        return _rewrite(data, {"[Content_Types].xml": types})

    return apply


UPLOAD_REFUSALS.update(
    {
        "corrupt_archive:deflate": _corrupt_deflate,
        "corrupt_archive:patched_flag": _flag(0x20),
        "corrupt_archive:zip64": lambda d: _patch_eocd(d, total=0xFFFF),
        "encrypted:strong": _flag(0x40),
        "too_many_entries:lying_end_record": lambda d: _patch_eocd(_many_entries(d), total=5),
        "xml_malformed:unknown_encoding": _declared_encoding("FORGE-TEST-NONE"),
        "xml_malformed:multibyte_encoding": _declared_encoding("Shift_JIS"),
        "xml_malformed:utf7": _declared_encoding("UTF-7"),
        "xml_malformed:too_many_elements": lambda d: _rewrite(d, _sheet_rels("<a/>" * 20_000)),
        "part_too_large:rels": lambda d: _rewrite(d, _sheet_rels(" " * (300 * 1024))),
        "archive_too_large:metadata": lambda d: _rewrite(
            d,
            {
                f"xl/m{n}/_rels/a.xml.rels": f'<Relationships xmlns="{RELS_NS}">'
                + " " * (250 * 1024)
                + "</Relationships>"
                for n in range(9)
            },
        ),
        "unsupported_part": lambda d: _rewrite(d, {"xl/misc/FORGE-TEST.docx": b"PK"}),
        "unsupported_part:chart": lambda d: _content_types(
            _rewrite(d, {"xl/charts/chart1.xml": "<a/>"}),
            '<Override PartName="/xl/charts/chart1.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.drawingml.chart+xml"/>',
        ),
        "active_content:renamed_activex": lambda d: _content_types(
            _rewrite(d, {"xl/misc/a.xml": "<a/>"}),
            '<Override PartName="/xl/misc/a.xml" '
            'ContentType="application/vnd.ms-office.activeX+xml"/>',
        ),
        "active_content:connections_type": lambda d: _content_types(
            _rewrite(d, {"xl/misc/c.xml": "<a/>"}),
            '<Override PartName="/xl/misc/c.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.spreadsheetml.connections+xml"/>',
        ),
        "active_content:ole_relationship": lambda d: _rewrite(
            d,
            _sheet_rels(
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/oleObject" Target="../misc/o.xml"/>'
            ),
        ),
        "external_link:spaced_mode": lambda d: _rewrite(
            d,
            _sheet_rels(
                '<Relationship Id="rId1" Type="t" Target="x.xml" TargetMode=" External "/>'
            ),
        ),
        "external_link:uri_target": lambda d: _rewrite(
            d, _sheet_rels('<Relationship Id="rId1" Type="t" Target="file:///etc/passwd"/>')
        ),
    }
)


@pytest.mark.parametrize("case", sorted(UPLOAD_REFUSALS))
def test_upload_refusals_leave_nothing_behind(
    new_actor: Any, document_store: LocalDocumentStore, case: str
) -> None:
    owner, entity = _owner(new_actor)
    data = UPLOAD_REFUSALS[case](_workbook(_statement("GD-03")))
    resp = _upload(owner, entity, data)
    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["code"] == case.split(":", maxsplit=1)[0]
    assert owner.request("GET", f"/api/v1/entities/{entity}/documents").json() == []
    assert not (Path(document_store._root) / str(owner.tenant_id)).exists()


def _lie_about_size(data: bytes, name: str, declared: int) -> bytes:
    """Patch the uncompressed size of one entry in both the central directory and the
    local header: the archive claims a small part that inflates to much more."""
    raw = bytearray(data)
    target = name.encode()
    pos = raw.find(b"PK\x01\x02")
    while pos != -1:
        (name_len,) = struct.unpack_from("<H", raw, pos + 28)
        if bytes(raw[pos + 46 : pos + 46 + name_len]) == target:
            (local,) = struct.unpack_from("<I", raw, pos + 42)
            struct.pack_into("<I", raw, pos + 24, declared)
            struct.pack_into("<I", raw, local + 22, declared)
            return bytes(raw)
        pos = raw.find(b"PK\x01\x02", pos + 46)
    raise AssertionError(f"{name} not in the archive")  # pragma: no cover


def test_lying_uncompressed_size_is_refused(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """M3.5: a sheet that declares 100 bytes and inflates to 4 MiB passes the declared-size
    checks at upload; the job inflates at most what was declared, the checksum of the
    truncated part fails and the file is refused as a corrupt archive."""
    data = _workbook(_statement("GD-03"))
    padded = _sheet(data).replace("</worksheet>", " " * (4 * 1024 * 1024) + "</worksheet>")
    lying = _lie_about_size(_rewrite(data, {SHEET: padded}), SHEET, 100)
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, lying, worker_engine, document_store)
    assert doc["extraction"]["error_code"] == "corrupt_archive"
    _assert_no_partial_effect(owner, entity, doc, worker_engine)


def test_archive_total_uncompressed_limit(
    new_actor: Any, monkeypatch: pytest.MonkeyPatch, document_store: LocalDocumentStore
) -> None:
    """M3.5: the sum of the declared sizes is bounded (64 MiB in production; lowered here
    so the test stays small). Random content keeps every part under the ratio check."""
    monkeypatch.setattr(xlsx, "MAX_TOTAL_UNCOMPRESSED", 200 * 1024)
    data = _workbook(_statement("GD-03"))
    parts = {f"xl/media/forge-test-{n}.png": os.urandom(50 * 1024).hex() for n in range(3)}
    owner, entity = _owner(new_actor)
    resp = _upload(owner, entity, _rewrite(data, parts))
    assert (resp.status_code, resp.json()["code"]) == (422, "archive_too_large")
    assert owner.request("GET", f"/api/v1/entities/{entity}/documents").json() == []
    assert not (Path(document_store._root) / str(owner.tenant_id)).exists()


def test_security_relevant_refusals_are_logged(
    new_actor: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """Review M3.2 F-04: an attack-shaped file leaves a security event (codes and ids,
    never content); an ordinary mistake does not."""
    owner, entity = _owner(new_actor)
    data = _workbook(_statement("GD-03"))
    with caplog.at_level(logging.WARNING, logger="forge.security"):
        _upload(owner, entity, UPLOAD_REFUSALS["xml_dtd:xxe"](data))
        _upload(owner, entity, b"%PDF-1.7 FORGE-TEST")
    events = [r for r in caplog.records if getattr(r, "event", None) == "security.upload_refused"]
    assert len(events) == 1
    event = events[0]
    assert (event.error_code, event.entity_id, event.tenant_id, event.user_id) == (  # type: ignore[attr-defined]
        "xml_dtd",
        entity,
        str(owner.tenant_id),
        owner.user_id(),
    )


def test_ordinary_excel_parts_are_accepted(
    new_actor: Any, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    """Printer settings (a .bin Excel adds by itself), a PNG and core properties pass the
    allow-list (review M3.2 F-03)."""
    data = _content_types(
        _rewrite(
            _workbook(_statement("GD-03")),
            {
                "xl/printerSettings/printerSettings1.bin": b"\x00FORGE-TEST",
                "xl/media/image1.png": b"\x89PNG FORGE-TEST",
                "docProps/core.xml": "<a/>",
            },
        ),
        '<Override PartName="/xl/printerSettings/printerSettings1.bin" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.printerSettings"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
    )
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, data, worker_engine, document_store)
    assert doc["status"] == "needs_confirmation", doc


def test_upload_checks_are_bounded(
    new_actor: Any, monkeypatch: pytest.MonkeyPatch, document_store: LocalDocumentStore
) -> None:
    """Review M3.2 F-01: with every check slot taken, an upload is refused with 503 rather
    than queued without limit; nothing is stored."""
    owner, entity = _owner(new_actor)
    monkeypatch.setattr(documents_route, "_check_slots", threading.BoundedSemaphore(1))
    monkeypatch.setattr(documents_route, "UPLOAD_CHECK_WAIT_SECONDS", 0.01)
    documents_route._check_slots.acquire()
    try:
        resp = _upload(owner, entity, _workbook(_statement("GD-03")))
    finally:
        documents_route._check_slots.release()
    assert resp.status_code == 503
    assert resp.json()["code"] == "busy"
    assert not (Path(document_store._root) / str(owner.tenant_id)).exists()


def test_upload_request_checks(new_actor: Any, document_store: LocalDocumentStore) -> None:
    owner, entity = _owner(new_actor)
    data = _workbook(_statement("GD-03"))
    assert _upload(owner, entity, data, content_type="application/pdf").status_code == 415
    assert _upload(owner, entity, data, name="bilancio.xlsm").json()["code"] == "bad_filename"
    assert _upload(owner, entity, data, name="").json()["code"] == "bad_filename"
    assert _upload(owner, entity, b"").json()["code"] == "empty_file"
    too_big = _upload(owner, entity, b"PK\x03\x04" + b"\x00" * (21 * 1024 * 1024))
    assert too_big.status_code == 413
    assert owner.request("GET", f"/api/v1/entities/{entity}/documents").json() == []
    assert not (Path(document_store._root) / str(owner.tenant_id)).exists()
    # The display name is normalised: last path segment, no control characters.
    resp = _upload(owner, entity, data, name="..%2F..%2Fetc%2FFORGE-TEST%09bil%0Aancio.xlsx")
    assert resp.status_code == 202, resp.text
    assert resp.json()["original_name"] == "FORGE-TEST bil ancio.xlsx"
    key = Path(document_store._root) / str(owner.tenant_id) / resp.json()["id"]
    assert key.exists() and oct(key.stat().st_mode & 0o777) == "0o600"


def test_json_bodies_are_limited(new_actor: Any) -> None:
    owner, _ = _owner(new_actor)
    big = {"legal_name": "FORGE-TEST " + "x" * (2 * 1024 * 1024), "fiscal_year_end": "12-31"}
    assert owner.request("POST", "/api/v1/entities", json=big).status_code == 413

    def chunks() -> Any:
        for _ in range(40):
            yield b"x" * 65536

    resp = owner.client.post(
        "/api/v1/entities",
        content=chunks(),
        headers={**owner.headers(), "Content-Type": "application/json"},
    )
    assert resp.status_code == 413


def test_storage_not_configured_answers_503(settings: Any, engine: Engine, new_actor: Any) -> None:
    owner, entity = _owner(new_actor)
    app = create_app(settings, engine=engine, verifier=owner.client.app.state.verifier)  # type: ignore[attr-defined]
    with TestClient(app) as http:
        resp = http.post(
            f"/api/v1/entities/{entity}/documents",
            content=b"PK",
            headers={
                **owner.headers(),
                "Content-Type": XLSX_MEDIA_TYPE,
                "X-Forge-Filename": "a.xlsx",
            },
        )
    assert resp.status_code == 503


# --- access, audit, idempotency ---------------------------------------------------------------


def test_access_follows_the_entity_and_is_audited(
    admin: psycopg.Connection[Any],
    new_actor: Any,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
) -> None:
    owner, entity = _owner(new_actor)
    data = _workbook(_statement("GD-03"))
    doc = _process(owner, entity, data, worker_engine, document_store)
    viewer = new_actor(amr=["pwd"])
    add_member(admin, str(owner.tenant_id), viewer.user_id(), "viewer")
    viewer.tenant_id = owner.tenant_id
    assert viewer.request("GET", f"/api/v1/documents/{doc['id']}").status_code == 404
    assert viewer.request("GET", f"/api/v1/entities/{entity}/documents").status_code == 404
    owner.request(
        "PUT", f"/api/v1/entities/{entity}/access/{viewer.user_id()}", json={"access_level": "read"}
    )
    assert viewer.request("GET", f"/api/v1/documents/{doc['id']}").status_code == 200
    assert _upload(viewer, entity, data).status_code == 403
    events = owner.request("GET", "/api/v1/audit-events").json()["items"]
    actions = [e["action"] for e in events]
    assert {"document.upload", "document.extract", "authz.denied"} <= set(actions)
    extract = next(e for e in events if e["action"] == "document.extract")
    assert extract["actor_type"] == "system"
    assert extract["payload"]["status"] == "needs_confirmation"


def test_extraction_runs_once(
    new_actor: Any, engine: Engine, worker_engine: Engine, document_store: LocalDocumentStore
) -> None:
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    tenant = UUID(str(owner.tenant_id))
    with tenant_transaction(engine, tenant) as conn:
        conn.execute(
            text(
                "INSERT INTO job (id, tenant_id, kind, payload) VALUES "
                "(gen_random_uuid(), :t, 'document.extract', CAST(:p AS jsonb))"
            ),
            {"t": tenant, "p": json.dumps({"document_id": doc["id"]})},
        )
    _drain(worker_engine, document_store)
    with tenant_transaction(engine, tenant) as conn:
        runs = conn.execute(
            text("SELECT count(*) FROM extraction_run WHERE document_id = :d"), {"d": doc["id"]}
        ).scalar_one()
    assert runs == 1


def test_document_records_are_protected(
    new_actor: Any,
    admin: psycopg.Connection[Any],
    engine: Engine,
    worker_engine: Engine,
    document_store: LocalDocumentStore,
) -> None:
    owner, entity = _owner(new_actor)
    doc = _process(owner, entity, _workbook(_statement("GD-03")), worker_engine, document_store)
    tenant = UUID(str(owner.tenant_id))
    with (
        pytest.raises(DBAPIError, match="permission denied"),
        tenant_transaction(engine, tenant) as conn,
    ):
        conn.execute(
            text("UPDATE source_document SET original_name = 'x.xlsx' WHERE id = :d"),
            {"d": doc["id"]},
        )
    # Extraction results are written only by the worker (review M3.2 F-07); the API
    # inserts documents without choosing their status.
    for statement in (
        "INSERT INTO extraction_run (tenant_id) VALUES (:t)",
        "INSERT INTO extracted_item (tenant_id) VALUES (:t)",
        "INSERT INTO source_document (tenant_id, status) VALUES (:t, 'confirmed')",
    ):
        with (
            pytest.raises(DBAPIError, match="permission denied"),
            tenant_transaction(engine, tenant) as conn,
        ):
            conn.execute(text(statement), {"t": tenant})
    with pytest.raises(psycopg.errors.CheckViolation):
        admin.execute("UPDATE source_document SET status = 'uploaded' WHERE id = %s", (doc["id"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        admin.execute(
            "UPDATE source_document SET sha256 = repeat('0', 64) WHERE id = %s", (doc["id"],)
        )
    # 'confirmed' needs a snapshot of the document (M3.4); 'rejected' is final as well.
    admin.execute("UPDATE source_document SET status = 'rejected' WHERE id = %s", (doc["id"],))
    # A final state accepts no UPDATE at all, not even one that keeps the status.
    for status in ("needs_review", "rejected", "uploaded", "confirmed"):
        with pytest.raises(psycopg.errors.CheckViolation):
            admin.execute(
                "UPDATE source_document SET status = %s WHERE id = %s", (status, doc["id"])
            )
    for statement in (
        "DELETE FROM source_document WHERE id = %s",
        "DELETE FROM extraction_run WHERE document_id = %s",
        "UPDATE extracted_item SET value = 0 WHERE document_id = %s",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            admin.execute(statement, (doc["id"],))
    for table in ("source_document", "extraction_run", "extracted_item"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            admin.execute(f"TRUNCATE {table} CASCADE")


# --- units --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Bilancio 2024.xlsx", "Bilancio 2024.xlsx"),
        ("C:\\Users\\x\\FORGE-TEST.XLSX", "FORGE-TEST.XLSX"),
        ("a\u0000b\u0085c.xlsx", "a b c.xlsx"),
        ("x" * 300 + ".xlsx", "x" * 195 + ".xlsx"),
    ],
)
def test_normalize_filename(raw: str, expected: str) -> None:
    assert normalize_filename(raw) == expected


@pytest.mark.parametrize("raw", ["", ".xlsx", "bilancio.xls", "bilancio.xlsx.exe", "../"])
def test_normalize_filename_refuses(raw: str) -> None:
    with pytest.raises(ValueError, match="xlsx"):
        normalize_filename(raw)


def test_display_text_drops_format_characters() -> None:
    """Review M3.2 F-08: bidi overrides and zero-width characters cannot disguise a name."""
    assert excel_template.display_text("FORGE\u200b-TEST\u202e xslx.exe\u2028x") == (
        "FORGE-TEST xslx.exe x"
    )
    assert normalize_filename("FORGE-TEST\u202egpj.xlsx") == "FORGE-TESTgpj.xlsx"


def test_store_root_is_private_and_errors_are_split(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review M3.2 F-05/F-09: a new root is 0700; a missing object is an integrity
    incident, an unreadable one is a retryable failure."""
    store = LocalDocumentStore(tmp_path / "new-root")
    assert oct((tmp_path / "new-root").stat().st_mode & 0o777) == "0o700"
    tenant, doc = UUID(int=1), UUID(int=3)
    with pytest.raises(StorageIntegrityError):
        store.get(tenant, f"{tenant}/{doc}", "0" * 64)
    key = store.put(tenant, doc, b"FORGE-TEST")

    def unreadable(_: Path) -> bytes:
        raise OSError("FORGE-TEST")

    monkeypatch.setattr(Path, "read_bytes", unreadable)
    with pytest.raises(StorageUnavailableError):
        store.get(tenant, key, sha256_hex(b"FORGE-TEST"))


def test_store_keys_are_bound_to_the_tenant(tmp_path: Path) -> None:
    """ISO-08: a key of tenant A cannot be read with tenant B, nor overwritten."""
    store = LocalDocumentStore(tmp_path)
    a, b, doc = UUID(int=1), UUID(int=2), UUID(int=3)
    key = store.put(a, doc, b"FORGE-TEST")
    sha = sha256_hex(b"FORGE-TEST")
    assert store.get(a, key, sha) == b"FORGE-TEST"
    for tenant, k in ((b, key), (a, f"{a}/../{b}"), (a, "../../etc/passwd")):
        with pytest.raises(StorageError):
            store.get(tenant, k, sha)
    with pytest.raises(StorageError):
        store.put(a, doc, b"other")
    with pytest.raises(StorageError):
        store.get(a, key, "0" * 64)


def test_worker_requires_its_configuration_and_stops_on_signal(
    monkeypatch: pytest.MonkeyPatch, test_db: Any, signing_key: Any, tmp_path: Path
) -> None:
    for name, value in {
        "FORGE_ENV": "test",
        "FORGE_DATABASE_URL": test_db.app_url,
        "FORGE_OIDC_ISSUER": "https://idp.forge-test.invalid/",
        "FORGE_OIDC_AUDIENCE": "forge-test",
        "FORGE_OIDC_STATIC_PUBLIC_KEY_FILE": str(signing_key.public_key_file),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("FORGE_WORKER_DATABASE_URL", raising=False)
    monkeypatch.delenv("FORGE_DOCUMENT_STORAGE_DIR", raising=False)
    with pytest.raises(ConfigError, match="FORGE_WORKER_DATABASE_URL"):
        worker.main()
    monkeypatch.setenv("FORGE_WORKER_DATABASE_URL", test_db.worker_url)
    with pytest.raises(ConfigError, match="FORGE_DOCUMENT_STORAGE_DIR"):
        worker.main()
    monkeypatch.setenv("FORGE_DOCUMENT_STORAGE_DIR", str(tmp_path))

    signals: dict[int, Any] = {}
    monkeypatch.setattr(worker.signal, "signal", signals.__setitem__)
    calls: list[str] = []

    def idle(*_: Any) -> bool:
        calls.append("run")
        return False

    def sleep(_: float) -> None:
        signals[worker.signal.SIGTERM](worker.signal.SIGTERM, None)

    monkeypatch.setattr(worker, "run_once", idle)
    monkeypatch.setattr(worker.time, "sleep", sleep)
    worker.main()
    assert calls == ["run"]


@pytest.mark.parametrize(
    "payload",
    [
        b'<!DOCTYPE a SYSTEM "file:///etc/passwd"><a/>',
        b'<!DOCTYPE a [<!ENTITY % p SYSTEM "http://forge-test.invalid/x"> %p;]><a/>',
        '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'.encode(
            "utf-16"
        ),
        b'<!DOCTYPE a [<!NOTATION n SYSTEM "x">]><a/>',
    ],
)
def test_safe_xml_refuses_any_dtd(payload: bytes) -> None:
    with pytest.raises(safe_xml.UnsafeXmlError):
        safe_xml.parse(payload)


@pytest.mark.parametrize(
    "payload", [b"<a>", b"<a>&undefined;</a>", b"<a>" * 70 + b"</a>" * 70, b"<a/>" + b" " * 40]
)
def test_safe_xml_malformed_deep_or_large(payload: bytes) -> None:
    with pytest.raises(safe_xml.MalformedXmlError):
        safe_xml.parse(payload, max_bytes=40)


@pytest.mark.parametrize(
    "payload",
    [
        b'<?xml version="1.0" encoding="FORGE-TEST"?><a/>',
        b'<?xml version="1.0" encoding="Shift_JIS"?><a/>',
        b"<a>" + b"<b/>" * 11 + b"</a>",
    ],
)
def test_safe_xml_maps_encoding_errors_and_caps_elements(payload: bytes) -> None:
    """Review M3.2 F-01/F-02: every parser error is MalformedXmlError; elements counted."""
    with pytest.raises(safe_xml.MalformedXmlError):
        safe_xml.parse(payload, max_elements=10)


def test_safe_xml_keeps_namespaces() -> None:
    root = safe_xml.parse(b'<a xmlns="urn:x" xmlns:r="urn:r"><b r:id="1">t&amp;u</b></a>')
    assert root.tag == "{urn:x}a"
    assert root[0].attrib == {"{urn:r}id": "1"}
    assert root[0].text == "t&u"
