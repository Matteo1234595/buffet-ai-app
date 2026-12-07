"""Forge Excel statement template, version ``forge-bilancio-v1``: reader and writer.

Layout of the sheet ``Bilancio`` (one statement per file; the comparative column is the
previous year as published in this statement):

=====  =====================================  =============================================
Cell   Content                                Rule
=====  =====================================  =============================================
B1     ``forge-bilancio-v1``                  template identifier, exact
B3     period start                           ISO date text (``2024-01-01``) or Excel date
B4     period end                             as B3
B5     schema                                 ``ordinario`` / ``abbreviato`` / ``micro``
B6     complete statement                     ``sì`` / ``no`` (also ``si``, TRUE/FALSE)
A9…    canonical code (``SP.C.IV``, ``CE.A.1``)  one row per line, no duplicates
B9…    label                                  free text, displayed only
C9…    amount of the year                     number, at most 2 decimals
D9…    comparative amount (optional)          number, at most 2 decimals
=====  =====================================  =============================================

The reader never rounds and never guesses: a value with more than two decimals, a text
in a value cell, a formula without a cached value or an unknown code is an error with
its cell reference. Messages and issues carry codes and positions, never values (C4).
"""

from __future__ import annotations

import io
import re
import time
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape  # nosec B406 - escapes text we write, parses nothing

from forge.finance.engine.chart import NODES, Schema
from forge.finance.persistence.snapshots import period_too_long
from forge.ingestion.safe_xml import Element
from forge.ingestion.xlsx import WORKBOOK_MAIN, XlsxPackage, XlsxRejectedError

TEMPLATE_ID = "forge-bilancio-v1"
SHEET_NAME = "Bilancio"
FIRST_LINE_ROW = 9
MAX_LINE_ROWS = 2000
MAX_SHARED_STRINGS = 50_000
MAX_LABEL = 200
PARSE_SECONDS = 10.0
_AMOUNT_LIMIT = Decimal(10) ** 18
_CENT = Decimal("0.01")
# ASCII decimal lexicon (review M3.2 F-06): Decimal() alone also accepts "1_000.50",
# Arabic-Indic or fullwidth digits, NaN and Infinity.
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?")
_MAX_NUMBER_TEXT = 64
_DIGITS = re.compile(r"[0-9]{1,9}")


def _parse_number(text: str) -> Decimal | None:
    if len(text) > _MAX_NUMBER_TEXT or not _NUMBER.fullmatch(text):
        return None
    return Decimal(text)


_DISPLAY_MAP = {"Cc": " ", "Zl": " ", "Zp": " ", "Cf": ""}


def display_text(raw: str) -> str:
    """Text for display only: NFC, without control or format characters (bidi overrides,
    zero-width characters: review M3.2 F-08), spaces collapsed."""
    text = unicodedata.normalize("NFC", raw)
    cleaned = "".join(_DISPLAY_MAP.get(unicodedata.category(ch), ch) for ch in text)
    return " ".join(cleaned.split())


MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DOC_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_CELL_REF = re.compile(r"^([A-Z]{1,3})([1-9][0-9]{0,6})$")
_ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_YES = {"sì", "si", "true", "1", "vero"}
_NO = {"no", "false", "0", "falso"}


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # "error" | "warning"
    location: str  # "Bilancio!C12", never a value

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "location": self.location}


@dataclass
class ParsedStatement:
    period_start: date | None = None
    period_end: date | None = None
    schema: Schema | None = None
    complete: bool | None = None
    values: dict[str, Decimal] = field(default_factory=dict)
    comparative: dict[str, Decimal] = field(default_factory=dict)
    cells: dict[tuple[str, str], str] = field(default_factory=dict)  # (column, code) → ref
    labels: dict[str, str] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)


@dataclass(frozen=True)
class _Cell:
    kind: str  # "number" | "text" | "bool" | "error" | "empty"
    text: str
    formula: bool


class _Deadline:
    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def check(self) -> None:
        if time.monotonic() > self._end:
            raise XlsxRejectedError("parse_timeout")


def _shared_strings(package: XlsxPackage) -> list[str]:
    if not package.has("xl/sharedStrings.xml"):
        return []
    root = package.xml("xl/sharedStrings.xml")
    items = root.findall(f"{MAIN_NS}si")
    if len(items) > MAX_SHARED_STRINGS:
        raise XlsxRejectedError("too_many_strings")
    # Plain text or rich text runs; phonetic runs (rPh) are not part of the value.
    return [
        "".join(
            t.text or "" for t in si.findall(f"{MAIN_NS}t") + si.findall(f"{MAIN_NS}r/{MAIN_NS}t")
        )
        for si in items
    ]


