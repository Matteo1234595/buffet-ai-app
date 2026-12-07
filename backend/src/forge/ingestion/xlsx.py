"""Office Open XML (.xlsx) container checks and part reading, standard library only.

An .xlsx is a zip archive. Before any part is parsed the whole container is checked
(M3_PROPOSAL §7): size, the central directory (read from the end record before
``zipfile`` touches it), number of entries, entry names, flags, compression method and
ratio, encryption, content types (allow-list), relationship types (deny-list of active
or linked content) and external targets. Package metadata parts (``[Content_Types].xml``
and every ``.rels``) have small byte and element limits of their own, so the check at
upload stays cheap (review M3.2 F-01). Parts are then read in streaming with the
declared sizes enforced, so a header that lies about sizes cannot inflate memory; any
error of the zip, deflate or XML layers becomes a refusal code (review M3.2 F-02).
"""

from __future__ import annotations

import io
import posixpath
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass

from forge.ingestion import safe_xml
from forge.ingestion.safe_xml import Element

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # FR-ING-08
MAX_ENTRIES = 200
MAX_CENTRAL_DIRECTORY = 256 * 1024
MAX_TOTAL_UNCOMPRESSED = 64 * 1024 * 1024
MAX_PART_BYTES = safe_xml.MAX_XML_BYTES
MAX_META_PART_BYTES = 256 * 1024  # [Content_Types].xml and each .rels
MAX_META_TOTAL_BYTES = 2 * 1024 * 1024
MAX_META_ELEMENTS = 10_000
MAX_RATIO = 100  # uncompressed / compressed, checked on entries above RATIO_FLOOR
RATIO_FLOOR = 1024 * 1024
_CHUNK = 64 * 1024

CT_NS = "{http://schemas.openxmlformats.org/package/2006/content-types}"
REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CONTENT_TYPES = "[Content_Types].xml"
WORKBOOK_MAIN = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"

_SML = "application/vnd.openxmlformats-officedocument.spreadsheetml."
_OFFICE = "application/vnd.openxmlformats-officedocument."
# Every part must have one of these content types (review M3.2 F-03). What is not here
# (macros, ActiveX, OLE objects, external links, connections, query tables, web
# extensions, Power Pivot, pivot caches, charts) is refused.
ALLOWED_CONTENT_TYPES = frozenset(
    ct.lower()
    for ct in (
        WORKBOOK_MAIN,
        f"{_SML}worksheet+xml",
        f"{_SML}sharedStrings+xml",
        f"{_SML}styles+xml",
        f"{_SML}calcChain+xml",
        f"{_SML}comments+xml",
        f"{_SML}table+xml",
        f"{_SML}sheetMetadata+xml",
        f"{_SML}printerSettings",
        f"{_OFFICE}theme+xml",
        f"{_OFFICE}extended-properties+xml",
        f"{_OFFICE}custom-properties+xml",
        f"{_OFFICE}customXmlProperties+xml",
        f"{_OFFICE}vmlDrawing",
        f"{_OFFICE}drawing+xml",
        "application/vnd.openxmlformats-package.core-properties+xml",
        "application/vnd.openxmlformats-package.relationships+xml",
        "application/vnd.ms-excel.threadedcomments+xml",
        "application/vnd.ms-excel.person+xml",
        "application/vnd.ms-office.classificationlabels+xml",
        "application/xml",
        "image/png",
        "image/jpeg",
        "image/gif",
    )
)
# Content types that name active content: refused as such, before the allow-list.
_FORBIDDEN_CONTENT_MARKERS = (
    "macroenabled",
    "vbaproject",
    "sheet.binary",
    "oleobject",
    "activex",
    "control",
    "externallink",
    "connections",
    "querytable",
    "webextension",
)
# Relationship types (last path segment, lower case) that link active or external content.
_FORBIDDEN_RELATIONSHIPS = frozenset(
    {
        "vbaproject",
        "vbaprojectsignature",
        "oleobject",
        "package",
        "control",
        "activexcontrol",
        "activexcontrolbinary",
        "externallink",
        "externallinkpath",
        "connections",
        "querytable",
        "extensibility",
        "attachedtemplate",
        "webextension",
        "webextensiontaskpanes",
        "powerpivotdata",
        "afchunk",
        "frame",
    }
)
_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

# Defence in depth: names of parts that carry code, embedded objects, links or
# connections in the standard layout.
_FORBIDDEN_PREFIXES = (
    "xl/embeddings/",
    "xl/activex/",
    "xl/externallinks/",
    "xl/ctrlprops/",
    "xl/macrosheets/",
    "xl/dialogsheets/",
    "xl/querytables/",
    "customui/",
)
_FORBIDDEN_NAMES = ("xl/connections.xml",)
_PRINTER_SETTINGS = re.compile(r"^xl/printersettings/printersettings[0-9]+\.bin$")

