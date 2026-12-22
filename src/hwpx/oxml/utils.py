# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import difflib
import logging
import re
import sys
import warnings
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator, Optional, Tuple, Union

logger = logging.getLogger(__name__)

from lxml import etree

from ..errors import HwpxIndexError as HwpxIndexError  # moved to hwpx.errors in 7.0; this name stays
from .namespaces import HP10_NS, HP_NS, tag_local_name

_TRUE_VALUES = {"1", "true", "True", "TRUE"}
_FALSE_VALUES = {"0", "false", "False", "FALSE"}

#: OWPML ``hc:LineWidth``, the widths Hancom keeps for borders and column lines. Hancom draws
#: any other string, even ``1 mm``, ``0.12mm`` or ``0.45 mm``, as ``0.1 mm``.
LINE_WIDTHS = (
    "0.1 mm", "0.12 mm", "0.15 mm", "0.2 mm", "0.25 mm", "0.3 mm", "0.4 mm", "0.5 mm",
    "0.6 mm", "0.7 mm", "1.0 mm", "1.5 mm", "2.0 mm", "3.0 mm", "4.0 mm", "5.0 mm",
)
_LINE_WIDTH_BY_MM = {Decimal(width.split()[0]): width for width in LINE_WIDTHS}


def normalize_line_width(value: str | int | float) -> str:
    """*value* written as one of :data:`LINE_WIDTHS` (internal: widths read from a document).

    ``"1 mm"``, ``"1mm"``, ``"1.0 mm"`` and ``1`` are all ``"1.0 mm"``. A width that is not on
    the list is written as the nearest listed width, the thicker one when it lies halfway
    (``"0.45 mm"`` is ``"0.5 mm"``, ``"6 mm"`` is ``"5.0 mm"``), rather than as the ``0.1 mm``
    Hancom would draw. A value that is not a positive number of millimetres is refused with
    :class:`~hwpx.errors.HwpxValueError`. A width a caller *gives* goes through
    :func:`line_width_text` instead, which takes only the listed widths (7.0).
    """
    text = str(value).strip().lower()
    number = (text[:-2] if text.endswith("mm") else text).strip()
    try:
        millimetres: Decimal | None = Decimal(number)
    except InvalidOperation:
        millimetres = None
    if millimetres is None or not millimetres.is_finite() or millimetres <= 0:
        from ..errors import HwpxValueError

        raise HwpxValueError(
            f"line width {value!r} is not a width in millimetres",
            code="style-line-width-invalid",
            context={"width": str(value), "allowed": list(LINE_WIDTHS)},
            suggestion="Pass a width in millimetres such as '0.5 mm'; Hancom's widths are " + ", ".join(LINE_WIDTHS),
        )
    nearest = min(_LINE_WIDTH_BY_MM, key=lambda listed: (abs(listed - millimetres), -listed))
    return _LINE_WIDTH_BY_MM[nearest]


#: Hancom's line widths in mm, thinnest first (stable, 7.0): the only values a border or column line
#: width (``border_width_mm=``, ``separator_width_mm=``, ``sides={...: {"width_mm": ...}}``) takes --
#: :data:`LINE_WIDTHS` as numbers. Fitting another width to this list is the caller's choice; the
#: engine refuses it (``style-line-width-invalid``) rather than writing a width it was not given.
LINE_WIDTHS_MM: tuple[float, ...] = tuple(float(width.split()[0]) for width in LINE_WIDTHS)


def line_width_text(width_mm: object, *, argument: str = "width_mm") -> str:
    """A border or column line width given in mm (``border_width_mm=``, ``separator_width_mm=``,
    ``sides={"top": {"width_mm": 0.4}}``) as the ``hc:LineWidth`` text Hancom keeps.

    It must be one of Hancom's widths (:data:`LINE_WIDTHS_MM`: 0.12 is ``"0.12 mm"``, 1 is
    ``"1.0 mm"``). Any other value -- a width between two listed ones, 0, a string -- is refused
    before the document changes (``style-line-width-invalid``, the widths it takes in the
    suggestion): the engine does not write a width other than the one it was given.
    """

    import math

    listed: str | None = None
    if not isinstance(width_mm, bool) and isinstance(width_mm, (int, float)) and math.isfinite(width_mm):
        listed = _LINE_WIDTH_BY_MM.get(Decimal(str(float(width_mm))))
    if listed is None:
        from ..errors import HwpxValueError

        offered = ", ".join(f"{width:g}" for width in LINE_WIDTHS_MM)
        raise HwpxValueError(
            f"{argument} must be one of Hancom's line widths in mm ({offered}); got {width_mm!r}",
            code="style-line-width-invalid",
            context={"argument": argument, "width": repr(width_mm), "allowed": list(LINE_WIDTHS_MM)},
            suggestion=f"{argument} 에는 한/글 선 굵기 목록의 값(mm)만 줍니다: {offered}",
        )
    return listed