def _sheet_part(package: XlsxPackage) -> tuple[str, bool]:
    workbook = package.xml("xl/workbook.xml")
    pr = workbook.find(f"{MAIN_NS}workbookPr")
    date1904 = pr is not None and (pr.get("date1904") or "").lower() in ("1", "true")
    rels = package.relationships("xl/workbook.xml")
    sheets = workbook.find(f"{MAIN_NS}sheets")
    for sheet in [] if sheets is None else list(sheets):
        if sheet.get("name") == SHEET_NAME:
            target = rels.get(sheet.get(f"{DOC_REL_NS}id") or "")
            if target and package.has(target):
                return target, date1904
    raise XlsxRejectedError("template_sheet_missing")


def _cells(
    package: XlsxPackage, part: str, strings: list[str], deadline: _Deadline
) -> dict[str, _Cell]:
    root = package.xml(part)
    data = root.find(f"{MAIN_NS}sheetData")
    out: dict[str, _Cell] = {}
    if data is None:
        return out
    for n, cell in enumerate(data.iter(f"{MAIN_NS}c")):
        if n % 500 == 0:
            deadline.check()
        ref = cell.get("r") or ""
        match = _CELL_REF.match(ref)
        if not match or match.group(1) not in ("A", "B", "C", "D"):
            continue  # cells outside the template columns are ignored
        if int(match.group(2)) >= FIRST_LINE_ROW + MAX_LINE_ROWS:
            raise XlsxRejectedError("too_many_rows")
        out[ref] = _decode(cell, strings)
    return out


def _decode(cell: Element, strings: list[str]) -> _Cell:
    kind_attr = cell.get("t") or "n"
    formula = cell.find(f"{MAIN_NS}f") is not None
    v = cell.find(f"{MAIN_NS}v")
    raw = v.text if v is not None and v.text is not None else None
    if kind_attr == "inlineStr":
        raw = "".join(t.text or "" for t in cell.iter(f"{MAIN_NS}t")) or None
        kind_attr = "str"
    elif kind_attr == "s" and raw is not None:
        index = raw.strip()
        if not _DIGITS.fullmatch(index) or int(index) >= len(strings):
            raise XlsxRejectedError("bad_shared_string")
        raw = strings[int(index)] or None
        kind_attr = "str"
    if raw is None:
        return _Cell("empty", "", formula)
    kind = {"str": "text", "b": "bool", "e": "error"}.get(kind_attr, "number")
    return _Cell(kind, "" if kind == "error" else raw.strip() if kind == "number" else raw, formula)


def _loc(ref: str) -> str:
    return f"{SHEET_NAME}!{ref}"


def _text(cells: dict[str, _Cell], ref: str) -> str:
    cell = cells.get(ref)
    return "" if cell is None else unicodedata.normalize("NFC", cell.text).strip()


def _date(cells: dict[str, _Cell], ref: str, date1904: bool, issues: list[Issue]) -> date | None:
    cell = cells.get(ref)
    try:
        if cell is not None and cell.kind == "text" and _ISO_DATE.match(cell.text.strip()):
            return date.fromisoformat(cell.text.strip())
        if cell is not None and cell.kind == "number":
            serial = _parse_number(cell.text)
            if (
                serial is not None
                and serial == serial.to_integral_value()
                and 61 <= serial <= 2_958_465
            ):
                base = date(1904, 1, 1) if date1904 else date(1899, 12, 30)
                return base + timedelta(days=int(serial))
    except (ValueError, InvalidOperation, OverflowError):
        pass
    issues.append(Issue("period_invalid", "error", _loc(ref)))
    return None


def _amount_error(cell: _Cell) -> tuple[str, Decimal | None]:
    """The error code for a value cell, or ``""`` and its exact value."""
    if cell.kind == "empty":
        return ("formula_without_value" if cell.formula else "", None)
    if cell.kind == "error":
        return "cell_error", None
    value = None
    if cell.kind == "number":
        value = _parse_number(cell.text)
    if value is None or not value.is_finite():
        return "value_not_numeric", None
    if value.copy_abs() >= _AMOUNT_LIMIT:
        return "value_out_of_range", None
    if value != value.quantize(_CENT):
        # Never rounded: Excel may hold 0.30000000000000004 where the user saw 0.30.
        return "value_precision", None
    return "", value


def _amount(cell: _Cell, ref: str, issues: list[Issue]) -> Decimal | None:
    code, value = _amount_error(cell)
    if code:
        issues.append(Issue(code, "error", _loc(ref)))
    if value is None:
        return None
    if cell.formula:
        issues.append(Issue("formula_cached_value", "warning", _loc(ref)))
    value = value.quantize(_CENT)
    return value.copy_abs() if value.is_zero() else value


def _header(cells: dict[str, _Cell], date1904: bool, out: ParsedStatement) -> None:
    issues = out.issues
    out.period_start = _date(cells, "B3", date1904, issues)
    out.period_end = _date(cells, "B4", date1904, issues)
    if (
        out.period_start
        and out.period_end
        and (out.period_end < out.period_start or period_too_long(out.period_start, out.period_end))
    ):
        issues.append(Issue("period_invalid", "error", _loc("B4")))
    try:
        out.schema = Schema(_text(cells, "B5").lower())
    except ValueError:
        issues.append(Issue("schema_invalid", "error", _loc("B5")))
    complete = _text(cells, "B6").lower()
    if complete in _YES or complete in _NO:
        out.complete = complete in _YES
    else:
        issues.append(Issue("complete_invalid", "error", _loc("B6")))


