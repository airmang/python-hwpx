# SPDX-License-Identifier: Apache-2.0
"""Editing a part's XML as text, in one place (088 S3).

The byte-preserving editors (:mod:`hwpx.patch`, :mod:`hwpx.body_patch`, :mod:`hwpx.table_patch`) change a
part by splicing its text, so that what they leave alone stays byte for byte. Each used to read the text
with regular expressions of its own, and a reading one got right the others got wrong: decoded search was
only in ``patch``, a self-closing ``charPr`` was only understood in ``body_patch``, and a copy's fields and
equations were numbered afresh only in ``table_patch``'s row copy. Everything here reads the text as XML
does:

* markup is a comment, CDATA, a processing instruction, a declaration or a tag whose attribute values are
  quoted (a ``>`` in a value does not end it); nothing inside the first four is an element;
* an element is found by its local name whatever its prefix, and a self-closing one is an element too;
* the text of a ``t`` is the decoded character data between its markup: a search for ``"R&D"`` finds the
  ``R&amp;D`` the file holds, and a search for ``"amp"`` does not;
* a copy of content takes fresh numbers for everything that must not be shared (:func:`mark_clone` and
  :func:`number_clones`).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Callable, Iterator

__all__ = [
    "MARKUP_PATTERN",
    "Tag",
    "PAIR_MARKS",
    "attributes",
    "broken_pairs",
    "describe_broken_pairs",
    "clone_list_item",
    "element_spans",
    "escape_text",
    "find_element",
    "find_text",
    "find_text_in_t",
    "holds",
    "item_attributes",
    "iter_tags",
    "remove_elements",
    "Run",
    "runs",
    "text_of",
    "mark_clone",
    "number_clones",
    "set_attribute",
    "text_segments",
]

#: Markup: a comment, CDATA, a processing instruction, a declaration, or a tag (quoted attribute values may
#: hold ``>``). What lies between two matches is character data.
MARKUP_PATTERN = r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<![^>]*>|<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>"
_MARKUP_RE = re.compile(MARKUP_PATTERN, re.DOTALL)
_TAG_NAME_RE = re.compile(r"<(/?)([^\s/>]+)")
_ATTRIBUTE_RE = re.compile(r"""\s+([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_REFERENCE_RE = re.compile(r"&(#x[0-9A-Fa-f]+|#[0-9]+|lt|gt|amp|quot|apos);")
_ENTITIES = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "apos": "'"}
_LINE_MARK_RE = re.compile(r"(\t|\r\n|\r|\n)")


@dataclass(frozen=True, slots=True)
class Tag:
    """One start, end or empty-element tag: where it is, its qualified name and its local name."""

    start: int
    end: int
    name: str
    closing: bool
    empty: bool

    @property
    def local(self) -> str:
        return self.name.rpartition(":")[2]

    @property
    def prefix(self) -> str:
        return self.name.rpartition(":")[0]


def iter_tags(xml: str, start: int = 0, end: int | None = None) -> Iterator[Tag]:
    """The tags of *xml* between *start* and *end*, in order. Comments, CDATA, processing instructions and
    declarations are skipped: what looks like a tag inside them is not one."""

    stop = len(xml) if end is None else end
    for markup in _MARKUP_RE.finditer(xml, start, stop):
        token = markup.group(0)
        if token.startswith(("<!", "<?")):
            continue
        name = _TAG_NAME_RE.match(token)
        if name is None:
            continue
        closing = bool(name.group(1))
        yield Tag(markup.start(), markup.end(), name.group(2), closing, not closing and token.endswith("/>"))


def element_spans(
    xml: str, local: str, *, outermost: bool = False, start: int = 0, end: int | None = None
) -> list[tuple[int, int]]:
    """The (start, end) of every element named *local* (any prefix) in *xml*, ordered by start; an
    empty element is one too. With *outermost* only those not inside another element named *local* (a
    section's own paragraphs, not those of its table cells)."""

    spans: list[tuple[int, int]] = []
    stack: list[int] = []
    for tag in iter_tags(xml, start, end):
        if tag.local != local:
            continue
        if tag.empty:
            if not (outermost and stack):
                spans.append((tag.start, tag.end))
        elif tag.closing:
            if stack:
                opened = stack.pop()
                if not (outermost and stack):
                    spans.append((opened, tag.end))
        else:
            stack.append(tag.start)
    spans.sort()
    return spans


def find_element(
    xml: str, local: str, *, attribute: tuple[str, str] | None = None, start: int = 0, end: int | None = None
) -> tuple[int, int, int] | None:
    """The first element named *local* (any prefix) whose *attribute* (name, value) is as given:
    (start, end of its start tag, end). ``None`` when there is none."""

    stack: list[Tag] = []
    for tag in iter_tags(xml, start, end):
        if tag.local != local:
            continue
        if tag.closing:
            if stack:
                opened = stack.pop()
                if _wanted(xml, opened, attribute):
                    return opened.start, opened.end, tag.end
            continue
        if tag.empty:
            if _wanted(xml, tag, attribute):
                return tag.start, tag.end, tag.end
            continue
        stack.append(tag)
    return None


def _wanted(xml: str, tag: Tag, attribute: tuple[str, str] | None) -> bool:
    if attribute is None:
        return True
    name, value = attribute
    return attributes(xml[tag.start : tag.end]).get(name) == value


def attributes(tag: str) -> dict[str, str]:
    """The attributes of a start tag, decoded, by qualified name."""

    name = _TAG_NAME_RE.match(tag)
    found: dict[str, str] = {}
    position = name.end() if name is not None else 0
    attribute = _ATTRIBUTE_RE.match(tag, position)
    while attribute is not None:
        key, double, single = attribute.groups()
        found[key] = _decode(double if double is not None else single)[0]
        attribute = _ATTRIBUTE_RE.match(tag, attribute.end())
    return found


def set_attribute(tag: str, name: str, value: str) -> str:
    """The start tag *tag* with attribute *name* set to *value* (escaped): changed where it is, or added
    after the last attribute."""

    escaped = html.escape(value, quote=True)
    head = _TAG_NAME_RE.match(tag)
    position = head.end() if head is not None else 0
    attribute = _ATTRIBUTE_RE.match(tag, position)
    last = position
    while attribute is not None:
        if attribute.group(1) == name:
            group = 2 if attribute.group(2) is not None else 3
            return tag[: attribute.start(group)] + escaped + tag[attribute.end(group) :]
        last = attribute.end()
        attribute = _ATTRIBUTE_RE.match(tag, attribute.end())
    return f'{tag[:last]} {name}="{escaped}"{tag[last:]}'


def holds(xml: str, local: str) -> bool:
    """Whether *xml* has an element named *local* (any prefix) outside comments and CDATA."""

    return any(tag.local == local and not tag.closing for tag in iter_tags(xml))


def remove_elements(xml: str, local: str) -> str:
    """*xml* without its elements named *local* (any prefix), empty or not."""

    for start, end in reversed(element_spans(xml, local, outermost=True)):
        xml = xml[:start] + xml[end:]
    return xml


@dataclass(frozen=True, slots=True)
class Run:
    """One run and the text it holds itself: its start tag, its ``charPrIDRef``, the (start, end) of the
    content of each ``t`` it holds directly, and whether it holds other runs (a table, a text box or a
    note in it)."""

    open_start: int
    open_end: int
    char_pr: str | None
    texts: tuple[tuple[int, int], ...]
    holds_runs: bool


def runs(xml: str) -> list[Run]:
    """Every run of *xml* at any depth, ordered by start. A run can hold a table, a text box or a note with
    runs of their own; each ``t`` belongs to the run that holds it directly."""

    done: list[Run] = []
    stack: list[dict[str, object]] = []
    text_open: int | None = None
    text_depth = 0
    for tag in iter_tags(xml):
        local = tag.local
        if local == "run":
            if tag.closing:
                if stack:
                    top = stack.pop()
                    done.append(Run(top["a"], top["b"], top["id"], tuple(top["texts"]), bool(top["holds"])))  # type: ignore[arg-type]
                continue
            if stack:
                stack[-1]["holds"] = True
            char_pr = attributes(xml[tag.start : tag.end]).get("charPrIDRef")
            if tag.empty:
                done.append(Run(tag.start, tag.end, char_pr, (), False))
            else:
                stack.append({"a": tag.start, "b": tag.end, "id": char_pr, "texts": [], "holds": False})
        elif local == "t" and not tag.empty:
            if tag.closing:
                text_depth -= 1
                if text_depth == 0 and text_open is not None:
                    if stack:
                        stack[-1]["texts"].append((text_open, tag.start))  # type: ignore[attr-defined]
                    text_open = None
            else:
                text_depth += 1
                if text_depth == 1:
                    text_open = tag.end
    done.sort(key=lambda run: run.open_start)
    return done


def item_attributes(header: str, item_local: str) -> list[dict[str, str]]:
    """The attributes of each definition named *item_local* in *header* (each ``charPr``), in order."""

    return [
        attributes(header[tag.start : tag.end])
        for tag in iter_tags(header)
        if tag.local == item_local and not tag.closing
    ]


# --------------------------------------------------------------------------- #
# The text of hp:t
# --------------------------------------------------------------------------- #
def text_segments(xml: str, start: int = 0, end: int | None = None) -> Iterator[tuple[int, int]]:
    """The (start, end) of each run of character data directly inside a ``t`` element (any prefix):
    the text between its start tag, the elements in it (a tab, a line break, a mark) and its end tag."""

    for seg_start, seg_end, _prefix in _t_segments(xml, start, end):
        yield seg_start, seg_end


def _t_segments(xml: str, start: int = 0, end: int | None = None) -> Iterator[tuple[int, int, str]]:
    """:func:`text_segments`, each with the prefix of the ``t`` it is in."""

    opened: list[str] = []
    cursor = None
    for markup in _MARKUP_RE.finditer(xml, start, len(xml) if end is None else end):
        token = markup.group(0)
        if opened and cursor is not None and markup.start() > cursor:
            yield cursor, markup.start(), opened[-1]
        cursor = markup.end()
        if token.startswith(("<!", "<?")):
            continue  # a comment or CDATA inside t is not text to edit
        name = _TAG_NAME_RE.match(token)
        if name is None:
            continue
        prefix, _, local = name.group(2).rpartition(":")
        if local != "t":
            continue
        if name.group(1):
            if opened:
                opened.pop()
        elif not token.endswith("/>"):
            opened.append(prefix)


def _decode(text: str) -> tuple[str, list[int]]:
    """*text* with its character and entity references resolved, and for each character of the result
    the offset in *text* where it starts (one more entry: the end)."""

    decoded: list[str] = []
    starts: list[int] = []
    position = 0
    for reference in _REFERENCE_RE.finditer(text):
        for offset in range(position, reference.start()):
            decoded.append(text[offset])
            starts.append(offset)
        name = reference.group(1)
        if name.startswith("#x"):
            character = chr(int(name[2:], 16))
        elif name.startswith("#"):
            character = chr(int(name[1:]))
        else:
            character = _ENTITIES[name]
        decoded.append(character)
        starts.append(reference.start())
        position = reference.end()
    for offset in range(position, len(text)):
        decoded.append(text[offset])
        starts.append(offset)
    starts.append(len(text))
    return "".join(decoded), starts


def find_text(xml: str, needle: str, start: int = 0, end: int | None = None) -> list[tuple[int, int]]:
    """Where *needle* is in the text of the ``t`` elements of *xml* (see :func:`text_segments`), as
    (start, end) in *xml*: compared with the decoded text, so ``"R&D"`` finds ``R&amp;D`` and ``"amp"``
    finds nothing in it. A match lies within one run of character data; text split by a tab, another
    element or another ``t`` is not found."""

    return [(hit_start, hit_end) for hit_start, hit_end, _prefix in find_text_in_t(xml, needle, start, end)]


def find_text_in_t(
    xml: str, needle: str, start: int = 0, end: int | None = None
) -> list[tuple[int, int, str]]:
    """:func:`find_text`, each match with the prefix of its ``t`` (what a tab or a line break put in its
    place is written with: :func:`escape_text`)."""

    if not needle:
        return []
    hits: list[tuple[int, int, str]] = []
    for seg_start, seg_end, prefix in _t_segments(xml, start, end):
        decoded, starts = _decode(xml[seg_start:seg_end])
        position = decoded.find(needle)
        while position != -1:
            hits.append((seg_start + starts[position], seg_start + starts[position + len(needle)], prefix))
            position = decoded.find(needle, position + len(needle))
    return hits


def text_of(xml: str) -> str:
    """The decoded text of the ``t`` elements of *xml*, joined (their tabs and line breaks left out)."""

    return "".join(_decode(xml[start:end])[0] for start, end in text_segments(xml))


def escape_text(text: str, prefix: str = "hp") -> str:
    """*text* as the content of a ``t``: escaped, each tab an ``<hp:tab/>`` and each line break an
    ``<hp:lineBreak/>`` (with *prefix*), as Hancom writes them. Hancom reads a tab only as that element; a
    raw tab character in ``t`` keeps it laying the paragraph out forever."""

    qualified = f"{prefix}:" if prefix else ""
    return "".join(
        (f"<{qualified}tab/>" if part == "\t" else f"<{qualified}lineBreak/>")
        if index % 2
        else html.escape(part, quote=False)
        for index, part in enumerate(_LINE_MARK_RE.split(text))
    )


# --------------------------------------------------------------------------- #
# Definitions in the header
# --------------------------------------------------------------------------- #
def clone_list_item(
    header: str, list_local: str, item_local: str, base_id: str, edit: Callable[[str], str]
) -> tuple[str, str]:
    """Copy the definition ``item_local`` with ``id`` *base_id* (a ``charPr`` in ``charProperties``) to
    the end of its list, numbered one past the largest id there, changed by *edit* (given the copy, start
    tag to end tag or the empty element), and count it in the list's ``itemCnt``. Returns the header and
    the new id. ``KeyError`` when there is no such definition or list."""

    from .errors import HwpxLookupError

    found = find_element(header, item_local, attribute=("id", base_id))
    if found is None:
        raise HwpxLookupError(
            f"{item_local} {base_id} not found", code="header-definition-missing", context={"id": base_id}
        )
    listed = find_element(header, list_local)
    if listed is None or listed[1] == listed[2]:
        raise HwpxLookupError(f"{list_local} not found", code="header-definition-missing")
    list_start, list_open_end, list_end = listed
    ids = [
        int(value)
        for tag in iter_tags(header, list_open_end, list_end)
        if tag.local == item_local and not tag.closing
        for value in (attributes(header[tag.start : tag.end]).get("id", ""),)
        if value.isdigit()
    ]
    new_id = str(max(ids) + 1 if ids else 0)
    start, open_end, end = found
    copy = set_attribute(header[start:open_end], "id", new_id) + header[open_end:end]
    copy = edit(copy)
    close = header.rindex("</", list_start, list_end)
    header = header[:close] + copy + header[close:]
    list_tag = header[list_start:list_open_end]
    count = attributes(list_tag).get("itemCnt")
    if count is not None and count.isdigit():
        header = header[:list_start] + set_attribute(list_tag, "itemCnt", str(int(count) + 1)) + header[list_open_end:]
    return header, new_id


# --------------------------------------------------------------------------- #
# Copies take fresh numbers
# --------------------------------------------------------------------------- #
_CLONE_MARK_RE = re.compile(r"hwpx-clone:(\d+):([oizfmp]):([^\"'<:]*):")
_clone_serial = iter(range(1, 1 << 62))
_OPENING_RE = re.compile(r"""<([\w:.-]+)\b((?:"[^"]*"|'[^']*'|[^'">])*)>""")
_CLONE_ATTR_RE = re.compile(r"""(\s([\w:.-]+)\s*=\s*)(["'])(.*?)\3""", re.S)
_MEMO_PARAMS_RE = re.compile(r"""(<(?:[\w.-]+:)?fieldBegin\b[^>]*\btype=(["'])MEMO\2[^>]*>)(.*?</(?:[\w.-]+:)?parameters>)""", re.S)
_NUMBERED_RE = re.compile(r"""\s(?:id|instid|instId|beginIDRef)\s*=\s*["'](\d+)["']""")
_Z_ORDER_RE = re.compile(r"""\szOrder\s*=\s*["'](-?\d+)["']""")
_MEMO_BEGIN_RE = re.compile(r"""<(?:[\w.-]+:)?fieldBegin\b[^>]*\btype\s*=\s*(["'])MEMO\1""")
_MEMO_NUMBER_RE = re.compile(r'<(?:[\w.-]+:)?integerParam name="Number">(\d+)<')


class CloneRefused(ValueError):
    """Content that cannot be copied as text: it points into another part or definition."""


def mark_clone(
    content: str, *, paragraphs: bool = False, refuse: Callable[[str], Exception] | None = None
) -> str:
    """Copy *content* as Hancom pastes a copy: paragraphs, objects (pictures, shapes, equations, notes),
    fields and memos marked for fresh numbers (:func:`number_clones`). A field keeps its ``fieldid`` and
    name and a bookmark its name, as Hancom's copy does; a connector copied loses its ends
    (``subjectIDRef="0"``). A table copied takes a fresh ``id`` and a ``zOrder`` on top. Content that points
    into another part or definition (a chart, linked text boxes, a header or footer) is refused with
    *refuse*'s error (:class:`CloneRefused` by default), and so is a memo whose text a memogroup keeps. With *paragraphs* each paragraph takes a fresh
    ``id`` too (paragraphs often share one, so each is numbered on its own)."""

    for start, stop in element_spans(content, "fieldBegin"):
        begin = content[start:stop]
        if _MEMO_BEGIN_RE.match(begin) and not holds(begin, "subList"):
            # Its text lives in a memogroup the field names: a copy would be a second field on one memo.
            message = "a memo whose text is kept in a memogroup, not in its field"
            raise (refuse(message) if refuse is not None else CloneRefused(f"cannot copy {message}"))
    serial = next(_clone_serial)
    occurrences = iter(range(1, 1 << 62))

    def mark(kind: str, value: str) -> str:
        return f"hwpx-clone:{serial}:{kind}:{value}:"

    def opening(match: re.Match[str]) -> str:
        tag, body = match.group(1), match.group(2)
        local = tag.rpartition(":")[2]
        if local == "p":
            if not paragraphs:
                return match.group(0)

            def paragraph_id(m: re.Match[str]) -> str:
                if m.group(2) != "id":
                    return m.group(0)
                return m.group(1) + m.group(3) + mark("p", f"{m.group(4)}.{next(occurrences)}") + m.group(3)

            return "<" + tag + _CLONE_ATTR_RE.sub(paragraph_id, body) + ">"
        attrs = {m.group(2): m.group(4) for m in _CLONE_ATTR_RE.finditer(body)}
        linked = any(attrs.get(name) not in (None, "", "0") for name in ("linkListIDRef", "linkListNextIDRef"))
        if linked or "chartIDRef" in attrs or local in ("header", "footer"):
            message = "content with local identities or references (a header, footer, chart or linked text box)"
            raise (refuse(message) if refuse is not None else CloneRefused(f"cannot copy {message}"))
        memo = local == "fieldBegin" and attrs.get("type") == "MEMO"
        # Hancom saves the shapes inside a group with zOrder 0 and ids of 0 or shared within the group;
        # only the group is numbered, so a copied shape keeps both.
        grouped = attrs.get("groupLevel") not in (None, "", "0")

        def attr(m: re.Match[str]) -> str:
            name, value = m.group(2), m.group(4)
            if name == "subjectIDRef":
                value = "0"
            elif local == "fieldBegin" and name == "id" and value:
                value = mark("f", value)
            elif local == "fieldEnd" and name == "beginIDRef" and value:
                value = mark("f", value)
            elif memo and name == "zorder":
                value = mark("m", attrs.get("id", ""))
            elif local not in ("fieldBegin", "fieldEnd") and name == "id" and value not in ("", "0") and not grouped:
                value = mark("o", value)
            elif name in ("instid", "instId") and value not in ("", "0"):
                value = mark("i", value)
            elif name == "zOrder" and value and not grouped:
                value = mark("z", value)
            return m.group(1) + m.group(3) + value + m.group(3)

        return "<" + tag + _CLONE_ATTR_RE.sub(attr, body) + ">"

    def memo_params(match: re.Match[str]) -> str:
        found = re.search(r"""\sid\s*=\s*["']([^"']*)["']""", match.group(1))
        memo_mark = mark("m", found.group(1) if found else "")
        params = re.sub(r'(<(?:[\w.-]+:)?integerParam name="Number">)[^<]*', lambda m: m.group(1) + memo_mark, match.group(3))
        params = re.sub(r'(<(?:[\w.-]+:)?stringParam name="ID">memo)\d+', lambda m: m.group(1) + memo_mark, params)
        params = re.sub(r'(<(?:[\w.-]+:)?stringParam name="Command">MEMO/[^/<]*/)\d+', lambda m: m.group(1) + memo_mark, params)
        return match.group(1) + params

    content = _MEMO_PARAMS_RE.sub(memo_params, content)
    return _OPENING_RE.sub(opening, content)


def number_clones(content: str, context: str, *, paragraph_ids: set[int] | None = None) -> str:
    """Fill in the numbers :func:`mark_clone` marked in *content*, as Hancom numbers what it pastes:
    each copied paragraph and object a fresh ``id`` (and ``instid``) used nowhere in *context* (the
    document, which may hold *content*) nor in *paragraph_ids*, a ``zOrder`` above the document's, each
    copied field a fresh ``id`` its end follows, and each copied memo the next memo number (its
    ``Number``, ``zorder``, ``memoN`` id and command)."""

    if "hwpx-clone:" not in content:
        return content
    text = context + content
    occupied = {int(v) for v in _NUMBERED_RE.findall(text)} | set(paragraph_ids or ())
    z_order = max((int(v) for v in _Z_ORDER_RE.findall(text)), default=-1)
    memo = max(
        (int(v) for v in _MEMO_NUMBER_RE.findall("".join(m.group(0) for m in _MEMO_PARAMS_RE.finditer(text)))),
        default=0,
    )
    assigned: dict[tuple[str, str, str], int] = {}
    next_number = 1

    def number(match: re.Match[str]) -> str:
        nonlocal next_number, z_order, memo
        serial, kind, original = match.groups()
        key = (serial, kind, original)
        if key not in assigned:
            if kind == "z":
                z_order += 1
                assigned[key] = z_order
            elif kind == "m":
                memo += 1
                assigned[key] = memo
            else:
                while next_number in occupied:
                    next_number += 1
                occupied.add(next_number)
                assigned[key] = next_number
        return str(assigned[key])

    return _CLONE_MARK_RE.sub(number, content)


# --------------------------------------------------------------------------- #
# Marks that come in pairs
# --------------------------------------------------------------------------- #
#: Marks that open and close a range, possibly across paragraphs: local name -> (pair kind, key attribute,
#: opens). A field's end names its begin; a tracked change's begin and end share an ``Id``.
PAIR_MARKS: dict[str, tuple[str, str, bool]] = {
    "fieldBegin": ("field", "id", True),
    "fieldEnd": ("field", "beginIDRef", False),
    "insertBegin": ("insert", "Id", True),
    "insertEnd": ("insert", "Id", False),
    "deleteBegin": ("delete", "Id", True),
    "deleteEnd": ("delete", "Id", False),
}


def broken_pairs(xml: str) -> frozenset[tuple[str, str, str]]:
    """The pairs of *xml* (a part) that are not a begin followed by its end, as (kind, key, problem):
    ``"end-first"`` (the end comes before its begin), ``"no-begin"``, ``"no-end"``.

    Hancom writes every pair begin first (fields across paragraphs too: none of the 1,352 corpus documents
    has an end before its begin); an edit that moves or drops part of a range breaks that.
    """

    opened: dict[tuple[str, str], int] = {}
    closed: set[tuple[str, str]] = set()
    problems: set[tuple[str, str, str]] = set()
    for tag in iter_tags(xml):
        if tag.closing:
            continue
        mark = PAIR_MARKS.get(tag.local)
        if mark is None:
            continue
        kind, key_name, opens = mark
        key = attributes(xml[tag.start : tag.end]).get(key_name)
        if key is None:
            continue
        pair = (kind, key)
        if opens:
            opened[pair] = opened.get(pair, 0) + 1
            if pair in closed:
                problems.add((kind, key, "end-first"))
        elif opened.get(pair):
            opened[pair] -= 1
        else:
            closed.add(pair)
            problems.add((kind, key, "no-begin"))
    for (kind, key), count in opened.items():
        if count:
            problems.add((kind, key, "no-end"))
    problems -= {(kind, key, "no-begin") for kind, key, problem in problems if problem == "end-first"}
    return frozenset(problems)


_PAIR_PROBLEMS = {
    "end-first": "its end would come before its begin",
    "no-begin": "its end would be left without its begin",
    "no-end": "its begin would be left without its end",
}


def describe_broken_pairs(problems: frozenset[tuple[str, str, str]] | set[tuple[str, str, str]]) -> str:
    """One sentence for the pairs an edit would break (:func:`broken_pairs`)."""

    kind, key, problem = sorted(problems)[0]
    more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
    return (
        f"the {kind} {key!r} runs over the paragraphs this edit moves or removes: {_PAIR_PROBLEMS[problem]}"
        f"{more}; move or remove the paragraphs from its begin to its end together, or remove the {kind} first"
    )