def local_name(node: etree._Element) -> str:
    """Return the local (namespace-stripped) tag name for *node*.

    Comment and processing-instruction nodes expose a callable ``tag`` (e.g.
    ``lxml.etree.Comment``) instead of a string; ``tag_local_name`` maps those
    to ``""`` so callers that filter children by local name transparently skip
    them (mirrors ``tag_local_name`` / ``_element_local_name``).
    """
    return tag_local_name(node.tag)


def every_paragraph(root: Any) -> Iterator[Any]:
    """Every element under *root* (itself too) whose local name is ``p``, in document order."""

    if hasattr(root, "getroottree"):  # lxml finds them without making an object of every other node
        return root.iter("{*}p")
    return (node for node in root.iter() if local_name(node) == "p")


def parse_int(value: Optional[str], *, allow_none: bool = True) -> Optional[int]:
    """Parse *value* as an integer.

    When *allow_none* is ``True`` (the default) ``None`` is returned unchanged.
    ``ValueError`` is raised if conversion fails.
    """

    if value is None:
        if allow_none:
            return None
        raise ValueError("Missing integer value")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:  # pragma: no cover - defensive branch
        raise ValueError(f"Invalid integer value: {value!r}") from exc


def parse_bool(value: Optional[str], *, default: Optional[bool] = None) -> Optional[bool]:
    """Convert a string attribute into a boolean."""

    if value is None:
        return default
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ValueError(f"Invalid boolean value: {value!r}")


def text_or_none(node: etree._Element) -> Optional[str]:
    """Return the text content of *node* stripped of leading/trailing whitespace."""

    if node.text is None:
        return None
    text = node.text.strip()
    return text if text else None


XmlSource = Union[str, bytes, Path, etree._Element, etree._ElementTree]


def coerce_xml_source(source: XmlSource) -> Tuple[etree._Element, etree._ElementTree]:
    """Return ``(root, tree)`` for *source*.

    *source* may be an ``lxml`` element, element tree, path-like object or
    raw XML (``str``/``bytes``). The helper normalises the input so that callers
    always receive both the element and the owning tree which is handy for XSD
    validation.

    A file or raw XML is parsed as opening a package parses its parts: without
    resolving entities or reaching the network, and refused with
    :class:`~hwpx.opc.security.HwpxSecurityError` when it carries a document
    type declaration or exceeds the size and depth limits.
    """

    if isinstance(source, etree._Element):
        return source, source.getroottree()
    if isinstance(source, etree._ElementTree):
        return source.getroot(), source

    from ..opc.xml_utils import parse_untrusted_xml

    if isinstance(source, (str, Path)):
        path = Path(source)
        if path.exists():
            root = parse_untrusted_xml(path.read_bytes(), part_name=path.name)
            return root, root.getroottree()
        xml_bytes = str(source).encode("utf-8")
    else:
        xml_bytes = bytes(source)

    root = parse_untrusted_xml(xml_bytes)
    return root, root.getroottree()


#: Text positions Hancom gives the inline elements of ``hp:t`` in a paragraph's
#: layout cache (``hp:lineseg@textpos``). A tab takes 8, as an inline control of
#: the HWP text model does; a line break, a hyphen and the two fixed spaces
#: take 1. Other inline elements (highlight marks and the like) take none.
HANCOM_INLINE_TEXT_WIDTHS = {"tab": 8, "lineBreak": 1, "hyphen": 1, "nbSpace": 1, "fwSpace": 1}


def hancom_text_length(text_element: etree._Element) -> int:
    """Length of an ``hp:t`` in Hancom's text positions, inline elements included."""

    total = _text_positions(text_element.text or "")
    for child in text_element:
        if isinstance(child.tag, str):
            total += HANCOM_INLINE_TEXT_WIDTHS.get(tag_local_name(child.tag), 0)
            total += _text_positions("".join(child.itertext()))
        total += _text_positions(child.tail or "")
    return total


def _text_positions(text: str) -> int:
    """Hancom counts text in UTF-16 units: a character outside the BMP takes two positions
    (measured on Hancom 2024, 2026-12-09; 7 paragraphs Hancom saved were read as stale without it)."""

    if text.isascii():
        return len(text)
    return len(text) + sum(1 for character in text if character > "\uffff")


