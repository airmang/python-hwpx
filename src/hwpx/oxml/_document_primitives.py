# SPDX-License-Identifier: Apache-2.0
"""Shared XML/identity primitives for cohesive HWPX OXML owners."""

from __future__ import annotations

import difflib
import re
import re as _re
import sys
import warnings
from copy import deepcopy
from datetime import datetime, timezone
from random import Random
from typing import TYPE_CHECKING, Any, Callable, Iterable, Mapping, Optional, TypeVar, cast
from uuid import uuid4
import xml.etree.ElementTree as ET

from lxml import etree as LET  # type: ignore[reportAttributeAccessIssue]  # lxml has no complete bundled typing

from .namespaces import (
    HWPML_COMPAT_ROOT_NAMESPACES,
    serialize_compat_root,
    HC,
    HC_NS,
    HH,
    HH_NS,
    HP,
    HP_NS,
    HS,
    HS_NS,
    register_owpml_namespaces,
    tag_local_name,
    tag_namespace,
)
from .color import normalize_color
from .utils import (
    hancom_text_length, holding_paragraphs, holds_tracked_deletion_mark, line_seg_past_text, normalize_line_width, tab_elements_in,
    tabs_as_elements, without_markup_nodes,
)

register_owpml_namespaces(ET.register_namespace)

_HP_NS = HP_NS
_HP = HP
_HWPUNITCHAR_NS = HWPML_COMPAT_ROOT_NAMESPACES["hwpunitchar"]
_HS_NS = HS_NS
_HS = HS
_HH_NS = HH_NS
_HH = HH
_HC_NS = HC_NS
_HC = HC

_DEFAULT_PARAGRAPH_ATTRS = {
    "paraPrIDRef": "0",
    "styleIDRef": "0",
    "pageBreak": "0",
    "columnBreak": "0",
    "merged": "0",
}

def paragraph_attributes(paragraph_id: str, **values: str) -> dict[str, str]:
    """The attributes of a new ``hp:p`` in the order Hancom writes them -- ``id`` first, then
    ``paraPrIDRef``, ``styleIDRef``, ``pageBreak``, ``columnBreak``, ``merged`` (80,781 of the 80,781
    paragraphs with all six in ``tests/fixtures/hancom_saved``) -- with *values* in place of the defaults."""

    attrs = {"id": paragraph_id, **_DEFAULT_PARAGRAPH_ATTRS}
    attrs.update(values)
    return attrs


def set_id_first(element: Any, value: str) -> None:
    """Give the new definition *element* the id *value* as its first attribute, as Hancom writes ``id``."""

    kept = [(key, item) for key, item in element.attrib.items() if key != "id"]
    element.attrib.clear()
    element.set("id", value)
    for key, item in kept:
        element.set(key, item)


def attributes_in_order(element: Any, leading: "Iterable[str]") -> None:
    """Put the attributes of *element* named in *leading* first, in that order; the rest keep their order after
    them. For an element the engine makes whose attributes are set in another order than Hancom writes them."""

    items = dict(element.attrib.items())
    order = [key for key in leading if key in items] + [key for key in items if key not in leading]
    if list(items) == order:
        return
    element.attrib.clear()
    for key in order:
        element.set(key, items[key])


def place_new_attributes(element: Any, before: "Iterable[str]", order: "Iterable[str]") -> None:
    """Move the attributes of *element* not in *before* (the ones just added) to their place in Hancom's *order*:
    each right before the first attribute it precedes there. The attributes that were there keep their order, so
    an element read from a file is not reordered."""

    old = set(before)
    rank = {key: index for index, key in enumerate(order)}
    items = list(element.attrib.items())
    kept = [(key, value) for key, value in items if key in old]
    added = [(key, value) for key, value in items if key not in old]
    if not added:
        return
    for key, value in added:
        at = len(kept)
        if key in rank:
            at = next((index for index, (other, _v) in enumerate(kept)
                       if rank.get(other, len(rank)) > rank[key]), len(kept))
        kept.insert(at, (key, value))
    if kept == items:
        return
    element.attrib.clear()
    for key, value in kept:
        element.set(key, value)


_DEFAULT_CELL_WIDTH = 7200
_DEFAULT_CELL_HEIGHT = 282  # as a new Hancom table: each row grows to its text

_BASIC_BORDER_FILL_ATTRIBUTES = {
    "threeD": "0",
    "shadow": "0",
    "centerLine": "NONE",
    "breakCellSeparateLine": "0",
}

_BASIC_BORDER_CHILDREN: tuple[tuple[str, dict[str, str]], ...] = (
    ("slash", {"type": "NONE", "Crooked": "0", "isCounter": "0"}),
    ("backSlash", {"type": "NONE", "Crooked": "0", "isCounter": "0"}),
    ("leftBorder", {"type": "SOLID", "width": "0.12 mm", "color": "#000000"}),
    ("rightBorder", {"type": "SOLID", "width": "0.12 mm", "color": "#000000"}),
    ("topBorder", {"type": "SOLID", "width": "0.12 mm", "color": "#000000"}),
    ("bottomBorder", {"type": "SOLID", "width": "0.12 mm", "color": "#000000"}),
    ("diagonal", {"type": "SOLID", "width": "0.1 mm", "color": "#000000"}),
)

#: The ``hh:diagonal`` of every border fill Hancom saves: all 3,511 in the 1,265 Hancom-saved
#: fixtures are this one line, whatever the four sides are (no fixture draws a slash or backslash).
#: The diagonal draws nothing while ``hh:slash``/``hh:backSlash`` are ``NONE``.
_HANCOM_DIAGONAL = {"type": "SOLID", "width": "0.1 mm", "color": "#000000"}

_BORDER_SIDE_ELEMENTS = {
    "left": "leftBorder",
    "right": "rightBorder",
    "top": "topBorder",
    "bottom": "bottomBorder",
}

T = TypeVar("T")

# Characters forbidden inside XML 1.0 text nodes (XML spec §2.2).
# Tab (U+0009) is legal XML but illegal inside <hp:t>; it must be
# represented as a <hp:ctrl id="tab"/> element instead.
_ILLEGAL_XML_CHARS = _re.compile(
    r"[\x00-\x08\x09\x0b\x0c\x0d\x0e-\x1f\ufffe\uffff]"
)


def _sanitize_text(value: str) -> str:
    """Strip characters that are illegal inside an HWPML ``<hp:t>`` node.

    Tab (``\\t`` / U+0009) is stripped because Hancom reads a tab only as an
    ``hp:tab`` element inside ``hp:t`` (``_paragraph_text_edit.set_text_with_tabs``).
    Carriage return (``\\r`` / U+000D) is stripped; newline (``\\n`` / U+000A)
    is preserved for multiline cells.
    """
    _require_text(value)
    return _ILLEGAL_XML_CHARS.sub("", value)


def _require_nonempty_str(argument: str, value: object, *, code: str, suggestion: str) -> str:
    """*value* of a name-like *argument* (a bookmark name, a link target, a field name), checked to be
    a ``str`` (a typed ``TypeError`` otherwise) that is not blank (``HwpxValueError`` with *code*)."""

    from ..errors import HwpxValueError, argument_type_error

    if not isinstance(value, str):
        raise argument_type_error(argument, value, "str", suggestion=suggestion)
    if not value.strip():
        raise HwpxValueError(
            f"{argument} must not be empty",
            code=code,
            context={"argument": argument},
            suggestion=suggestion,
        )
    return value


_M = TypeVar("_M", bound=Callable[..., Any])


def refused_appends_nothing(method: _M) -> _M:
    """For a paragraph method that makes a run for something new: when it raises, the run it made goes
    again.

    The run is put into the paragraph and then filled, so a value lxml cannot write (an ``int`` for a
    name, bytes for a caption) raised with a half-made control already in the paragraph -- a ``hp:ctrl``
    with no control in it keeps Hancom from opening the document. Only the runs the method noted as its
    own (:func:`note_made_run`) are taken out: a run something else added while the call ran is not
    this method's to undo. The line cache the method dropped for its run goes back when the paragraph
    has the children and the attributes it had, and its runs hold what they held (:func:`_runs_held`:
    a callback of the caller's -- a warning hook -- that changed the text of a run and then raised left
    the old cache on the new text). Writing the paragraph down on every call cost more than the call,
    so the runs are compared a level deep, not written.
    """

    from functools import wraps

    @wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        before = list(self.element)
        attributes = dict(self.element.attrib)
        held = _runs_held(self.element)
        made: list[Any] = []
        records = self.__dict__.setdefault("_made_run_records", [])
        records.append(made)
        try:
            return method(self, *args, **kwargs)
        except BaseException:
            for run in made:
                if any(child is run for child in self.element):
                    self.element.remove(run)
            now = list(self.element)
            kept = [child for child in before if child.tag != f"{_HP}linesegarray"]
            if (len(kept) != len(before) and len(now) == len(kept) and all(a is b for a, b in zip(now, kept))
                    and dict(self.element.attrib) == attributes and _runs_held(self.element) == held):
                for child in now:
                    self.element.remove(child)
                self.element.extend(before)  # as it was, its line cache too
            raise
        finally:
            records.pop()

    return cast(_M, wrapper)


def _runs_held(paragraph: Any) -> list[Any]:
    """What the runs of *paragraph* hold, two levels down: each run's attributes (its character shape),
    and each child's and grandchild's identity, text, tail and count of children (an ``hp:t``'s text and
    the tabs and breaks in it; a control and what it holds). Its line cache does not count."""

    held: list[Any] = []
    for run in paragraph:
        if run.tag == f"{_HP}linesegarray":
            continue
        held += (run, dict(run.attrib))
        for child in run:
            held += (child, child.text, child.tail, len(child))
            for node in child:
                held += (node, node.text, node.tail, len(node))
    return held


