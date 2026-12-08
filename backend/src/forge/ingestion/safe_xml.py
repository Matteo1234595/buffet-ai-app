"""XML parsing that refuses DTDs, entity declarations and external references.

The documents Forge reads (Office Open XML parts, XBRL instances) never need a DTD.
Refusing any ``DOCTYPE`` closes XXE, billion laughs and quadratic blowup in one place,
whatever the declared encoding: the checks are expat handlers, not byte searches.

The tree is built with ``pyexpat`` and ``ElementTree.TreeBuilder`` directly, because the
C ``XMLParser`` does not expose its expat parser. Names use ElementTree's ``{ns}local``
form.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET  # nosec B405 - only TreeBuilder/Element, no parsing
from collections.abc import Callable
from typing import Any, NoReturn
from xml.parsers import expat  # nosec B407 - hardened below, DTDs are refused

Element = ET.Element
MAX_XML_BYTES = 16 * 1024 * 1024
MAX_DEPTH = 64
MAX_ELEMENTS = 500_000  # review M3.2 F-01: bounds tree memory whatever the byte size
MAX_ATTRIBUTES = 64  # per element (review M3.3 F-01)
MAX_NAMESPACE_DECLARATIONS = 1_000  # per document (review M3.3 F-01)
_DEADLINE_EVERY = 1_000  # elements between two checks of the caller's deadline
_CHUNK = 64 * 1024


class UnsafeXmlError(ValueError):
    """The document declares a DTD, an entity or an external reference."""


class MalformedXmlError(ValueError):
    """The document is not well-formed XML, too deep, or exceeds the size limit."""


class XmlLimitError(MalformedXmlError):
    """Well-formed so far, but beyond a size, depth, element, attribute or namespace
    limit: the shape of an attack rather than of a mistake."""


class _StoppedError(Exception):
    """Carries an exception raised by the caller's deadline through expat unchanged."""

    def __init__(self, cause: BaseException) -> None:
        super().__init__()
        self.cause = cause


def _refuse(*_: Any) -> NoReturn:
    raise UnsafeXmlError("DTDs, entities and external references are not allowed")


def _name(raw: str) -> str:
    namespace, sep, local = raw.rpartition("}")
    return f"{{{namespace}}}{local}" if sep else raw


def _hardened() -> Any:
    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.UnparsedEntityDeclHandler = _refuse
    parser.NotationDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    # Undeclared entity references are an error, never resolved externally.
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    return parser


def _run(parser: Any, data: bytes) -> None:
    """Feed ``data`` in chunks, so that handlers (limits, deadline) run as it is read."""
    try:
        for i in range(0, len(data), _CHUNK):
            parser.Parse(data[i : i + _CHUNK], i + _CHUNK >= len(data))
        if not data:
            parser.Parse(b"", True)
    except (UnsafeXmlError, MalformedXmlError):
        raise
    except _StoppedError as stopped:
        raise stopped.cause from None
    except (expat.ExpatError, ValueError, LookupError) as exc:
        # ValueError/LookupError: unknown or multibyte declared encodings (review M3.2 F-02).
        raise MalformedXmlError("malformed XML") from exc


class _Limits:
    """Element, depth, attribute and namespace limits, and the caller's deadline."""

    def __init__(
        self,
        parser: Any,
        max_elements: int,
        deadline: Callable[[], None] | None,
        namespaces: dict[str, set[str]] | None,
    ) -> None:
        self.depth = 0
        self.count = 0
        self.declarations = 0
        self.root: str | None = None
        self._max_elements = max_elements
        self._deadline = deadline
        self._namespaces = namespaces
        parser.StartNamespaceDeclHandler = self.declare

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        self.depth += 1
        self.count += 1
        if self.root is None:
            self.root = _name(tag)
        if self.depth > MAX_DEPTH:
            raise XmlLimitError("XML nesting too deep")
        if self.count > self._max_elements:
            raise XmlLimitError("too many XML elements")
        if len(attrs) > MAX_ATTRIBUTES:
            raise XmlLimitError("too many XML attributes")
        if self._deadline is not None and self.count % _DEADLINE_EVERY == 0:
            try:
                self._deadline()
            except Exception as exc:
                raise _StoppedError(exc) from exc

    def end(self) -> None:
        self.depth -= 1

    def declare(self, prefix: str | None, uri: str | None) -> None:
        self.declarations += 1
        if self.declarations > MAX_NAMESPACE_DECLARATIONS:
            raise XmlLimitError("too many namespace declarations")
        if self._namespaces is not None:
            self._namespaces.setdefault(prefix or "", set()).add(uri or "")


def parse(
    data: bytes,
    *,
    max_bytes: int = MAX_XML_BYTES,
    max_elements: int = MAX_ELEMENTS,
    namespaces: dict[str, set[str]] | None = None,
    deadline: Callable[[], None] | None = None,
) -> Element:
    """Parse ``data`` into an element tree, or raise ``UnsafeXmlError``/``MalformedXmlError``
    (``XmlLimitError`` beyond a limit).

    ``namespaces``, if given, receives every prefix declared in the document with the
    URIs bound to it (ElementTree resolves element and attribute names but not QNames
    in text, such as XBRL unit measures). ``deadline``, if given, is called every
    1,000 elements and may raise to stop the parse."""
    if len(data) > max_bytes:
        raise XmlLimitError("XML part too large")
    builder = ET.TreeBuilder()
    parser = _hardened()
    limits = _Limits(parser, max_elements, deadline, namespaces)

    def start(tag: str, attrs: dict[str, str]) -> None:
        limits.start(tag, attrs)
        builder.start(_name(tag), {_name(k): v for k, v in attrs.items()})

    def end(tag: str) -> None:
        limits.end()
        builder.end(_name(tag))

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    _run(parser, data)
    return builder.close()


def scan(
    data: bytes,
    *,
    max_bytes: int = MAX_XML_BYTES,
    max_elements: int = MAX_ELEMENTS,
    deadline: Callable[[], None] | None = None,
) -> str:
    """Check the whole document with the limits of :func:`parse` without building a tree
    (a check at upload, review M3.3 F-06); the ``{ns}local`` name of its root."""
    if len(data) > max_bytes:
        raise XmlLimitError("XML part too large")
    parser = _hardened()
    limits = _Limits(parser, max_elements, deadline, None)
    parser.StartElementHandler = limits.start
    parser.EndElementHandler = lambda _: limits.end()
    _run(parser, data)
    if limits.root is None:  # pragma: no cover - expat refuses a document with no root
        raise MalformedXmlError("no root element")
    return limits.root