#: The marks of a tracked deletion inside ``hp:t``.  The text a tracked deletion removed is not in the
#: XML while Hancom's line cache still counts it (``hp:t`` holding only ``deleteBegin``/``deleteEnd``
#: under line segments reaching position 325, in documents agencies posted), so the text length of a
#: paragraph holding one cannot be told from its XML.  A tracked insertion's text is in the XML.
TRACKED_DELETION_MARKS = frozenset({"deleteBegin", "deleteEnd"})


def holds_tracked_deletion_mark(text_element: Any) -> bool:
    """Whether *text_element* (an ``hp:t``) holds a tracked deletion's begin or end mark."""

    return any(
        isinstance(child.tag, str) and tag_local_name(child.tag) in TRACKED_DELETION_MARKS for child in text_element
    )


#: ``hp:lineseg@flags`` bit 16 (HWP ``LINE_SEG``): a segment no text is laid out on, as the second piece of a
#: line in two pieces beside an object is when the text ends in the first.
LINE_SEG_EMPTY = 0x10000


def line_seg_past_text(line_seg: Any, text_length: int) -> bool:
    """Whether *line_seg* (an ``hp:lineseg`` with an integer ``textpos``) starts past a paragraph's
    *text_length* text positions, as a stale layout cache's does. An empty segment just past the text is
    not: Hancom starts the empty second piece of a line there."""

    textpos = int(line_seg.get("textpos") or 0)
    if textpos <= text_length:
        return False
    flags = line_seg.get("flags") or "0"
    return not (textpos == text_length + 1 and flags.isdigit() and int(flags) & LINE_SEG_EMPTY)


#: The boxes that grow with their paragraphs: a table cell, and an object's caption.
_GROWING_BOXES = {"tc", "caption"}


def holding_paragraphs(paragraph: Any) -> list[Any]:
    """The paragraphs holding the table cells and captions *paragraph* (an ``hp:p``) sits in, innermost
    first. Each holds the table (or object) on one line as tall as it, which grows with its cells' lines."""

    holders: list[Any] = []
    node = paragraph
    while True:
        sublist = _parent(node)
        box = _parent(sublist) if sublist is not None and tag_local_name(sublist.tag) == "subList" else None
        if box is None or tag_local_name(box.tag) not in _GROWING_BOXES:
            return holders
        node = _parent(box)
        while node is not None and tag_local_name(node.tag) != "p":
            node = _parent(node)
        if node is None:
            return holders
        holders.append(node)


def _parent(node: Any) -> Any:
    getparent = getattr(node, "getparent", None)  # a plain ElementTree element knows no parent
    return getparent() if getparent is not None else None


def tabs_as_elements(root: etree._Element) -> bool:
    """Write each tab character inside ``hp:t`` of *root* as an ``hp:tab`` element.

    Hancom reads a tab only as an ``hp:tab`` element inside ``hp:t``; with a tab
    character there it keeps laying the paragraph out, so the document never
    finishes opening. Returns whether anything changed.
    """

    changed = False
    for text in root.iter(f"{{{HP_NS}}}t", f"{{{HP10_NS}}}t"):
        tab_tag = text.tag[: -len("t")] + "tab"
        value = text.text or ""
        if "	" in value:
            head, *rest = value.split("	")
            text.text = head
            for index, segment in enumerate(rest):
                tab = text.makeelement(tab_tag, {})
                tab.tail = segment
                text.insert(index, tab)
            changed = True
        for child in list(text):
            tail = child.tail or ""
            if "	" in tail:
                head, *rest = tail.split("	")
                child.tail = head
                position = text.index(child) + 1
                for offset, segment in enumerate(rest):
                    tab = text.makeelement(tab_tag, {})
                    tab.tail = segment
                    text.insert(position + offset, tab)
                changed = True
    return changed


def tab_elements_in(xml: bytes) -> bytes:
    """*xml* with each tab character inside ``hp:t`` written as an ``hp:tab`` element."""

    if b"	" not in xml:
        return xml
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False))
    if not tabs_as_elements(root):
        return xml
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


def without_markup_nodes(element: etree._Element) -> etree._Element:
    """*element*, or a copy of it without XML comments and processing instructions.

    Parts are serialized with ``xml.etree``, which cannot write lxml's comment
    and processing-instruction nodes; a part read from a document that carries
    them (real documents do, inside table rows) failed to save once edited.
    They are not content, so the copy drops them and keeps the text after them.
    """

    if not isinstance(element, etree._Element):
        return element
    if next(element.iter(etree.Comment), None) is None and next(element.iter(etree.ProcessingInstruction), None) is None:
        return element
    copy = deepcopy(element)
    etree.strip_elements(copy, etree.Comment, etree.ProcessingInstruction, with_tail=False)
    return copy