def note_made_run(paragraph: Any, run: Any) -> None:
    """Note *run* as made by the paragraph method that is running (see :func:`refused_appends_nothing`)."""

    records = paragraph.__dict__.get("_made_run_records")
    if records:
        records[-1].append(run)


def _require_text(value: object) -> None:
    """Refuse text that is not a ``str`` before it is written into ``hp:t``: the typed
    ``paragraph-text-invalid-type`` error, not a bare ``TypeError`` from a regular expression."""

    if not isinstance(value, str):
        from ..errors import argument_type_error

        raise argument_type_error(
            "text",
            value,
            "str",
            code="paragraph-text-invalid-type",
            suggestion=f"Convert it first: str({value!r}).",
        )
    found = _XML_UNWRITABLE_TEXT.search(value)
    if found is not None:
        # lxml refuses one only while writing, after the old text was already taken out.
        from ..errors import HwpxValueError

        character = f"U+{ord(found.group(0)):04X}"
        raise HwpxValueError(
            f"text holds the unpaired surrogate {character}, which cannot be written; nothing was changed",
            code="text-invalid-xml-character",
            context={"argument": "text", "character": character, "at": found.start()},
            suggestion="Decode the text properly (a surrogate pair in a str is two code points; join them first).",
        )


def require_writable_face(argument: str, value: object) -> None:
    """Refuse a font name holding a character XML cannot hold, before anything is declared
    (``style-font-face-invalid``): lxml refused it only while the font was being written."""

    found = _UNWRITABLE_FACE_CHARACTER.search(value) if isinstance(value, str) else None
    if found is not None:
        from ..errors import HwpxValueError

        character = f"U+{ord(found.group(0)):04X}"
        raise HwpxValueError(
            f"{argument} {value!r} holds the character {character}, which a font name in XML cannot hold",
            code="style-font-face-invalid",
            context={"argument": argument, "character": character},
            suggestion="Pass the font's name as Hangul shows it (no control characters).",
        )


#: Characters a font name cannot hold: the controls XML 1.0 forbids, surrogates, U+FFFE/U+FFFF.
_UNWRITABLE_FACE_CHARACTER = _re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\ud800-\\udfff\\ufffe\\uffff]")


#: A surrogate code point has no UTF-8 encoding. (Control characters XML forbids are removed by the
#: writers themselves, as before; a surrogate cannot be dropped without losing what it stood for.)
_XML_UNWRITABLE_TEXT = _re.compile("[\\ud800-\\udfff]")


def _child_tag_like(parent: ET.Element, local_name: str, fallback_namespace: str) -> str:
    namespace = tag_namespace(parent.tag) or fallback_namespace
    return f"{{{namespace}}}{local_name}"


def _children_by_local(parent: ET.Element, local_name: str) -> list[ET.Element]:
    return [child for child in list(parent) if tag_local_name(child.tag) == local_name]


def _first_child_by_local(parent: ET.Element, local_name: str) -> ET.Element | None:
    for child in parent:
        if tag_local_name(child.tag) == local_name:
            return child
    return None


_FONT_REF_ATTRIBUTES = ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user")
_FONT_FACE_LANG_TO_REF = {
    "HANGUL": "hangul",
    "LATIN": "latin",
    "HANJA": "hanja",
    "JAPANESE": "japanese",
    "OTHER": "other",
    "SYMBOL": "symbol",
    "USER": "user",
}


def _normalize_color(value: str | None) -> str | None:
    return normalize_color(value)


def _char_height_from_points(value: int | float | None) -> str | None:
    if value is None:
        return None
    return str(max(round(float(value) * 100), 0))


def _serialize_xml(element: ET.Element) -> bytes:
    """Return a UTF-8 encoded XML document for *element*, a tab in ``hp:t`` as ``hp:tab``."""
    element = without_markup_nodes(element)
    xml_bytes = ET.tostring(element, encoding="utf-8", xml_declaration=False)
    if element.tag in {_HS + "sec", _HH + "head"}:
        root = LET.fromstring(xml_bytes)
        tabs_as_elements(root)
        return serialize_compat_root(root)
    # Written by lxml, as Hangul writes XML: an empty element is ``<a/>``, not ElementTree's ``<a />``. The
    # declaration and the root's namespace declarations are put back as the part had them when the package
    # writes it (``hwpx.opc.xml_utils.keep_source_form``).
    return tab_elements_in(LET.tostring(LET.fromstring(xml_bytes), encoding="utf-8", xml_declaration=True))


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


class SameElement:
    """Equality for the document's wrapper objects: two of them are equal when they wrap the same XML
    element (``doc.paragraphs[3] == p`` whichever call made each), and they hash alike, so a
    paragraph, run, table, cell, note, memo or object can be a dict key or a set member and
    ``doc.paragraphs.index(p)`` finds it. A wrapper is never equal to another kind of value.

    The hash follows the element: an object whose element changes (a 6.x memo moved into its MEMO
    field) is a new key afterwards."""

    __slots__ = ()
    element: Any

    # A name the object does not have: reading it names the public one it most likely meant, and
    # assigning to it warns that the file is not changed (the functions above).
    if not TYPE_CHECKING:  # type checkers keep reporting a name that does not exist
        __getattr__ = unknown_getattr
        __setattr__ = guarded_setattr

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SameElement):
            return NotImplemented
        return self.element is other.element

    def __hash__(self) -> int:
        return id(self.element)


class IdSource:
    """Where the ids and timestamps a document mints come from.

    ``HwpxDocument.new(seed=..., now=...)`` gives the document one
    (``HwpxOxmlDocument._id_source``), used for that document only: every place
    that makes an id or a date is handed the source of the document it is for.
    With a *seed*, every
    paragraph/object/memo id is drawn from ``random.Random(seed)`` instead of
    ``uuid4``: the same calls in the same order give the same ids, in another
    process too. The values keep the range of the random ids (1 .. 2**31 - 1)
    and never repeat within one source. With *now*, every automatic timestamp
    (the new document's creation date, memo and tracked-change dates) is that
    moment instead of the clock.
    """

    __slots__ = ("seed", "now", "_rng", "_issued")

    def __init__(self, seed: "int | None" = None, now: "datetime | None" = None) -> None:
        if now is not None and now.tzinfo is None:
            now = now.astimezone()
        self.seed = seed
        self.now = now.astimezone(timezone.utc) if now is not None else None
        self._rng = Random(seed) if seed is not None else None
        self._issued: set[int] = set()

    def next_id(self) -> "str | None":
        if self._rng is None:
            return None
        while True:
            value = self._rng.getrandbits(31)
            if value and value not in self._issued:
                self._issued.add(value)
                return str(value)


def keep_ids_clear_of(ids: "IdSource | None", values: "Iterable[str | None]") -> None:
    """*values* (ids the document took in with what was brought from elsewhere) are not handed out by
    *ids* afterwards. Two documents made with the same seed hand out the same ids, so one that took in
    the other's fields was later given the id of one of them for a copy of its own (a copied table row),
    and neither field could be filled by id (``field-ambiguous``). A source without a seed draws at
    random and needs no telling."""

    if ids is None or ids._rng is None:
        return
    ids._issued.update(  # what the source can hand out: a decimal number below 2**31
        int(value) for value in values if value and len(value) <= 10 and value.isascii() and value.isdigit())


class PendingIds(IdSource):
    """The source of a shape made for no document yet (a ``ContainerMember``): its ids are written
    empty, and the document that takes it gives them (``container.bind_member_ids``)."""

    __slots__ = ()

    def next_id(self) -> "str | None":
        return ""


#: Where a group member made before any document takes it gets its ids from (none yet).
PENDING_IDS = PendingIds()


def current_time(ids: "IdSource | None") -> datetime:
    """Now in UTC, unless *ids* (the source of the document the date is for) fixes the clock."""

    if ids is not None and ids.now is not None:
        return ids.now
    return datetime.now(timezone.utc)


def _new_id(ids: "IdSource | None") -> str:
    """A new paragraph/object/memo id for the document whose source is *ids*.

    Every caller passes the source of the document the id goes into (``None``: a document
    without ``seed=``, or a part in no document), so one document's seed never reaches another.
    """

    if ids is not None:
        value = ids.next_id()
        if value is not None:
            return value
    return str(uuid4().int & 0x7FFFFFFF)


def _paragraph_id(ids: "IdSource | None") -> str:
    """Generate an identifier for a new paragraph element."""
    return _new_id(ids)


def _object_id(ids: "IdSource | None") -> str:
    """Generate an identifier suitable for table and shape objects."""
    return _new_id(ids)


def _memo_id(ids: "IdSource | None") -> str:
    """Generate a lightweight identifier for memo elements."""
    return _new_id(ids)


#: Headers and footers, whose ``id`` a copy renews.
_COPY_RENEWED_STORY_TAGS = frozenset(f"{_HP}{name}" for name in ("header", "footer"))
#: Objects whose ``id`` a copy renews unless it is ``0`` (a group member, as Hancom writes them). Earlier
#: a copy kept the ids of lines, rectangles, ellipses, arcs, polygons, curves, connectors and charts.
_COPY_RENEWED_OBJECT_TAGS = frozenset(f"{_HP}{name}" for name in (
    "tbl", "pic", "container", "ole", "equation", "textart", "video",
    "line", "rect", "ellipse", "arc", "polygon", "curve", "connectLine", "chart"))