def _line(cells: dict[str, _Cell], row: int, out: ParsedStatement) -> None:
    issues = out.issues
    code = _text(cells, f"A{row}")
    amounts = {col: cells.get(f"{col}{row}") for col in ("C", "D")}
    if not code:
        if any(c is not None and (c.kind != "empty" or c.formula) for c in amounts.values()):
            issues.append(Issue("code_missing", "error", _loc(f"A{row}")))
        return
    problem = (
        "code_unknown" if code not in NODES else "code_duplicate" if code in out.labels else ""
    )
    if problem:
        issues.append(Issue(problem, "error", _loc(f"A{row}")))
        return
    out.labels[code] = display_text(_text(cells, f"B{row}"))[:MAX_LABEL]
    for col, column, target in (
        ("C", "current", out.values),
        ("D", "comparative", out.comparative),
    ):
        cell = amounts[col]
        value = None if cell is None else _amount(cell, f"{col}{row}", issues)
        if value is not None:
            target[code] = value
            out.cells[(column, code)] = f"{col}{row}"


def read_statement(data: bytes, *, seconds: float = PARSE_SECONDS) -> ParsedStatement:
    """Read a template workbook. Container problems raise ``XlsxRejectedError``; content
    problems are returned as issues with their cell."""
    deadline = _Deadline(seconds)
    package = XlsxPackage.open(data)
    part, date1904 = _sheet_part(package)
    strings = _shared_strings(package)
    deadline.check()
    cells = _cells(package, part, strings, deadline)
    out = ParsedStatement()
    if _text(cells, "B1") != TEMPLATE_ID:
        out.issues.append(Issue("template_version", "error", _loc("B1")))
        return out
    _header(cells, date1904, out)
    for row in range(FIRST_LINE_ROW, FIRST_LINE_ROW + MAX_LINE_ROWS):
        if row % 500 == 0:
            deadline.check()
        _line(cells, row, out)
    if not out.values and not out.has_errors:
        out.issues.append(Issue("statement_empty", "error", _loc(f"C{FIRST_LINE_ROW}")))
    return out


# --- writer -------------------------------------------------------------------------------


def _col(ref_col: str, row: int) -> str:
    return f"{ref_col}{row}"


def _inline(ref: str, text: str) -> str:
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'


def _number(ref: str, value: Decimal) -> str:
    return f'<c r="{ref}"><v>{format(value, "f")}</v></c>'


_CT_RELS = "application/vnd.openxmlformats-package.relationships+xml"
_CT_SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def build_workbook(
    *,
    period_start: date | None = None,
    period_end: date | None = None,
    schema: str = "",
    complete: bool | None = None,
    lines: list[tuple[str, str, Decimal | None, Decimal | None]] | None = None,
) -> bytes:
    """A template workbook, empty or filled. ``lines``: (code, label, current, comparative).

    Uses inline strings and plain numbers only: the result opens in spreadsheet
    applications and is read back exactly by :func:`read_statement`."""
    rows: list[str] = []

    def row(n: int, cells: list[str]) -> None:
        rows.append(f'<row r="{n}">{"".join(cells)}</row>')

    row(1, [_inline("A1", "Modello Forge"), _inline("B1", TEMPLATE_ID)])
    row(
        3,
        [
            _inline("A3", "Inizio esercizio"),
            _inline("B3", period_start.isoformat() if period_start else ""),
        ],
    )
    row(
        4,
        [
            _inline("A4", "Fine esercizio"),
            _inline("B4", period_end.isoformat() if period_end else ""),
        ],
    )
    row(5, [_inline("A5", "Schema (ordinario/abbreviato/micro)"), _inline("B5", schema)])
    row(
        6,
        [
            _inline("A6", "Bilancio completo (sì/no)"),
            _inline("B6", "" if complete is None else ("sì" if complete else "no")),
        ],
    )
    row(
        8,
        [
            _inline("A8", "Codice"),
            _inline("B8", "Voce"),
            _inline("C8", "Esercizio"),
            _inline("D8", "Esercizio precedente"),
        ],
    )
    for n, (code, label, current, comparative) in enumerate(lines or [], start=FIRST_LINE_ROW):
        cells = [_inline(_col("A", n), code), _inline(_col("B", n), label)]
        if current is not None:
            cells.append(_number(_col("C", n), current))
        if comparative is not None:
            cells.append(_number(_col("D", n), comparative))
        row(n, cells)

    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(rows)}</sheetData></worksheet>"
    )
    parts = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="{_CT_RELS}"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{WORKBOOK_MAIN}"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_CT_SHEET}"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{_REL_TYPE}/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{SHEET_NAME}" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{_REL_TYPE}/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": sheet,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return buffer.getvalue()