_EOCD = b"PK\x05\x06"
_EOCD64_LOCATOR = b"PK\x06\x07"
_EOCD_SIZE = 22
_FLAG_ENCRYPTED = 0x01 | 0x40  # traditional and strong encryption
_FLAG_PATCHED = 0x20
# Everything the zip and deflate layers raise on a damaged or unusual archive.
_ZIP_ERRORS = (
    zipfile.BadZipFile,
    zipfile.LargeZipFile,
    zlib.error,
    EOFError,
    OSError,
    ValueError,
    NotImplementedError,
    RuntimeError,
    struct.error,
)


class XlsxRejectedError(ValueError):
    """The file is not an acceptable .xlsx. ``code`` names the reason, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _Entry:
    name: str
    info: zipfile.ZipInfo


def _check_name(name: str) -> str:
    if not name or "\x00" in name or "\\" in name or name.startswith("/"):
        raise XlsxRejectedError("bad_entry_name")
    if any(part in ("", ".", "..") for part in name.rstrip("/").split("/")):
        raise XlsxRejectedError("bad_entry_name")
    return name


def _is_forbidden(lower: str) -> bool:
    if lower.endswith(".bin") and not _PRINTER_SETTINGS.match(lower):
        return True
    return (
        lower.startswith(_FORBIDDEN_PREFIXES) or lower in _FORBIDDEN_NAMES or "vbaproject" in lower
    )


def _is_meta(lower: str) -> bool:
    return lower == CONTENT_TYPES.lower() or lower.endswith(".rels")


def _check_directory(data: bytes) -> None:
    """Read the end of central directory record before ``zipfile`` does, so a directory
    with hundreds of thousands of entries is refused without being parsed."""
    pos = data.rfind(_EOCD, max(0, len(data) - _EOCD_SIZE - 0xFFFF))
    if pos < 0 or len(data) - pos < _EOCD_SIZE:
        raise XlsxRejectedError("corrupt_archive")
    on_disk, total, size, offset = struct.unpack("<HHII", data[pos + 8 : pos + 20])
    if (
        total == 0xFFFF
        or size == 0xFFFFFFFF
        or offset == 0xFFFFFFFF
        or data.rfind(_EOCD64_LOCATOR, max(0, pos - 20), pos) >= 0
    ):
        raise XlsxRejectedError("corrupt_archive")  # zip64 is never needed under 20 MB
    if total > MAX_ENTRIES or on_disk > MAX_ENTRIES or size > MAX_CENTRAL_DIRECTORY:
        raise XlsxRejectedError("too_many_entries")


def _check_entry(info: zipfile.ZipInfo, lower: str) -> None:
    if info.flag_bits & _FLAG_ENCRYPTED:
        raise XlsxRejectedError("encrypted")
    if info.flag_bits & _FLAG_PATCHED:
        raise XlsxRejectedError("corrupt_archive")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise XlsxRejectedError("unsupported_compression")
    if _is_forbidden(lower):
        raise XlsxRejectedError("active_content")
    if _is_meta(lower) and info.file_size > MAX_META_PART_BYTES:
        raise XlsxRejectedError("part_too_large")
    if info.file_size > RATIO_FLOOR and info.file_size > MAX_RATIO * max(info.compress_size, 1):
        raise XlsxRejectedError("compression_ratio")


class XlsxPackage:
    """A checked .xlsx container. Construct it only through :meth:`open`."""

    def __init__(self, archive: zipfile.ZipFile, entries: dict[str, _Entry]) -> None:
        self._archive = archive
        self._entries = entries  # keyed by lower-case name (zip names are case-insensitive)

    @classmethod
    def open(cls, data: bytes) -> XlsxPackage:
        if len(data) > MAX_UPLOAD_BYTES:
            raise XlsxRejectedError("too_large")
        if not data.startswith(b"PK\x03\x04"):
            # Password-protected workbooks are OLE containers, not zip archives.
            raise XlsxRejectedError("not_xlsx")
        _check_directory(data)
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
            infos = archive.infolist()
        except _ZIP_ERRORS as exc:
            raise XlsxRejectedError("corrupt_archive") from exc
        if len(infos) > MAX_ENTRIES:
            raise XlsxRejectedError("too_many_entries")
        entries: dict[str, _Entry] = {}
        total = 0
        meta_total = 0
        for info in infos:
            name = _check_name(info.filename)
            lower = name.lower()
            if lower in entries:
                raise XlsxRejectedError("duplicate_entry")
            _check_entry(info, lower)
            total += info.file_size
            if total > MAX_TOTAL_UNCOMPRESSED:
                raise XlsxRejectedError("archive_too_large")
            if _is_meta(lower):
                meta_total += info.file_size
                if meta_total > MAX_META_TOTAL_BYTES:
                    raise XlsxRejectedError("archive_too_large")
            entries[lower] = _Entry(name, info)
        package = cls(archive, entries)
        package._check_content_types()
        package._check_relationships()
        return package

    def has(self, name: str) -> bool:
        return name.lower() in self._entries

    def read(self, name: str) -> bytes:
        """Read a part, enforcing the size limit on the bytes actually inflated."""
        entry = self._entries.get(name.lower())
        if entry is None:
            raise XlsxRejectedError("missing_part")
        limit = min(MAX_PART_BYTES, entry.info.file_size)
        out = bytearray()
        try:
            with self._archive.open(entry.info) as stream:
                while chunk := stream.read(_CHUNK):
                    out += chunk
                    if len(out) > limit:
                        raise XlsxRejectedError("part_too_large")
        except XlsxRejectedError:
            raise
        except _ZIP_ERRORS as exc:
            # Deflate errors, CRC mismatches, truncated or altered archives.
            raise XlsxRejectedError("corrupt_archive") from exc
        return bytes(out)

    def xml(self, name: str) -> Element:
        max_elements = MAX_META_ELEMENTS if _is_meta(name.lower()) else safe_xml.MAX_ELEMENTS
        try:
            return safe_xml.parse(self.read(name), max_elements=max_elements)
        except safe_xml.UnsafeXmlError as exc:
            raise XlsxRejectedError("xml_dtd") from exc
        except safe_xml.MalformedXmlError as exc:
            raise XlsxRejectedError("xml_malformed") from exc

    def _check_content_types(self) -> None:
        root = self.xml(CONTENT_TYPES)
        defaults: dict[str, str] = {}
        overrides: dict[str, str] = {}
        for el in root:
            content_type = (el.get("ContentType") or "").strip().lower()
            if any(marker in content_type for marker in _FORBIDDEN_CONTENT_MARKERS):
                raise XlsxRejectedError("active_content")
            if el.tag == f"{CT_NS}Default":
                defaults[(el.get("Extension") or "").lower()] = content_type
            elif el.tag == f"{CT_NS}Override":
                overrides[(el.get("PartName") or "").lstrip("/").lower()] = content_type
        if overrides.get("xl/workbook.xml") != WORKBOOK_MAIN.lower():
            raise XlsxRejectedError("not_xlsx")
        for lower in self._entries:
            if lower.endswith("/") or lower == CONTENT_TYPES.lower():
                continue
            # Not posixpath.splitext: it gives "_rels/.rels" no extension.
            base = lower.rsplit("/", 1)[-1]
            extension = base.rpartition(".")[2] if "." in base else ""
            found = overrides.get(lower, defaults.get(extension))
            if found is None or found not in ALLOWED_CONTENT_TYPES:
                raise XlsxRejectedError("unsupported_part")

    def _check_relationships(self) -> None:
        for lower, entry in self._entries.items():
            if not lower.endswith(".rels"):
                continue
            for rel in self.xml(entry.name):
                if rel.tag != f"{REL_NS}Relationship":
                    continue
                kind = (rel.get("Type") or "").strip().rstrip("/").rsplit("/", 1)[-1].lower()
                if kind in _FORBIDDEN_RELATIONSHIPS:
                    raise XlsxRejectedError("active_content")
                mode = (rel.get("TargetMode") or "").strip().lower()
                target = (rel.get("Target") or "").strip()
                if mode == "external" or _URI_SCHEME.match(target):
                    raise XlsxRejectedError("external_link")

    def relationships(self, part: str) -> dict[str, str]:
        """Relationship id → normalised target part name, for ``part``."""
        folder, base = posixpath.split(part)
        rels_name = posixpath.join(folder, "_rels", f"{base}.rels")
        if not self.has(rels_name):
            return {}
        out: dict[str, str] = {}
        for rel in self.xml(rels_name):
            target = rel.get("Target") or ""
            rel_id = rel.get("Id") or ""
            if target.startswith("/"):
                resolved = target.lstrip("/")
            else:
                resolved = posixpath.normpath(posixpath.join(folder, target))
            out[rel_id] = _check_name(resolved)
        return out