def _refresh_copied_paragraph_subtree_ids(paragraph: ET.Element, *, ids: "IdSource | None") -> None:
    """Assign fresh local identifiers inside a copied paragraph subtree.

    This is intentionally narrow: it refreshes paragraph ids for the copied
    paragraph and any nested paragraphs (for example inside table cells), plus
    common object identifiers used by tables/shapes/notes. Reference-style
    attributes such as ``borderFillIDRef`` are left untouched.
    """

    for node in paragraph.iter():
        if node.tag == f"{_HP}p":
            node.set("id", _paragraph_id(ids))
            continue

        same = "id" in node.attrib and node.get("id") == node.get("instid")
        if "id" in node.attrib and (node.tag in _COPY_RENEWED_STORY_TAGS or (
                node.tag in _COPY_RENEWED_OBJECT_TAGS and node.get("id") != "0")):
            # an object's id="0" -- a group member, as Hancom writes members -- stays
            node.set("id", _object_id(ids))

        # 개체(그림·도형 등)의 속성명은 "instid", 각주·미주는 "instId"다
        # (스키마·한/글). 어느 철자든 값만 재발급하고 속성명은 그대로 둔다.
        renewed = node.get("id")  # the id just given (or kept), for an instid that was equal to it
        for inst_attr in ("instid", "instId"):
            if inst_attr in node.attrib:
                # Hancom writes an object's id and instid alike (1,114 of the 1,433 objects with both in
                # the Hancom-saved fixtures; the others are group members, id 0): a copy keeps them so
                keep = same and inst_attr == "instid"
                node.set(inst_attr, renewed if keep and renewed is not None else _object_id(ids))


def _clone_paragraph_element(paragraph: ET.Element, *, ids: "IdSource | None") -> ET.Element:
    """Return a deep-copied paragraph element with refreshed local ids.

    Cached line layout (``hp:linesegarray``) is dropped from the clone and
    every nested paragraph (table cells, drawing text): a clone is always
    new content at a new position, so the source's absolute layout never
    holds for it. Hancom re-lays-out cache-less paragraphs cleanly
    (render-verified), while a carried cache is a latent glyph-overlap
    hazard the save-time stale sweep cannot judge once the text and cache
    disagree through a non-clearing edit path.
    """

    cloned = deepcopy(paragraph)
    _refresh_copied_paragraph_subtree_ids(cloned, ids=ids)
    for node in cloned.iter():
        if _element_local_name(node) == "p":
            _clear_paragraph_layout_cache(node)
    return cloned


def _create_paragraph_element(
    text: str,
    *,
    ids: "IdSource | None",
    char_pr_id_ref: str | int | None = None,
    para_pr_id_ref: str | int | None = None,
    style_id_ref: str | int | None = None,
    paragraph_attributes: Optional[dict[str, str]] = None,
    run_attributes: Optional[dict[str, str]] = None,
    parent: ET.Element | None = None,
) -> ET.Element:
    """Return a paragraph element populated with a single run and text node."""

    attrs = {"id": _paragraph_id(ids), **_DEFAULT_PARAGRAPH_ATTRS}  # id first, as Hancom writes it
    attrs.update(paragraph_attributes or {})

    if para_pr_id_ref is not None:
        attrs["paraPrIDRef"] = str(para_pr_id_ref)
    if style_id_ref is not None:
        attrs["styleIDRef"] = str(style_id_ref)

    if parent is None:
        paragraph = ET.Element(f"{_HP}p", attrs)
    else:
        paragraph = parent.makeelement(_child_tag_like(parent, "p", _HP_NS), attrs)

    run_attrs: dict[str, str] = dict(run_attributes or {})
    if char_pr_id_ref is not None:
        run_attrs.setdefault("charPrIDRef", str(char_pr_id_ref))
    else:
        run_attrs.setdefault("charPrIDRef", "0")

    run = paragraph.makeelement(_child_tag_like(paragraph, "run", _HP_NS), run_attrs)
    paragraph.append(run)
    _append_text_with_tabs(run, text)
    return paragraph


_LAYOUT_CACHE_ELEMENT_NAMES = {"linesegarray"}


def _clear_paragraph_layout_cache(paragraph: ET.Element) -> int:
    """Remove cached layout metadata such as ``<hp:lineSegArray>``, also of the paragraphs holding its cell or caption."""

    removed = 0
    for target in (paragraph, *holding_paragraphs(paragraph)):  # their line is as tall as the table it grows
        for child in [c for c in target if _element_local_name(c).lower() in _LAYOUT_CACHE_ELEMENT_NAMES]:
            target.remove(child)
            removed += 1
    return removed


def _simple_paragraph_text_length(paragraph: ET.Element) -> int | None:
    total = 0
    for child in paragraph:
        child_name = _element_local_name(child).lower()
        if child_name in _LAYOUT_CACHE_ELEMENT_NAMES:
            continue
        if child_name != "run":
            return None
        for run_child in child:
            run_child_name = _element_local_name(run_child).lower()
            if run_child_name == "t":
                if holds_tracked_deletion_mark(run_child):
                    return None
                total += hancom_text_length(run_child)
            elif run_child_name in {
                "tab",
                "linebreak",
                "hyphen",
                "nbspace",
            } or _is_tab_control_element(run_child):
                total += 1
            else:
                return None
    return total


def _remove_stale_paragraph_layout_cache(paragraph: ET.Element) -> bool:
    text_length = _simple_paragraph_text_length(paragraph)
    if text_length is None:
        return False

    stale = False
    for child in paragraph:
        if _element_local_name(child).lower() not in _LAYOUT_CACHE_ELEMENT_NAMES:
            continue
        for line_seg in child:
            if _element_local_name(line_seg).lower() != "lineseg":
                continue
            textpos = line_seg.get("textpos")
            if textpos is None:
                continue
            try:
                if line_seg_past_text(line_seg, text_length):
                    stale = True
                    break
            except ValueError:
                stale = True
                break
        if stale:
            break

    if stale:
        _clear_paragraph_layout_cache(paragraph)
    return stale


def _element_local_name(node: ET.Element) -> str:
    # Delegates to ``tag_local_name`` so comment / PI nodes (whose ``tag`` is a
    # callable such as ``etree.Comment``, not a string) yield ``""`` instead of
    # raising; ``""`` never matches a real OWPML tag, so such nodes are skipped.
    return tag_local_name(node.tag)


def _definition_id_keys(raw: str | None) -> tuple[str, ...]:
    """The keys a header definition's ``id`` is found under: as written and as a plain number
    (``"01"`` also under ``"1"``), as the definition dicts (``as_dict()``) key them."""

    if not raw:
        return ()
    try:
        normalized = str(int(raw))
    except (TypeError, ValueError):
        return (raw,)
    return (raw,) if normalized == raw else (raw, normalized)


def _lookup_keys(identifier: int | str | None) -> tuple[str, ...]:
    """The keys an id lookup tries, in order: as given (stripped) and then as a plain number --
    ``HwpxOxmlHeader._lookup_by_id``'s rule."""

    if identifier is None:
        return ()
    key = identifier.strip() if isinstance(identifier, str) else str(identifier)
    if not key:
        return ()
    try:
        normalized = str(int(key))
    except (TypeError, ValueError):
        return (key,)
    return (key,) if normalized == key else (key, normalized)


#: Characters the inline atoms of ``hp:t`` mixed content stand for -- the
#: reading ``hwpx.tools.text_extractor`` gives with ``preserve_breaks``.
_TEXT_INLINE_ATOMS: dict[str, str] = {
    "tab": "\t", "lineBreak": "\n", "nbSpace": "\u00a0", "fwSpace": "\u3000", "hyphen": "\u00ad",
}


def _text_element_content(element: ET.Element, *, tab: str = "\t") -> str:
    """Return the text of an ``hp:t``, including what follows its inline children.

    Hancom writes tabs, line breaks and special spaces *inside* ``hp:t``
    (``<hp:t>성<hp:fwSpace/>명<hp:tab/>홍길동</hp:t>``). Other element children
    keep their own text; empty marks (highlight, tracked change) add nothing.
    """

    parts = [element.text or ""]
    for child in element:
        name = _element_local_name(child)
        if name in _TEXT_INLINE_ATOMS:
            parts.append(tab if name == "tab" else _TEXT_INLINE_ATOMS[name])
        elif name:
            parts.append("".join(child.itertext()))
        parts.append(child.tail or "")
    return "".join(parts)


def _append_child(
    parent: ET.Element,
    tag: str,
    attrib: dict[str, str] | None = None,
) -> ET.Element:
    """Create and append a child element compatible with both lxml and stdlib.

    Uses ``parent.makeelement()`` so the child type matches the parent.
    """
    child = parent.makeelement(tag, attrib or {})
    parent.append(child)
    return child


def _reposition_child_before_any(
    parent: ET.Element,
    child: ET.Element,
    before_local_names: "Iterable[str]",
) -> None:
    """Move *child* (assumed just appended, i.e. currently ``parent``'s last
    child) to just before the first *other* sibling whose local name is in
    *before_local_names* — or leave it at the end if none is present.

    Shared by object-caption/shape-drawText authoring: both need to land a
    freshly created element at a schema-anchored position without depending
    on any one optional sibling being present (실코퍼스 실측 — Hancom's own
    child order sometimes disagrees with the XSD's declared sequence, so
    this anchors on whatever real neighbour is actually there instead of
    assuming one). Callers create the element via :func:`_append_child`
    first — element construction and repositioning are kept as two calls so
    the tag literal stays directly next to ``_append_child`` (원장 write
    분류기가 태그 리터럴을 그 인접 관용구로만 인식한다).
    """

    before = set(before_local_names)
    target_index: int | None = None
    for index, existing in enumerate(parent):
        if existing is child:
            continue
        if tag_local_name(existing.tag) in before:
            target_index = index
            break
    if target_index is None:
        return
    parent.remove(child)
    parent.insert(target_index, child)