# --- Names a model object does not have ----------------------------------------------------------
# What a model object says when code uses a name it does not have.
#
# A paragraph, run, table or cell is a plain Python object, so ``table.numberingType = "NONE"`` used
# to make a new Python attribute and change nothing in the file, without a word. Code written from
# the XML (``numberingType``) instead of the public name (``numbering_type``) therefore ran, saved and
# looked done. The two functions here are the ``__getattr__`` and ``__setattr__`` of those objects:
#
# - reading a name that does not exist raises the usual :class:`AttributeError`, with the public
#   name it most likely meant added to the message;
# - assigning to a name that does not exist still makes the attribute (7.x does not change what
#   running code does) and gives an :class:`~hwpx.errors.UnknownNameWarning` that says the file is
#   not changed and names the public name.
#
# Names that start with ``_`` and names the package's own code assigns are never reported.

_INDEX_HINT = '찾기: hwpx.capabilities.find_names("낱말"), 전체 목록: hwpx.capabilities.contract_document("api-index")'

# Per class: the names an assignment may use without a report (class attributes, annotated fields
# and whatever the package's own code has assigned).
_KNOWN: dict[type, set[str]] = {}
_PUBLIC: dict[type, tuple[str, ...]] = {}

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _snake(name: str) -> str:
    return _CAMEL.sub("_", name).replace("-", "_").lower()


def _public_names(cls: type) -> tuple[str, ...]:
    names = _PUBLIC.get(cls)
    if names is None:
        names = _PUBLIC[cls] = tuple(name for name in dir(cls) if not name.startswith("_"))
    return names


def suggest(cls: type, name: str) -> list[str]:
    """Public names of *cls* that *name* most likely meant, best first (at most three)."""

    public = _public_names(cls)
    snake = _snake(name)
    if snake != name and snake in public:
        return [snake]
    found = difflib.get_close_matches(snake, public, n=3, cutoff=0.6)
    if not found:
        # ``borderFillIDRef`` → ``border_fill_id_ref``; ``width`` → ``set_width`` style names.
        tokens = [token for token in snake.split("_") if len(token) > 2]
        found = [candidate for candidate in public if tokens and all(token in candidate for token in tokens)][:3]
    return found


def _hint(cls: type, name: str) -> str:
    found = suggest(cls, name)
    if found:
        return "이 이름은 없습니다. 비슷한 공개 이름: " + ", ".join(found) + ". " + _INDEX_HINT
    return "이 이름은 없습니다. " + _INDEX_HINT


class _UnknownName(AttributeError):
    """The usual message plus the hint, worked out only when the message is read: ``hasattr`` and
    ``getattr(obj, name, default)`` on a missing name stay as cheap as before."""

    def __init__(self, cls: type, name: str) -> None:
        super().__init__()
        self._cls = cls
        self._name = self.name = name

    def __str__(self) -> str:
        return f"{self._cls.__name__!r} object has no attribute {self._name!r}. {_hint(self._cls, self._name)}"


# Shown as the builtin it is: ``except AttributeError`` and the traceback read as before.
_UnknownName.__name__ = _UnknownName.__qualname__ = "AttributeError"
_UnknownName.__module__ = "builtins"


def unknown_getattr(self: Any, name: str) -> Any:
    """``__getattr__`` of a model object: called only when the name was not found."""

    if name.startswith("__"):
        raise AttributeError(name)
    cls = type(self)
    for base in cls.__mro__:
        if name in vars(base):
            # The name exists and its property (or unset slot) raised AttributeError itself: show
            # that error, not a hint about a name that is here.
            return object.__getattribute__(self, name)
    raise _UnknownName(cls, name)


def _known(cls: type) -> set[str]:
    known: set[str] = set(dir(cls))
    for base in cls.__mro__:
        known.update(vars(base).get("__annotations__", ()))
    _KNOWN[cls] = known
    return known


def guarded_setattr(self: Any, name: str, value: Any) -> None:
    """``__setattr__`` of a model object: assign as always, and report a name that does not exist."""

    cls = type(self)
    known = _KNOWN.get(cls)
    if known is None:
        known = _known(cls)
    if name not in known and name[:1] != "_":
        caller = sys._getframe(1).f_globals.get("__name__", "")
        if caller == "hwpx" or caller.startswith("hwpx."):
            known.add(name)  # the package's own field
        else:
            from ..errors import UnknownNameWarning

            warnings.warn(
                f"{cls.__name__}.{name} 에 값을 넣었지만 문서는 바뀌지 않습니다. {_hint(cls, name)}",
                UnknownNameWarning,
                stacklevel=2,
            )
    object.__setattr__(self, name, value)
