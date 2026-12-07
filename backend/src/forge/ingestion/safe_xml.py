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
from typing import Any, NoReturn
from xml.parsers import expat  # nosec B407 - hardened below, DTDs are refused

Element = ET.Element
MAX_XML_BYTES = 16 * 1024 * 1024
MAX_DEPTH = 64
MAX_ELEMENTS = 500_000  # review M3.2 F-01: bounds tree memory whatever the byte size


class UnsafeXmlError(ValueError):
    """The document declares a DTD, an entity or an external reference."""


class MalformedXmlError(ValueError):
    """The document is not well-formed XML, too deep, or exceeds the size limit."""


def _refuse(*_: Any) -> NoReturn:
    raise UnsafeXmlError("DTDs, entities and external references are not allowed")


def _name(raw: str) -> str:
    namespace, sep, local = raw.rpartition("}")
    return f"{{{namespace}}}{local}" if sep else raw


def parse(
    data: bytes, *, max_bytes: int = MAX_XML_BYTES, max_elements: int = MAX_ELEMENTS
) -> Element:
    """Parse ``data`` into an element tree, or raise ``UnsafeXmlError``/``MalformedXmlError``."""
    if len(data) > max_bytes:
        raise MalformedXmlError("XML part too large")
    builder = ET.TreeBuilder()
    depth = 0
    count = 0

    def start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > MAX_DEPTH:
            raise MalformedXmlError("XML nesting too deep")
        if count > max_elements:
            raise MalformedXmlError("too many XML elements")
        builder.start(_name(tag), {_name(k): v for k, v in attrs.items()})

    def end(tag: str) -> None:
        nonlocal depth
        depth -= 1
        builder.end(_name(tag))

    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.UnparsedEntityDeclHandler = _refuse
    parser.NotationDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    # Undeclared entity references are an error, never resolved externally.
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        parser.Parse(data, True)
    except (UnsafeXmlError, MalformedXmlError):
        raise
    except (expat.ExpatError, ValueError, LookupError) as exc:
        # ValueError/LookupError: unknown or multibyte declared encodings (review M3.2 F-02).
        raise MalformedXmlError("malformed XML") from exc
    return builder.close()