def _reposition_child_after_any(
    parent: ET.Element,
    child: ET.Element,
    after_local_names: "Iterable[str]",
) -> None:
    """Move *child* (assumed just appended) to just after the *last* existing
    sibling whose local name is in *after_local_names* — or leave it at the
    end if none is present (which, since ``child`` was just appended, is
    already where it is).

    ``hp:caption`` uses this anchored on ``outMargin``: 실코퍼스 실측(표·
    도형 둘 다) — 캡션은 항상 outMargin 바로 다음에 온다, 반면 그 뒤에
    무엇이 오는지(표는 inMargin, 도형은 shapeComment, 그림은 아예 없음)는
    호스트 종류마다 다르다. "이름 X 앞"이 아니라 "이름 X 뒤"로 고정하면
    호스트 종류에 기대지 않는다.
    """

    after = set(after_local_names)
    target_index: int | None = None
    for index, existing in enumerate(parent):
        if existing is child:
            continue
        if tag_local_name(existing.tag) in after:
            target_index = index
    if target_index is None:
        return
    parent.remove(child)
    insert_at = target_index + 1
    # child 제거로 target_index 이후 원소가 한 칸씩 당겨졌을 수 있는데,
    # target_index 자체는 child보다 앞이었으므로(방금 찾은 마지막 일치가
    # child가 아니었다) 영향받지 않는다.
    parent.insert(insert_at, child)


def _is_tab_control_element(node: ET.Element) -> bool:
    return tag_local_name(node.tag) == "ctrl" and (node.get("id") or "").lower() == "tab"


def _run_text_mark(node: ET.Element) -> "str | None":
    """The character a child of ``hp:run`` written beside ``hp:t`` reads as in ``paragraph.text``:
    ``"\t"`` for ``hp:tab`` or a tab ``hp:ctrl``, ``"\n"`` for ``hp:lineBreak``, ``None`` for anything
    else. Hancom writes both inside ``hp:t``; the schema also allows them here (DEV-017) and other
    writers put them here, so every reading and every offset counts them the same way (#1000)."""

    name = tag_local_name(node.tag)
    if name == "tab" or _is_tab_control_element(node):
        return "\t"
    if name == "lineBreak":
        return "\n"
    return None


#: U+00A0 (NO-BREAK SPACE) -> hp:nbSpace, U+3000 (IDEOGRAPHIC SPACE) -> hp:fwSpace,
#: written only when asked for (``add_run(expand_special_characters=True)``).
#: Real corpus (error__20230818__test.hwpx, error__20251107__test.hwpx,
#: error__20250808__...hwpx) confirms both sit nested inside a single hp:t via
#: mixed content (<hp:t>before<hp:nbSpace/>after</hp:t>), the same shape
#: _fill_text_element gives hp:tab and hp:lineBreak.
_RUN_CHOICE_ATOM_MARKERS: dict[str, str] = {
    "\u00a0": "nbSpace",
    "\u3000": "fwSpace",
}

#: A tab, or a line break typed as "\n", "\r\n" or "\r": written as the element Hancom writes for it.
_TEXT_MARK_SPLIT_RE = _re.compile(r"(\t|\r\n|\r|\n)")
#: The same, plus the special spaces of :data:`_RUN_CHOICE_ATOM_MARKERS`.
_TEXT_MARK_AND_SPACE_SPLIT_RE = _re.compile(r"(\t|\r\n|\r|\n|[" + "".join(_RUN_CHOICE_ATOM_MARKERS) + "])")


def _fill_text_element(text_element: ET.Element, value: str, *, special_spaces: bool = False) -> None:
    """Make *value* the text of the ``hp:t`` *text_element*, each tab as an ``hp:tab`` and each line break
    (``"\\n"``, ``"\\r\\n"`` or ``"\\r"``) as an ``hp:lineBreak`` inside it.

    That is how Hancom writes them (``<hp:t>이름<hp:tab/>홍길동<hp:lineBreak/>주소</hp:t>``). An ``hp:tab``
    beside ``hp:t`` in the run is dropped when Hancom opens the document, with the tab stops it would use.
    *special_spaces* also writes each no-break space as ``hp:nbSpace`` and each full-width space as
    ``hp:fwSpace`` (:data:`_RUN_CHOICE_ATOM_MARKERS`); without it they stay characters of the text.
    """

    _require_text(value)
    tab_tag = _child_tag_like(text_element, "tab", _HP_NS)
    break_tag = _child_tag_like(text_element, "lineBreak", _HP_NS)
    parts =(_TEXT_MARK_AND_SPACE_SPLIT_RE if special_spaces else _TEXT_MARK_SPLIT_RE).split(value)
    text_element.text = _sanitize_text(parts[0])
    for mark, segment in zip(parts[1::2], parts[2::2]):
        marker_name = _RUN_CHOICE_ATOM_MARKERS.get(mark)
        if marker_name is not None:
            tag = _child_tag_like(text_element, marker_name, _HP_NS)
        else:
            tag = tab_tag if mark == "\t" else break_tag
        element = text_element.makeelement(tag, {})
        element.tail = _sanitize_text(segment)
        text_element.append(element)


def _append_text_with_tabs(run: ET.Element, value: str, *, special_spaces: bool = False) -> None:
    """Insert *value* as one ``hp:t``, each tab and line break (and, with *special_spaces*, each special
    space) as the element inside it Hancom writes for it (see :func:`_fill_text_element`)."""

    text_element = run.makeelement(_child_tag_like(run, "t", _HP_NS), {})
    run.append(text_element)
    _fill_text_element(text_element, value, special_spaces=special_spaces)


def _append_text_with_run_choice_atoms(run: ET.Element, value: str) -> None:
    """Insert *value* as a single ``hp:t``: tabs and line breaks as :func:`_append_text_with_tabs` writes
    them, and also each no-break or full-width space as its ``hp:nbSpace``/``hp:fwSpace`` element
    (:data:`_RUN_CHOICE_ATOM_MARKERS`) instead of a literal character in the text node."""

    _append_text_with_tabs(run, value, special_spaces=True)


def _normalize_length(value: str | None) -> str:
    if value is None:
        return ""
    return value.replace(" ", "").lower()


def _is_integer_literal(value: str | None) -> bool:
    if value is None:
        return False
    try:
        int(value.strip())
    except (TypeError, ValueError):
        return False
    return True


#: ``hc:imgBrush/@mode`` vocabulary: the 12 values of Core XML schema.xml:813-884 plus four the
#: schema leaves out and Hancom writes (its fill codes 10-13: LEFT_TOP ... RIGHT_TOP).
FILL_IMAGE_MODES = frozenset({
    "TILE", "TILE_HORZ_TOP", "TILE_HORZ_BOTTOM", "TILE_VERT_LEFT", "TILE_VERT_RIGHT", "TOTAL", "CENTER",
    "CENTER_TOP", "CENTER_BOTTOM", "LEFT_CENTER", "LEFT_TOP", "LEFT_BOTTOM", "RIGHT_CENTER", "RIGHT_TOP",
    "RIGHT_BOTTOM", "ZOOM",
})

#: ``hc:img/@effect`` vocabulary (Core XML schema.xml:602-624).
FILL_IMAGE_EFFECTS = frozenset({"REAL_PIC", "GRAY_SCALE", "BLACK_WHITE"})

#: ``hc:gradation/@type`` vocabulary (Core XML schema.xml:726-753). Real
#: corpus (hwpxlib_corpus, 2 files) observes only ``LINEAR``.
FILL_GRADIENT_TYPES = frozenset({"LINEAR", "RADIAL", "CONICAL", "SQUARE"})


def _normalize_enum_attr(value: str, allowed: frozenset[str], *, label: str) -> str:
    normalized = str(value or "").upper()
    if normalized not in allowed:
        raise ValueError(
            f"unsupported {label} {value!r}; expected one of " + ", ".join(sorted(allowed))
        )
    return normalized


def _normalize_border_type(border_type: str, allowed: frozenset[str]) -> str:
    return _normalize_enum_attr(border_type or "SOLID", allowed, label="border_type")


def _border_fill_image_gradient(
    element: ET.Element,
) -> "tuple[dict[str, str] | None, dict[str, object] | None]":
    """Return ``(image, gradient)`` observed in *element*'s ``fillBrush``.

    At most one is non-``None`` — the schema's ``fillBrush`` choice (Core XML
    schema.xml:650) allows exactly one of winBrush/gradation/imgBrush. Real
    corpus never violates this for ``hh:borderFill`` specifically (the shape
    ``fillBrush`` in ``reader_writer__SimplePolygon.hwpx`` does carry both a
    winBrush and an imgBrush sibling, but that is a *different* fillBrush use
    site — see ``objects.py``'s shape authoring, out of this function's
    scope). Defensively, a ``hh:borderFill`` that did carry more than one
    sibling would report whichever is found first in document order rather
    than fabricating a merge.
    """

    fill_brush = next(
        (child for child in element if _element_local_name(child) == "fillBrush"),
        None,
    )
    if fill_brush is None:
        return None, None
    for child in fill_brush:
        name = _element_local_name(child)
        if name == "imgBrush":
            img = next((c for c in child if _element_local_name(c) == "img"), None)
            if img is None:
                continue
            return {
                "binaryItemIDRef": img.get("binaryItemIDRef") or "",
                "mode": child.get("mode") or "TILE",
                "bright": img.get("bright") or "0",
                "contrast": img.get("contrast") or "0",
                "effect": img.get("effect") or "REAL_PIC",
                "alpha": img.get("alpha") or "0",
            }, None
        if name == "gradation":
            colors = [c.get("value") for c in child if _element_local_name(c) == "color"]
            return None, {
                "type": child.get("type") or "LINEAR",
                "angle": child.get("angle") or "90",
                "centerX": child.get("centerX") or "0",
                "centerY": child.get("centerY") or "0",
                "step": child.get("step") or "255",
                "colorNum": child.get("colorNum") or str(len(colors)),
                "stepCenter": child.get("stepCenter") or "50",
                "alpha": child.get("alpha") or "0",
                "colors": colors,
            }
    return None, None


def _border_fill_is_basic_solid_line(element: ET.Element) -> bool:
    if _element_local_name(element) != "borderFill":
        return False

    for attr, expected in _BASIC_BORDER_FILL_ATTRIBUTES.items():
        actual = element.get(attr)
        if attr == "centerLine":
            if (actual or "").upper() != expected:
                return False
        else:
            if actual != expected:
                return False

    for child_name, child_attrs in _BASIC_BORDER_CHILDREN:
        child = element.find(f"{_HH}{child_name}")
        if child is None:
            return False
        for attr, expected in child_attrs.items():
            actual = child.get(attr)
            if attr == "type":
                if (actual or "").upper() != expected:
                    return False
            elif attr == "width":
                if _normalize_length(actual) != _normalize_length(expected):
                    return False
            elif attr == "color":
                if (actual or "").upper() != expected.upper():
                    return False
            else:
                if actual != expected:
                    return False

    for child in element:
        if _element_local_name(child) == "fillBrush":
            return False

    return True


def _create_basic_border_fill_element(border_id: str) -> ET.Element:
    attrs = {"id": border_id, **_BASIC_BORDER_FILL_ATTRIBUTES}
    element = ET.Element(f"{_HH}borderFill", attrs)
    for child_name, child_attrs in _BASIC_BORDER_CHILDREN:
        ET.SubElement(element, f"{_HH}{child_name}", dict(child_attrs))
    return element


def _border_fill_child_attrs(
    *,
    active: bool,
    color: str,
    width: str,
    border_type: str = "SOLID",
) -> dict[str, str]:
    return {
        "type": border_type if active else "NONE",
        "width": width,
        "color": color,
    }


def _normalize_border_side_names(active_borders: Iterable[str] | None) -> set[str]:
    if active_borders is None:
        return set(_BORDER_SIDE_ELEMENTS)
    normalized: set[str] = set()
    for side in active_borders:
        key = str(side).strip().lower()
        if key not in _BORDER_SIDE_ELEMENTS:
            raise ValueError(f"unsupported border side: {side!r}")
        normalized.add(key)
    return normalized


#: The width Hancom writes on a side drawn with no line (``type="NONE"``).
NONE_SIDE_WIDTH = "0.1 mm"


def _normalize_border_sides(
    sides: "Mapping[str, Mapping[str, Any] | None] | None",
    *,
    border_color: str,
    border_width: str,
    border_type: str,
    allowed_types: frozenset[str],
    type_aliases: "Mapping[str, str]",
) -> dict[str, tuple[str, str, str]]:
    """``{side: (type, width, color)}`` for the sides *sides* draws on their own.

    A side maps to ``{"type", "width_mm", "color"}``, each optional (the uniform
    border's value stands in), or to ``None`` for no line on that side. ``width_mm``
    is a number of mm on Hancom's width list (:func:`~hwpx.oxml.utils.line_width_text`;
    6.x's ``"width": "0.4 mm"`` string is refused with the new key named). A side with no line is
    ``("NONE", "0.1 mm", color)``, the width Hancom writes there.
    """

    from ..errors import HwpxValueError
    from .utils import line_width_text

    lines: dict[str, tuple[str, str, str]] = {}
    for side, spec in (sides or {}).items():
        key = str(side).strip().lower()
        unknown = sorted(set(spec) - {"type", "width_mm", "color"}) if spec is not None else []
        if key not in _BORDER_SIDE_ELEMENTS or unknown:
            renamed = " — 7.0: 'width': '0.4 mm' is now 'width_mm': 0.4 (mm, a number)" if "width" in unknown else ""
            raise HwpxValueError(
                (f"unsupported keys {unknown!r} for border side {side!r}" if unknown else f"unsupported border side {side!r}")
                + renamed,
                code="style-border-side-invalid",
                context={"side": str(side), "unknownKeys": unknown},
                suggestion="Name sides 'left', 'right', 'top' or 'bottom', each mapped to None or to a mapping "
                "with any of 'type', 'width_mm' (a number of mm on Hancom's width list) and 'color'.",
            )
        if spec is None:
            # no line, written as Hancom writes one: 0.1 mm (9,768 of the 9,772 NONE sides in the 1,257
            # Hancom-saved fixtures; the other 4 0.4 mm, none the width of a line beside it)
            lines[key] = ("NONE", NONE_SIDE_WIDTH, border_color)
            continue
        line_type = str(spec.get("type") or border_type).upper()
        width_mm = spec.get("width_mm")
        lines[key] = (
            _normalize_border_type(type_aliases.get(line_type, line_type), allowed_types),
            normalize_line_width(border_width) if width_mm is None
            else line_width_text(width_mm, argument=f"sides[{key!r}]['width_mm']"),
            _normalize_color(spec.get("color")) or border_color,
        )
    return lines


def _border_fill_fill_color(element: ET.Element) -> str | None:
    fill_brush = next(
        (child for child in element if _element_local_name(child) == "fillBrush"),
        None,
    )
    if fill_brush is None:
        return None
    win_brush = next(
        (child for child in fill_brush if _element_local_name(child) == "winBrush"),
        None,
    )
    if win_brush is None:
        return None
    return win_brush.get("faceColor")


def _border_fill_matches_fill(
    element: ET.Element,
    *,
    fill_color: str | None,
    fill_image: "Mapping[str, str] | None",
    fill_gradient: "Mapping[str, object] | None",
) -> bool:
    """The fill-only half of :func:`_border_fill_matches` — split out to keep
    that function's own branch count inside the C901 ratchet."""

    if fill_image is not None or fill_gradient is not None:
        existing_image, existing_gradient = _border_fill_image_gradient(element)
        if existing_image != (dict(fill_image) if fill_image is not None else None):
            return False
        if existing_gradient != (dict(fill_gradient) if fill_gradient is not None else None):
            return False
        return True

    expected_fill = _normalize_color(fill_color)
    if _border_fill_fill_color(element) != expected_fill:
        return False
    return not any(_border_fill_image_gradient(element))


def _border_fill_matches(
    element: ET.Element,
    *,
    border_color: str,
    border_width: str,
    fill_color: str | None,
    fill_image: "Mapping[str, str] | None" = None,
    fill_gradient: "Mapping[str, object] | None" = None,
    active_borders: set[str],
    border_type: str = "SOLID",
    side_lines: "Mapping[str, tuple[str, str, str]] | None" = None,
) -> bool:
    if _element_local_name(element) != "borderFill":
        return False
    for attr, expected in _BASIC_BORDER_FILL_ATTRIBUTES.items():
        actual = element.get(attr)
        if attr == "centerLine":
            if (actual or "").upper() != expected:
                return False
        elif actual != expected:
            return False

    if not _border_fill_matches_fill(
        element, fill_color=fill_color, fill_image=fill_image, fill_gradient=fill_gradient,
    ):
        return False

    for side, child_name in _BORDER_SIDE_ELEMENTS.items():
        line = (side_lines or {}).get(side) or (
            border_type if side in active_borders else "NONE", border_width, border_color)
        if not _border_line_matches(element.find(f"{_HH}{child_name}"), *line):
            return False
    if any(
        (child := element.find(f"{_HH}{name}")) is None or (child.get("type") or "").upper() != "NONE"
        for name in ("slash", "backSlash")
    ):
        return False
    return _border_line_matches(element.find(f"{_HH}diagonal"), *_HANCOM_DIAGONAL.values())


def _border_line_matches(child: ET.Element | None, line_type: str, width: str, color: str) -> bool:
    """Whether the border line *child* (a side or the diagonal) is *line_type*, *width* and *color*."""

    return (
        child is not None
        and (child.get("type") or "").upper() == line_type
        and _normalize_length(child.get("width")) == _normalize_length(width)
        and (child.get("color") or "").upper() == color.upper()
    )


def _attach_new_child(parent: ET.Element, new_child: ET.Element) -> None:
    """Append *new_child* (built via plain ``ET.Element``) to *parent*,
    converting it to lxml first when *parent* is an lxml tree. The
    ``isinstance``+``fromstring`` dance every ``ensure_*`` creator in
    header_part.py repeats — one shared copy instead of one per call site.
    """

    if isinstance(parent, LET._Element) and not isinstance(new_child, LET._Element):
        new_child = LET.fromstring(ET.tostring(new_child, encoding="utf-8"))
    parent.append(new_child)


def _update_item_count(element: ET.Element, child_local_name: str) -> None:
    element.set("itemCnt", str(len(element.findall(f"{_HH}{child_local_name}"))))


def _append_fill_brush(
    parent: ET.Element,
    *,
    fill_color: str | None,
    fill_image: "Mapping[str, str] | None" = None,
    fill_gradient: "Mapping[str, object] | None" = None,
) -> None:
    """Append ``hc:fillBrush`` (winBrush/imgBrush/gradation) to *parent* if any
    fill was requested — the schema's fillBrush choice (Core XML
    schema.xml:650), so at most one branch fires. Used by
    :func:`_create_border_fill_element`, and for the picture and gradation of a
    border fill derived from another (``hwpx.oxml.formatting.set_border_fill_image``
    and ``set_border_fill_gradient``).
    """

    if fill_image is not None:
        fill_brush = _append_child(parent, f"{_HC}fillBrush")
        img_brush = _append_child(fill_brush, f"{_HC}imgBrush", {"mode": fill_image["mode"]})
        _append_child(
            img_brush,
            f"{_HC}img",
            {
                "binaryItemIDRef": fill_image["binaryItemIDRef"],
                "bright": fill_image["bright"],
                "contrast": fill_image["contrast"],
                "effect": fill_image["effect"],
                "alpha": fill_image["alpha"],
            },
        )
    elif fill_gradient is not None:
        fill_brush = _append_child(parent, f"{_HC}fillBrush")
        gradation = _append_child(
            fill_brush,
            f"{_HC}gradation",
            {
                "type": str(fill_gradient["type"]),
                "angle": str(fill_gradient["angle"]),
                "centerX": str(fill_gradient["centerX"]),
                "centerY": str(fill_gradient["centerY"]),
                "step": str(fill_gradient["step"]),
                "colorNum": str(fill_gradient["colorNum"]),
                "stepCenter": str(fill_gradient["stepCenter"]),
                "alpha": str(fill_gradient["alpha"]),
            },
        )
        colors = fill_gradient["colors"]
        assert isinstance(colors, Iterable)
        for color in colors:
            _append_child(gradation, f"{_HC}color", {"value": str(color)})
    else:
        normalized_fill = _normalize_color(fill_color)
        if normalized_fill is not None:
            fill_brush = _append_child(parent, f"{_HC}fillBrush")
            _append_child(
                fill_brush,
                f"{_HC}winBrush",
                {"faceColor": normalized_fill, "hatchColor": "#FF000000", "alpha": "0"},
            )


def _create_border_fill_element(
    border_id: str,
    *,
    border_color: str,
    border_width: str,
    fill_color: str | None,
    fill_image: "Mapping[str, str] | None" = None,
    fill_gradient: "Mapping[str, object] | None" = None,
    active_borders: set[str],
    border_type: str = "SOLID",
    side_lines: "Mapping[str, tuple[str, str, str]] | None" = None,
) -> ET.Element:
    element = ET.Element(f"{_HH}borderFill", {"id": border_id, **_BASIC_BORDER_FILL_ATTRIBUTES})
    ET.SubElement(element, f"{_HH}slash", {"type": "NONE", "Crooked": "0", "isCounter": "0"})
    ET.SubElement(element, f"{_HH}backSlash", {"type": "NONE", "Crooked": "0", "isCounter": "0"})
    for side, child_name in _BORDER_SIDE_ELEMENTS.items():
        own = (side_lines or {}).get(side)
        ET.SubElement(
            element,
            f"{_HH}{child_name}",
            {"type": own[0], "width": own[1], "color": own[2]}
            if own
            else _border_fill_child_attrs(
                active=side in active_borders,
                color=border_color,
                width=border_width,
                border_type=border_type,
            ),
        )
    ET.SubElement(element, f"{_HH}diagonal", dict(_HANCOM_DIAGONAL))
    _append_fill_brush(element, fill_color=fill_color, fill_image=fill_image, fill_gradient=fill_gradient)
    return element


#: ``hh:memoPr`` attribute keys compared/emitted verbatim by
#: :func:`_memo_shape_matches`/:func:`_create_memo_shape_element` — every
#: schema attribute except ``id`` (Header XML schema.xml:1705-1753).
_MEMO_SHAPE_ATTRS = (
    "width", "lineWidth", "lineType", "lineColor", "fillColor", "activeColor", "memoType",
)


def _allocate_memo_shape_id(element: ET.Element) -> str:
    """Return the next ``hh:memoPr/@id`` — real corpus (6 files) starts at
    ``1``, never ``0`` (unlike ``hh:borderFill``), so this mirrors
    ``HwpxOxmlHeader._allocate_border_fill_id`` with that one difference.
    """

    existing: set[str] = {
        child.get("id") or "" for child in element.findall(f"{_HH}memoPr")
    }
    existing.discard("")
    numeric_ids: list[int] = []
    for value in existing:
        try:
            numeric_ids.append(int(value))
        except ValueError:
            continue
    next_id = 1 if not numeric_ids else max(numeric_ids) + 1
    candidate = str(next_id)
    while candidate in existing:
        next_id += 1
        candidate = str(next_id)
    return candidate


def _memo_shape_matches(element: ET.Element, spec: "Mapping[str, str]") -> bool:
    if _element_local_name(element) != "memoPr":
        return False
    return all(element.get(attr) == spec[attr] for attr in _MEMO_SHAPE_ATTRS)


def _create_memo_shape_element(shape_id: str, spec: "Mapping[str, str]") -> ET.Element:
    attrs = {"id": shape_id, **{attr: spec[attr] for attr in _MEMO_SHAPE_ATTRS}}
    return ET.Element(f"{_HH}memoPr", attrs)


def _normalize_memo_shape_spec(
    *,
    width: int,
    line_width: "int | str",
    line_type: str,
    line_color: str,
    fill_color: str,
    active_color: str,
    memo_type: str,
) -> dict[str, str]:
    """Validate/normalize ``ensure_memo_shape(...)`` into the plain attribute
    dict ``hh:memoPr`` needs (Header XML schema.xml:1705-1753). Defaults
    mirror the modal real-corpus profile (hwpxlib_corpus, 6 files: width
    15591, lineWidth 1, lineType SOLID, memoType NOMAL — the schema's own
    spelling, not a typo here) rather than the schema (which requires
    lineType/lineColor/fillColor/activeColor with no defaults at all).
    """

    return {
        "width": str(int(width)),
        "lineWidth": str(line_width),
        "lineType": _normalize_enum_attr(line_type, LINE_TYPE2_VALUES, label="line_type"),
        "lineColor": _normalize_color(line_color) or "#000000",
        "fillColor": _normalize_color(fill_color) or "#CCFF99",
        "activeColor": _normalize_color(active_color) or "#FFFF99",
        "memoType": _normalize_enum_attr(memo_type, MEMO_TYPE_VALUES, label="memo_type"),
    }


def _ensure_memo_shape(
    element: ET.Element, spec: "Mapping[str, str]"
) -> "tuple[str, ET.Element | None]":
    """Find-or-prepare one ``hh:memoPr`` matching *spec* inside *element*
    (``hh:memoProperties``). Returns ``(id, None)`` if an existing shape
    already matches, else ``(new_id, new_unattached_element)`` — the caller
    (``HwpxOxmlHeader.ensure_memo_shape``) owns attaching it via
    :func:`_attach_new_child` plus ``itemCnt``/``mark_dirty`` bookkeeping.
    """

    for memo_pr in element.findall(f"{_HH}memoPr"):
        if _memo_shape_matches(memo_pr, spec):
            existing_id = memo_pr.get("id")
            if existing_id:
                return existing_id, None
    new_id = _allocate_memo_shape_id(element)
    return new_id, _create_memo_shape_element(new_id, spec)


def _distribute_size(total: int, parts: int) -> list[int]:
    """Return *parts* integers that sum to *total* and are as even as possible."""

    if parts <= 0:
        return []

    base = total // parts
    remainder = total - (base * parts)
    sizes: list[int] = []
    for index in range(parts):
        value = base
        if remainder > 0:
            value += 1
            remainder -= 1
        sizes.append(max(value, 0))
    return sizes


def _default_cell_attributes(border_fill_id_ref: str) -> dict[str, str]:
    return {
        "name": "",
        "header": "0",
        "hasMargin": "0",
        "protect": "0",
        "editable": "0",
        "dirty": "0",
        "borderFillIDRef": border_fill_id_ref,
    }


def _default_cell_paragraph_attributes(ids: "IdSource | None") -> dict[str, str]:
    return paragraph_attributes(_paragraph_id(ids))


def _default_cell_margin_attributes() -> dict[str, str]:
    return {"left": "0", "right": "0", "top": "0", "bottom": "0"}


def _default_cell_inner_margin_attributes() -> dict[str, str]:
    """Hancom's new-table cell padding: 1.8 mm left/right, 0.5 mm top/bottom.

    Measured from real Hancom-authored gold documents
    (specs/056-authoring-fidelity-audit — the audit found our former 0
    padding makes text hug the borders, visibly unlike a Hancom table).
    """

    return {"left": "510", "right": "510", "top": "141", "bottom": "141"}


def _get_int_attr(element: ET.Element, name: str, default: int = 0) -> int:
    """Return *name* attribute of *element* as an integer."""

    value = element.get(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _optional_int_attr(element: ET.Element, name: str) -> int | None:
    """Return *name* as an int, or ``None`` if absent/unparseable.

    Unlike :func:`_get_int_attr`, this distinguishes "attribute omitted"
    (schema-legal for e.g. ``lineNumberShape``'s attributes, all optional
    with no declared default) from "present and zero".
    """

    value = element.get(name)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _get_bool_attr(element: ET.Element, name: str, default: bool = False) -> bool:
    """Return *name* attribute of *element* as a boolean.

    OWPML xs:boolean allows both "0"/"1" and "true"/"false" lexical forms,
    and this schema mixes them (``wonggojiFormat`` defaults "0",
    ``hideFirstHeader`` defaults "false") — both are accepted here.
    """

    value = element.get(name)
    if value is None:
        return default
    return value not in ("0", "false", "False", "FALSE")


def _bool_str(value: bool) -> str:
    """Serialize a boolean as the OWPML ``"true"``/``"false"`` literal."""

    return "true" if value else "false"


def _apply_optional_attrs(element: ET.Element, pairs: Iterable[tuple[str, str | None]]) -> bool:
    """Set each non-``None`` ``(name, value)`` pair on *element* if it differs.

    Shared "partial update" primitive: every ``set_*``/``ensure_*`` helper
    that only touches attributes a caller actually passed (leaving the rest
    of an existing element alone) can reuse this instead of repeating the
    same ``for``/``if`` loop. Returns whether anything actually changed.
    """

    changed = False
    for name, value in pairs:
        if value is not None and element.get(name) != value:
            element.set(name, value)
            changed = True
    return changed


def _apply_optional_bool_attrs(element: ET.Element, pairs: Iterable[tuple[str, bool | None]]) -> bool:
    """Boolean-valued sibling of :func:`_apply_optional_attrs`.

    Compares via :func:`_get_bool_attr` (accepts "0"/"1" and "true"/"false")
    rather than raw string equality, and serializes with :func:`_bool_str`.
    """

    changed = False
    for name, value in pairs:
        if value is not None and _get_bool_attr(element, name, False) != value:
            element.set(name, _bool_str(value))
            changed = True
    return changed


#: ``hh:font/@type``·``hh:substFont/@type`` 어휘(OWPML ``FontType``). 실코퍼스
#: 176파일 6741건 전수는 TTF/HFT 둘뿐이지만(REP 관측 0), 스키마가 REP를
#: 정의하므로 거부하지 않는다 — 편차 레지스트리 원칙(실문서가 이기되, 스키마가
#: 허용하는 값을 미리 막지는 않는다).
_FONT_TYPES = frozenset({"REP", "TTF", "HFT"})


def _zero_one_bool_str(value: bool) -> str:
    # 일부 OWPML 불리언 속성은 "true"/"false"(``_bool_str``)가 아니라 "0"/"1"을
    # 쓴다 — 실측 확인된 자리: hh:font/hh:substFont의 isEmbedded(6741건 전수
    # "0"/"1"만) 및 hh:tabPr의 autoTabLeft/autoTabRight(142건 전수 동일).
    return "1" if value else "0"


def _normalize_font_langs(lang: "str | Iterable[str] | None") -> tuple[str, ...]:
    """``ensure_font`` 의 *lang* 인자를 검증·정규화한다.

    생략(``None``)이면 실코퍼스 다수 관행대로 7개 lang 전부
    (:data:`~.canonical_defaults.FONTFACE_LANGS`)를 돌려준다.
    """

    from ..errors import HwpxValueError
    from .canonical_defaults import FONTFACE_LANGS

    if lang is None:
        return FONTFACE_LANGS
    candidates: tuple[object, ...] = (lang,) if isinstance(lang, str) else tuple(lang)
    normalized: list[str] = []
    for value in candidates:
        upper = str(value).strip().upper()
        if upper not in FONTFACE_LANGS:
            raise HwpxValueError(
                f"unsupported font lang {value!r}",
                code="style-font-lang-invalid",
                context={"requested": value, "available": list(FONTFACE_LANGS)},
                suggestion=f"lang 은 {', '.join(FONTFACE_LANGS)} 중 하나(또는 그 조합)여야 합니다.",
            )
        if upper not in normalized:
            normalized.append(upper)
    if not normalized:
        raise HwpxValueError(
            "lang must not be empty",
            code="style-font-lang-invalid",
            suggestion=f"lang 은 {', '.join(FONTFACE_LANGS)} 중 하나(또는 그 조합)여야 합니다.",
        )
    return tuple(normalized)


def _validate_font_type(value: str | None, *, param_name: str) -> str:
    normalized = str(value or "TTF").strip().upper()
    if normalized not in _FONT_TYPES:
        from ..errors import HwpxValueError

        raise HwpxValueError(
            f"unsupported {param_name} {value!r}",
            code="style-font-type-invalid",
            context={"requested": value, "available": sorted(_FONT_TYPES)},
            suggestion=f"{param_name} 은 {sorted(_FONT_TYPES)} 중 하나여야 합니다.",
        )
    return normalized


def _fontface_insert_index(fontfaces: ET.Element, lang: str) -> int:
    """정규 순서(:data:`FONTFACE_LANGS`)를 지키는 새 ``hh:fontface`` 삽입 위치."""

    from .canonical_defaults import FONTFACE_LANGS

    target_rank = FONTFACE_LANGS.index(lang)
    insert_at = 0
    for index, child in enumerate(list(fontfaces)):
        child_lang = child.get("lang")
        if child_lang in FONTFACE_LANGS and FONTFACE_LANGS.index(child_lang) <= target_rank:
            insert_at = index + 1
    return insert_at


def _find_font_id(fontface: ET.Element, face: str) -> str | None:
    for font in fontface.findall(f"{_HH}font"):
        if font.get("face") == face:
            font_id = font.get("id")
            if font_id:
                return font_id
    return None


def _allocate_font_id(fontface: ET.Element) -> str:
    existing: set[str] = {child.get("id") or "" for child in fontface.findall(f"{_HH}font")}
    existing.discard("")
    numeric_ids: list[int] = []
    for value in existing:
        try:
            numeric_ids.append(int(value))
        except ValueError:
            continue
    next_id = 0 if not numeric_ids else max(numeric_ids) + 1
    candidate = str(next_id)
    while candidate in existing:
        next_id += 1
        candidate = str(next_id)
    return candidate


def _resolve_font_substitute(
    subst_face: str | None, subst_type: str | None
) -> tuple[str | None, str | None]:
    """Validate ``ensure_font``'s *subst_face*/*subst_type* pair.

    ``subst_type`` alone is incomplete (schema requires ``substFont/@face``);
    ``subst_face`` alone is enough (``subst_type`` defaults to ``"TTF"``).
    """

    from ..errors import HwpxValueError

    if subst_face is None:
        if subst_type is not None:
            raise HwpxValueError(
                "subst_type requires subst_face",
                code="style-font-substitute-incomplete",
                suggestion="대체 글꼴을 지정하려면 subst_face 도 함께 주세요.",
            )
        return None, None

    normalized_face = subst_face.strip()
    if not normalized_face:
        raise HwpxValueError(
            "subst_face must not be empty when a substitute font is given",
            code="style-font-substitute-incomplete",
        )
    return normalized_face, _validate_font_type(subst_type, param_name="subst_type")


def _build_font_element(
    *,
    font_id: str,
    face: str,
    font_type: str,
    is_embedded: bool,
    binary_item_id_ref: str | None,
    subst_face: str | None,
    subst_type: str | None,
    subst_is_embedded: bool,
    subst_binary_item_id_ref: str | None,
) -> ET.Element:
    attrs = {
        "id": font_id,
        "face": face,
        "type": font_type,
        "isEmbedded": _zero_one_bool_str(is_embedded),
    }
    # 실코퍼스 관행: 비-임베드 폰트는 binaryItemIDRef 속성 자체가 없다(1682/1682)
    # — substFont 쪽과 달리 빈 문자열로도 안 남는다.
    if binary_item_id_ref:
        attrs["binaryItemIDRef"] = binary_item_id_ref
    element = ET.Element(f"{_HH}font", attrs)
    if subst_face is not None:
        # 스키마 시퀀스: substFont 는 typeInfo 보다 앞선다(font 자식 중 첫째).
        ET.SubElement(
            element,
            f"{_HH}substFont",
            {
                "face": subst_face,
                "type": subst_type or "TTF",
                "isEmbedded": _zero_one_bool_str(subst_is_embedded),
                # 실코퍼스 관행: substFont 는 binaryItemIDRef 를 항상 갖되 값이
                # 없으면 빈 문자열로 남긴다(284/284) — font 와 반대다.
                "binaryItemIDRef": subst_binary_item_id_ref or "",
            },
        )
    return element


#: ``hh:tabItem/@type`` 어휘(OWPML ``TabPosType``). 실코퍼스 246건 전수는 LEFT만
#: 관측했지만(다중-tabItem 문서 4건), 스키마가 4종을 선언하므로 나머지도 받는다.
_TAB_STOP_TYPES = frozenset({"LEFT", "RIGHT", "CENTER", "DECIMAL"})

#: ``hc:LineType2`` 도메인(border 계열과 다른, 3D/WAVE가 없는 12값) — 스키마상
#: ``hh:tabItem/@leader``와 ``hh:memoPr/@lineType`` 둘 다 이 타입을 쓴다.
#: ``hh:tabItem`` 실코퍼스는 NONE만, ``hh:memoPr`` 실코퍼스(6파일)는 SOLID만 관측했다.
LINE_TYPE2_VALUES = frozenset({
    "NONE", "SOLID", "DOT", "DASH", "DASH_DOT", "DASH_DOT_DOT", "LONG_DASH",
    "CIRCLE", "DOUBLE_SLIM", "SLIM_THICK", "THICK_SLIM", "SLIM_THICK_SLIM",
})
_TAB_LEADER_TYPES = LINE_TYPE2_VALUES

#: ``hh:memoPr/@memoType`` 어휘(Header XML schema.xml:1740-1752). 실코퍼스
#: 6파일 전량 ``NOMAL``("NORMAL"의 스키마 원본 오타, 그대로 보존) — 추적 상태
#: 3종(USER_INSERT/DELETE/UPDATE)은 미관측이나 스키마가 선언하므로 받는다.
MEMO_TYPE_VALUES = frozenset({"NOMAL", "USER_INSERT", "USER_DELETE", "USER_UPDATE"})

#: ``hp:AutoNumNewNumType/@numType`` 어휘(ParaList XML schema.xml:2746-2757) —
#: ``hp:autoNum``과 ``hp:newNum``이 공유하는 타입. 실코퍼스(hwpxlib_corpus,
#: newNum 7+파일)는 ``PAGE``만 관측했다.
NEW_NUM_KINDS = frozenset({
    "PAGE", "FOOTNOTE", "ENDNOTE", "PICTURE", "TABLE", "EQUATION", "TOTAL_PAGE",
})


def _normalize_tab_stops(
    tab_stops: "Iterable[Mapping[str, object]] | None",
) -> tuple[tuple[int, str, str], ...]:
    """Validate/normalize ``ensure_tab_definition``'s *tab_stops* into
    ``(pos, type, leader)`` triples, in call order.

    Order is meaningful: real multi-stop documents list ``hh:tabItem``
    position-ascending, and dedupe (:func:`_tab_definition_matches`) treats
    the sequence as ordered.
    """

    if tab_stops is None:
        return ()

    from ..errors import HwpxValueError

    normalized: list[tuple[int, str, str]] = []
    for index, spec in enumerate(tab_stops):
        if "pos" not in spec or spec["pos"] is None:
            raise HwpxValueError(
                f"tab_stops[{index}] is missing 'pos'",
                code="paragraph-tab-pos-invalid",
                context={"index": index},
                suggestion="각 tab stop은 'pos'(HWPUNIT, 0 이상)가 필요합니다.",
            )
        try:
            pos = int(spec["pos"])  # type: ignore[call-overload]
        except (TypeError, ValueError):
            raise HwpxValueError(
                f"tab_stops[{index}]['pos'] must be an integer",
                code="paragraph-tab-pos-invalid",
                context={"index": index, "requested": spec["pos"]},
            ) from None
        if pos < 0:
            raise HwpxValueError(
                f"tab_stops[{index}]['pos'] must not be negative",
                code="paragraph-tab-pos-invalid",
                context={"index": index, "requested": pos},
            )
        tab_type = str(spec.get("type") or "LEFT").strip().upper()
        if tab_type not in _TAB_STOP_TYPES:
            raise HwpxValueError(
                f"unsupported tab stop type {spec.get('type')!r}",
                code="paragraph-tab-type-invalid",
                context={
                    "index": index,
                    "requested": spec.get("type"),
                    "available": sorted(_TAB_STOP_TYPES),
                },
                suggestion=f"type 은 {sorted(_TAB_STOP_TYPES)} 중 하나여야 합니다.",
            )
        leader = str(spec.get("leader") or "NONE").strip().upper()
        if leader not in _TAB_LEADER_TYPES:
            raise HwpxValueError(
                f"unsupported tab leader {spec.get('leader')!r}",
                code="paragraph-tab-leader-invalid",
                context={
                    "index": index,
                    "requested": spec.get("leader"),
                    "available": sorted(_TAB_LEADER_TYPES),
                },
                suggestion=f"leader 는 {sorted(_TAB_LEADER_TYPES)} 중 하나여야 합니다.",
            )
        normalized.append((pos, tab_type, leader))
    return tuple(normalized)


def _tab_stop_tuple_from(container: ET.Element) -> tuple[tuple[int, str, str], ...]:
    return tuple(
        (
            int(child.get("pos") or 0),
            child.get("type") or "LEFT",
            child.get("leader") or "NONE",
        )
        for child in container.findall(f"{_HH}tabItem")
    )


def _tab_definition_matches(
    element: ET.Element,
    *,
    auto_tab_left: bool,
    auto_tab_right: bool,
    tab_stops: tuple[tuple[int, str, str], ...],
) -> bool:
    if _get_bool_attr(element, "autoTabLeft", False) != auto_tab_left:
        return False
    if _get_bool_attr(element, "autoTabRight", False) != auto_tab_right:
        return False
    existing = _tab_stop_tuple_from(element)
    if not existing:
        # 한/글은 탭마다 hp:switch로 감싸 hp:case에 HWPUNIT 위치를 쓴다(DEV-022,
        # header.py의 parse_tab_definition과 같은 값). 이 값과 비교해야 같은 정의를
        # 다시 만들지 않는다.
        existing = tuple(
            stop
            for switch in element if _element_local_name(switch) == "switch"
            for case in switch if _element_local_name(case) == "case"
            for stop in _tab_stop_tuple_from(case)
        )
    return existing == tab_stops


def _allocate_tab_id(element: ET.Element) -> str:
    existing: set[str] = {child.get("id") or "" for child in element.findall(f"{_HH}tabPr")}
    existing.discard("")
    numeric_ids: list[int] = []
    for value in existing:
        try:
            numeric_ids.append(int(value))
        except ValueError:
            continue
    next_id = 0 if not numeric_ids else max(numeric_ids) + 1
    candidate = str(next_id)
    while candidate in existing:
        next_id += 1
        candidate = str(next_id)
    return candidate


def _build_tab_definition_element(
    tab_id: str,
    *,
    auto_tab_left: bool,
    auto_tab_right: bool,
    tab_stops: tuple[tuple[int, str, str], ...],
) -> ET.Element:
    element = ET.Element(
        f"{_HH}tabPr",
        {
            "id": tab_id,
            # 실코퍼스 142건 전수: autoTabLeft/autoTabRight는 "0"/"1"만 쓴다.
            "autoTabLeft": _zero_one_bool_str(auto_tab_left),
            "autoTabRight": _zero_one_bool_str(auto_tab_right),
        },
    )
    for pos, tab_type, leader in tab_stops:
        # As Hancom writes a tab stop (DEV-022): HWPUNIT in hp:case, twice that in hp:default.
        switch = ET.SubElement(element, f"{_HP}switch")
        case = ET.SubElement(switch, f"{_HP}case", {f"{_HP}required-namespace": _HWPUNITCHAR_NS})
        ET.SubElement(case, f"{_HH}tabItem", {"pos": str(pos), "type": tab_type, "leader": leader, "unit": "HWPUNIT"})
        default = ET.SubElement(switch, f"{_HP}default")
        ET.SubElement(default, f"{_HH}tabItem", {"pos": str(pos * 2), "type": tab_type, "leader": leader})
    return element


def _elements_structurally_equal(
    a: ET.Element, b: ET.Element, *, ignore_attrs: frozenset[str] = frozenset()
) -> bool:
    """Recursive tag/attrib/children equality, ignoring *ignore_attrs* at
    every level (typically ``{"id"}`` -- an allocated identity, not a
    structural property). Element text/tail are not compared -- every
    caller of this helper (``ensure_paragraph_format``'s dedupe) deals
    with attribute-only leaf families (paraPr/align/heading/margin/
    lineSpacing/breakSetting/border), never mixed text content, matching
    ``_tab_definition_matches``'s own attribute-based comparison one level
    up (a general recursive form of the same idea, needed here because
    paraPr's shape is too varied for a hand-enumerated field list).
    """

    return _compile_element_matcher(b, ignore_attrs=ignore_attrs)(a)


def _compile_element_matcher(
    built: ET.Element, *, ignore_attrs: frozenset[str] = frozenset()
) -> Callable[[ET.Element], bool]:
    """Prepare the unchanged side of a structural comparison once for this lookup.

    Attribute names/values, child order and ignored names have the same meaning as
    ``_elements_structurally_equal``. No state survives the ensure call.
    """

    tag = built.tag if isinstance(built.tag, str) else None
    attributes = {key: value for key, value in built.attrib.items() if key not in ignore_attrs}
    children = tuple(_compile_element_matcher(child, ignore_attrs=ignore_attrs) for child in built)

    def matches(candidate: ET.Element) -> bool:
        candidate_tag = candidate.tag if isinstance(candidate.tag, str) else None
        if candidate_tag != tag:
            return False
        if {key: value for key, value in candidate.attrib.items() if key not in ignore_attrs} != attributes:
            return False
        return len(candidate) == len(children) and all(check(child) for child, check in zip(candidate, children))

    return matches


def _find_matching_para_pr(para_properties: ET.Element, built: ET.Element) -> str | None:
    """Return an existing ``hh:paraPr`` id whose content matches *built*
    (ignoring ``id``), or ``None`` if none does. Split out of
    ``ensure_paragraph_format`` (kept as a separate function rather than
    inlined) purely to keep that function's own cyclomatic complexity
    under the C901 ratchet -- the loop itself has nothing paraPr-specific
    beyond applying the per-call prepared structural matcher.
    """

    matches = _compile_element_matcher(built, ignore_attrs=frozenset({"id"}))
    for candidate in para_properties.findall(f"{_HH}paraPr"):
        if matches(candidate):
            existing_id = candidate.get("id")
            if existing_id:
                return existing_id
    return None


def _ensure_tab_definition_element(
    container: ET.Element,
    *,
    tab_stops: "Iterable[Mapping[str, object]] | None",
    auto_tab_left: bool,
    auto_tab_right: bool,
    normalized_stops: "tuple[tuple[int, str, str], ...] | None" = None,
) -> tuple[str, bool]:
    """Find-or-create the ``hh:tabPr`` matching this spec inside *container*
    (the ``hh:tabProperties`` element). Returns ``(tab_id, created)`` so the
    caller only marks the header dirty when something actually changed.

    *normalized_stops* is what :func:`_normalize_tab_stops` already made of *tab_stops* (a caller that
    checks the stops before it makes *container*): the stops are then not read a second time.
    """

    if normalized_stops is None:
        normalized_stops = _normalize_tab_stops(tab_stops)
    for tab_pr in container.findall(f"{_HH}tabPr"):
        if _tab_definition_matches(
            tab_pr,
            auto_tab_left=auto_tab_left,
            auto_tab_right=auto_tab_right,
            tab_stops=normalized_stops,
        ):
            tab_id = tab_pr.get("id")
            if tab_id:
                return tab_id, False

    new_id = _allocate_tab_id(container)
    new_tab_pr = _build_tab_definition_element(
        new_id,
        auto_tab_left=auto_tab_left,
        auto_tab_right=auto_tab_right,
        tab_stops=normalized_stops,
    )
    if isinstance(container, LET._Element):
        new_tab_pr = LET.fromstring(ET.tostring(new_tab_pr, encoding="utf-8"))
    container.append(new_tab_pr)
    container.set("itemCnt", str(len(container.findall(f"{_HH}tabPr"))))
    return new_id, True


def _default_sublist_attributes() -> dict[str, str]:
    """Return standard attributes for a ``<hp:subList>`` element.

    Matches real HWPX output and the OWPML ParaListType schema.
    ``vertAlign`` defaults to "CENTER" for table cells; callers can
    override as needed.
    """
    return {
        "id": "",
        "textDirection": "HORIZONTAL",
        "lineWrap": "BREAK",
        "vertAlign": "CENTER",
        "linkListIDRef": "0",
        "linkListNextIDRef": "0",
        "textWidth": "0",
        "textHeight": "0",
        "hasTextRef": "0",
        "hasNumRef": "0",
    }


def _header_missing(*, state: bool = False) -> Exception:
    """The error for a document without a ``header.xml`` part: a ``ValueError`` too, or with *state* the
    ``HwpxStateError`` the font and tab paths have always raised."""

    from ..errors import HwpxStateError, HwpxValueError

    if state:
        return HwpxStateError("document does not contain any headers", code="document-header-missing")
    return HwpxValueError(
        "document does not contain any headers",
        code="document-header-missing",
        suggestion="Check that this is an intact HWPX package.",
    )
