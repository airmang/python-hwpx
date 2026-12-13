# SPDX-License-Identifier: Apache-2.0
"""Plan text edits around references without moving or rewriting the controls."""

from __future__ import annotations

import re
import warnings
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from ..errors import HwpxValueError
from ._document_primitives import _HP, _TEXT_INLINE_ATOMS, _text_element_content
from ._paragraph_text_edit import sanitize_keeping_tabs, set_text_with_tabs, text_marks_as_elements

_FIELDS = {"MEMO", "BOOKMARK", "HYPERLINK", "CLICK_HERE"}


_PENS = {f"{_HP}markpenBegin", f"{_HP}markpenEnd"}
_TRACKING = {f"{_HP}{name}" for name in ("insertBegin", "insertEnd", "deleteBegin", "deleteEnd")}
_ATOMS = {f"{_HP}{name}": atom for name, atom in _TEXT_INLINE_ATOMS.items()}


def _references(para: ET.Element) -> set[str]:
    kinds = set()
    for mark in para.iterfind(f"{_HP}run/{_HP}ctrl/*"):
        if mark.tag == f"{_HP}bookmark":
            kinds.add("point")
        elif mark.tag == f"{_HP}fieldBegin" and mark.get("type") in _FIELDS:
            kinds.add(mark.attrib["type"])
    for child in para.iterfind(f"{_HP}run/{_HP}t/*"):
        if child.tag in _PENS or child.tag in _TRACKING:
            kinds.add("highlight" if child.tag in _PENS else "tracking")
    return kinds


def refuse_range(*, memo: bool = False) -> HwpxValueError:
    if not memo:
        return HwpxValueError(
            "Cannot safely map a field or bookmark to the requested text",
            code="ref-text-range-unsupported",
            suggestion="Edit the target field or a specific text run.",
        )
    return HwpxValueError(
        "Cannot map the memo ranges unambiguously",
        code="table-cell-memo-range-unsupported",
        suggestion="Edit the specific text run, or remove and explicitly reattach the memo.",
    )


@dataclass(frozen=True)
class Change:
    run: ET.Element
    node: ET.Element
    value: str
    # Insert a missing text slot before (-1) or after (+1) a control.
    side: int = 0
    marks: tuple[tuple[int, ET.Element], ...] = ()


def _replacement(old: str, new: str) -> tuple[int, int, int]:
    """The one changed stretch, excluding the common prefix and suffix."""
    start = 0
    limit = min(len(old), len(new))
    while start < limit and old[start] == new[start]:
        start += 1
    tail = 0
    while tail < limit - start and old[-tail - 1] == new[-tail - 1]:
        tail += 1
    return start, len(old) - tail, len(new) - tail


def _project(old: str, new: str, a: int, b: int, edit: tuple[int, int, int]) -> tuple[int, int, str]:
    left, right, stop = edit
    delta = stop - right
    if a == b:
        # An existing point memo must not grow into a selection.
        point = a if a <= left else a + delta if a >= right else stop
        return point, point, ""
    if b <= left:
        return a, b, ""
    if a >= right:
        return a + delta, b + delta, ""
    selected = old[a:b]
    # Two independent edits around an untouched selection can look like one
    # large replacement. Only follow a unique occurrence in both strings.
    # A form label may repeat its placeholder ("이름: 이름"). Only
    # occurrences inside the changed text are candidates for the field.
    at = new.find(selected, left, stop) if left <= a and b <= right else -1
    if at >= 0:
        if (new.find(selected, at + 1, stop) >= 0 or old.find(selected, left, right) != a
                or old.find(selected, a + 1, right) >= 0):
            raise refuse_range()
        return at, at + len(selected), ""
    start, end = min(a, left), max(stop, b + delta)
    if start == end:
        return start, end, "memo-range-empty"
    # If the edit also consumed surrounding context, the replacement is a
    # fallback target. It is not proof that the old words survived.
    return start, end, "memo-range-replaced" if left < a or right > b else ""


def _protect_tracking(nodes: list[ET.Element], changes: list[Change]) -> None:
    """Compare the text between tracking marks, including runs without a mark."""
    edits = {edit.node: edit for edit in changes}
    active = set()
    for node in nodes:
        edit = edits.get(node)
        old = _text_element_content(node)
        new = edit.value if edit else old
        projected = {mark: pos for pos, mark in edit.marks} if edit else {}
        offset = len(node.text or "")
        before = after = 0
        for mark in node:
            if mark.tag in _TRACKING:
                pos = projected.get(mark, offset)
                if active and old[before:offset] != new[after:pos]:
                    raise _tracking_error()
                key = (mark.tag.removesuffix("Begin").removesuffix("End"), mark.get("Id"), mark.get("TcId"))
                if mark.tag.endswith("Begin") and key not in active:
                    active.add(key)
                elif mark.tag.endswith("End") and key in active:
                    active.remove(key)
                else:
                    raise _tracking_error()
                before, after = offset, pos
            offset += len(_ATOMS.get(mark.tag, "")) + len(mark.tail or "")
        if active and old[before:] != new[after:]:
            raise _tracking_error()
    if active or any(edit.side for edit in changes):
        raise _tracking_error()


def _tracking_error() -> HwpxValueError:
    return HwpxValueError(
        "The edit would rewrite tracked text or separate its marks.",
        code="paragraph-range-splits-mark",
        suggestion="Accept or reject the tracked change before editing its text.",
    )


def _inline_marks(node: ET.Element, old: str, new: str) -> Iterator[tuple[int, ET.Element]]:
    """Keep both ends even when the other end lives in an unchanged run."""
    if not len(node):
        return
    left, right, stop = _replacement(old, new)
    offset = len(node.text or "")
    previous = 0
    for child in node:
        if child.tag in _PENS or child.tag in _TRACKING:
            if offset == left == right and child.tag.endswith("Begin"):
                position = stop
            elif offset <= left:
                position = offset
            elif offset >= right:
                position = offset + stop - right
            else:
                position = min(offset, stop)
            if position < previous:
                raise refuse_range()
            previous = position
            yield position, child
        elif child.tag in _ATOMS:
            offset += len(_ATOMS[child.tag])
        else:
            raise refuse_range()
        offset += len(child.tail or "")


def _styled_changes(nodes: list[tuple[ET.Element, ET.Element]], new: str) -> list[Change]:
    """Keep unchanged text with its run. Replaced characters inherit the
    corresponding old style, surplus characters the last replaced style."""
    parts = [_text_element_content(node) for _, node in nodes]
    old = "".join(parts)
    if old == new:
        return []
    left, right, stop = _replacement(old, new)
    old_end = new_start = 0
    changes = []
    for i, ((run, node), part) in enumerate(zip(nodes, parts, strict=True)):
        old_end += len(part)
        if i == len(parts) - 1:
            new_end = len(new)
        elif old_end <= left:
            new_end = old_end
        elif old_end >= right:
            new_end = old_end + stop - right
        else:
            new_end = min(old_end, stop)
        value = new[new_start:new_end]
        if value != part:
            changes.append(Change(run, node, value, marks=tuple(_inline_marks(node, part, value))))
        new_start = new_end
    return changes


def _separate_edits(
    old: str, new: str, ranges: list[tuple[str, int, int]],
) -> list[tuple[int, int]]:
    """Split simultaneous replacements only at unique, unchanged separators.

    When the original phrases survive, let the normal projection follow
    them rather than treating a change in surrounding text as a fill.
    """
    if len(ranges) < 2 or any(
        kind == "point" or (a == b and kind != "CLICK_HERE") or (a != b and old[a:b] in new)
        for kind, a, b in ranges
    ):
        return []
    head = old[:ranges[0][1]]
    tail = old[ranges[-1][2]:]
    if not new.startswith(head) or not new.endswith(tail):
        return []
    start = len(head)
    parts = []
    for (kind, _, end), (_, following, _) in pairwise(ranges):
        gap = old[end:following]
        if not gap.strip() or old.find(gap) != old.rfind(gap):
            return []
        pos = new.find(gap)
        if pos < start or (pos == start and kind != "CLICK_HERE") or pos != new.rfind(gap):
            return []
        parts.append((start, pos))
        start = pos + len(gap)
    stop = len(new) - len(tail)
    if start > stop or (start == stop and ranges[-1][0] != "CLICK_HERE"):
        return []
    return [*parts, (start, stop)]


def _single_form(
    old: str, new: str, a: int, b: int, edit: tuple[int, int, int], notices: set[str],
) -> tuple[int, int]:
    """Prefer a fill between two stable labels, then a surviving value."""
    head, tail = old[:a], old[b:]
    if (len(new) >= len(head) + len(tail) and new.startswith(head) and new.endswith(tail)
            and (a == b or old[a:b] not in new or new == old)):
        # A leading space in the fill can also start the following label.
        return a, len(new) - len(tail)
    if new == old[a:b]:
        return 0, len(new)
    start, end, notice = _project(old, new, a, b, edit)
    if notice == "memo-range-replaced" or (a == b and edit[0] <= a <= edit[1]):
        # Whole-cell assignment can consume the label as well as the
        # placeholder. Keep any surviving label outside the field.
        left = len(head) if new.startswith(head) else 0
        right = len(new) - len(tail) if new.endswith(tail) else len(new)
        if tail and not new.endswith(tail) and head and new.startswith(head):
            # A changed suffix can still have a unique delimiter, as in
            # "Name: Kim (signature)" -> "Name: Lee (seal)".
            separator = re.match(r"[\W_]+", tail)
            if separator is not None and new.count(separator[0], left) == 1:
                right = new.index(separator[0], left)
            elif edit[1] < len(old):
                raise refuse_range()
            notices.add("ref-form-range-replaced")
        if left > right:
            raise refuse_range()
        return left, right
    return start, end


def _paragraph_changes(
    para: ET.Element, new: str, ids: set[str], opened: tuple[str, str] | None = None,
) -> tuple[list[Change], set[str], tuple[str, str] | None]:
    # A range can start in the previous paragraph or end in the next.
    # Virtual boundaries take part in projection but never create controls.
    continued = opened is not None
    slots: list[list[tuple[ET.Element, ET.Element]]] = [[]]
    controls: list[tuple[ET.Element, ET.Element]] = []
    ranges: list[tuple[str, int, int]] = []
    begin = 0
    size = 0
    pieces = []
    for run in para.findall(f"{_HP}run"):
        for node in run:
            if node.tag == f"{_HP}t":
                text = _text_element_content(node)
                slots[-1].append((run, node))
                pieces.append(text)
                size += len(text)
                continue
            # Section and column settings precede the first body text.
            if not size and not controls and (node.tag == f"{_HP}secPr" or
                    (node.tag == f"{_HP}ctrl" and len(node) == 1 and node[0].tag == f"{_HP}colPr")):
                continue
            if node.tag in (f"{_HP}equation", f"{_HP}pic") and not opened:
                # The object itself stays in its run, like a point anchor.
                ranges.append(("point", size, size))
                controls.append((run, node))
                slots.append([])
                continue
            if node.tag != f"{_HP}ctrl" or len(node) != 1:
                raise refuse_range()
            field = node[0]
            if field.tag in (f"{_HP}bookmark", f"{_HP}footNote", f"{_HP}endNote") and not opened:
                ranges.append(("point", size, size))
            elif field.tag == f"{_HP}fieldBegin" and field.get("type") in _FIELDS:
                key = field.get("id")
                if not key or opened is not None or key in ids:
                    raise refuse_range()
                opened = key, field.attrib["type"]
                begin = size
                ids.add(key)
            elif field.tag == f"{_HP}fieldEnd" and opened and field.get("beginIDRef") == opened[0]:
                ranges.append((opened[1], begin, size))
                opened = None
            else:
                raise refuse_range()
            controls.append((run, node))
            slots.append([])
    if opened:
        ranges.append((opened[1], begin, size))
    old = "".join(pieces)
    edit = _replacement(old, new)
    positions = [0]
    notices = set()
    separate = _separate_edits(old, new, ranges)
    for index, (kind, a, b) in enumerate(ranges):
        if kind == "point" and edit[0] < a < edit[1]:
            notices.add("ref-position-replaced")
        if separate:
            start, end = separate[index]
            notice = ""
        elif kind == "CLICK_HERE" and len(ranges) == 1 and not continued and not opened:
            start, end = _single_form(old, new, a, b, edit, notices)
            notice = ""
        elif kind == "CLICK_HERE" and a == b == edit[0] == edit[1]:
            start, end, notice = a, edit[2], ""
        else:
            start, end, notice = _project(old, new, a, b, edit)
        if kind != "MEMO" and notice:
            # Never turn surrounding text into a clickable target. A fill
            # may intentionally clear the contents of a form field.
            if kind == "CLICK_HERE" and notice == "memo-range-empty":
                notice = ""
            else:
                raise refuse_range()
        if start < positions[-1] or end > len(new):
            raise refuse_range()
        positions.append(start)
        if kind != "point":
            positions.append(end)
        if notice:
            notices.add(notice)
    if opened:
        positions.pop()
    if continued:
        positions.pop(1)
    positions.append(len(new))
    changes = []
    for i, nodes in enumerate(slots):
        value = new[positions[i]:positions[i + 1]]
        if not nodes and value:
            if not controls:
                raise refuse_range()
            run, ctrl = controls[i - 1] if i else controls[0]
            changes.append(Change(run, ctrl, value, 1 if i else -1))
        # Preserve runs and inline marks byte-for-byte in unchanged slots.
        if nodes:
            changes.extend(_styled_changes(nodes, value))
    if changes and any(c.tag in _TRACKING for c in para.iterfind(f"{_HP}run/{_HP}t/*")):
        _protect_tracking([node for slot in slots for _, node in slot], changes)
    return changes, notices, opened


def plan_cell_edit(
    sublist: ET.Element, value: str, *, split: bool = False, shrink: bool = False,
) -> list[Change] | None:
    """Validate all paragraphs before mutating any of them."""
    paragraphs = sublist.findall(f"{_HP}p")
    values = value.split("\n") if split or len(paragraphs) > 1 else [value]
    return _plan(paragraphs, values, shrink)


def _story_fields(parent: Any) -> Iterator[tuple[Any, Any]]:
    """Yield direct paragraph fields, never fields in a cell, note or text box."""
    if not hasattr(parent, "getparent"):
        for para in parent.iterfind(f"{_HP}p"):
            for field in para.iterfind(f"{_HP}run/{_HP}ctrl/*"):
                yield para, field
        return

    # lxml filters tags in native code. Do not allocate a Python wrapper
    # and run an ElementPath query for every paragraph in a large section.
    for field in parent.iter(f"{_HP}fieldBegin", f"{_HP}fieldEnd"):
        ctrl = field.getparent()
        if ctrl.tag != f"{_HP}ctrl":
            continue
        run = ctrl.getparent()
        if run is None or run.tag != f"{_HP}run":
            continue
        para = run.getparent()
        if para is not None and para.tag == f"{_HP}p" and para.getparent() is parent:
            yield para, field


def _spans(parent: Any) -> Iterator[tuple[int, int, str, Any]]:
    """Only a pair spanning two paragraphs needs paragraph numbers."""
    if next(parent.iter(f"{_HP}fieldEnd"), None) is None:
        return
    opened: dict[str, tuple[Any, str]] = {}
    positions = None
    for para, field in _story_fields(parent):
        if field.tag == f"{_HP}fieldBegin" and field.get("id"):
            opened[field.attrib["id"]] = para, field.get("type", "")
        elif field.tag == f"{_HP}fieldEnd":
            pair = opened.pop(field.get("beginIDRef", ""), None)
            if pair and pair[0] is not para:
                if positions is None:
                    positions = {p: i for i, p in enumerate(parent.iterfind(f"{_HP}p"))}
                yield positions[pair[0]], positions[para], pair[1], field


def ends_to_remove(parent: Any, taken: set[int]) -> list[Any]:
    """Plan cleanup before any paragraph disappears. A deleted form start takes its
    end too. Never discard the memo body while part of its selection survives."""
    spans = list(_spans(parent))
    if not spans:
        return []
    selected = {i for i, p in enumerate(parent.iterfind(f"{_HP}p")) if id(p) in taken}
    ends = []
    for start, end, kind, mark in spans:
        if (start in selected) == (end in selected):
            continue
        if end in selected or kind == "MEMO":
            raise refuse_range()
        ends.append(mark)
    return ends


def check_move(parent: Any, position: int, destination: Any, gap: int) -> None:
    """The moved paragraph must stay on the same side of each field boundary.
    Positions and insertion gaps are both measured before the move."""
    for holder in (parent,) if parent is destination else (parent, destination):
        for start, end, kind, _ in _spans(holder):
            if kind not in {"MEMO", "CLICK_HERE", "HYPERLINK", "CROSSREF", "BOOKMARK"}:
                continue
            if holder is parent and position in (start, end):
                raise refuse_range()
            inside = holder is parent and start < position < end
            entering = holder is destination and start < gap <= end
            if inside != entering:
                raise refuse_range()


def field_pairs(parent: Any, affected: list[Any]) -> dict[str, str]:
    """Match direct fields only. A memo's own story is a different coordinate space."""
    path = f"{_HP}run/{_HP}ctrl/*"
    begin, end = f"{_HP}fieldBegin", f"{_HP}fieldEnd"
    keys = {node.get("id" if node.tag == begin else "beginIDRef")
            for para in affected for node in para.iterfind(path) if node.tag in (begin, end)}
    if not keys:
        return {}
    kinds: dict[str, str] = {}
    active: set[str] = set()
    for para in parent.iterfind(f"{_HP}p"):
        for field in para.iterfind(path):
            if field.tag not in (begin, end):
                continue
            key = field.get("id" if field.tag == begin else "beginIDRef")
            if key not in keys:
                continue
            if not key:
                raise refuse_range()
            if field.tag == begin:
                if key in kinds:
                    raise refuse_range()
                kinds[key] = field.get("type", "")
                active.add(key)
            elif key in active:
                active.remove(key)
            else:
                raise refuse_range()
        if any(kinds[key] != "MEMO" for key in active):
            raise refuse_range()
    if active:
        raise refuse_range()
    return kinds


def plan_paragraph_edit(para: ET.Element, value: str) -> list[Change] | None:
    value = sanitize_keeping_tabs(value)
    # After a split the end can be the only control in this paragraph. Find
    # its partner in the same story before deciding that the text is plain.
    path = f"{_HP}run/{_HP}ctrl/"
    starts = {n.get("id") for n in para.iterfind(path + f"{_HP}fieldBegin")}
    ends = {n.get("beginIDRef") for n in para.iterfind(path + f"{_HP}fieldEnd")}
    if starts == ends:
        return _plan([para], [value], False)
    parent = getattr(para, "getparent", lambda: None)()
    if parent is None or len(ends - starts) > 1 or len(starts - ends) > 1:
        raise refuse_range()
    kinds = field_pairs(parent, [para])
    incoming = next(iter(ends - starts), None)
    outgoing = next(iter(starts - ends), None)
    opened = (incoming, kinds[incoming]) if incoming else None
    changes, notices, result = _paragraph_changes(para, value, set(), opened)
    if result != ((outgoing, kinds[outgoing]) if outgoing else None):
        raise refuse_range()
    _warn(notices)
    return changes


def _plan(paragraphs: list[ET.Element], values: list[str], shrink: bool) -> list[Change] | None:
    kinds = {kind for p in paragraphs for kind in _references(p)}
    if not kinds:
        return None
    if kinds == {"highlight"}:
        # A plain multi-line fill clears unused paragraphs and keeps excess
        # lines in the last one. Highlight marks stay with their own runs.
        if len(values) < len(paragraphs):
            values = values + [""] * (len(paragraphs) - len(values))
        elif len(values) > len(paragraphs):
            last = len(paragraphs) - 1
            values = [*values[:last], "\n".join(values[last:])]
    changes: list[Change] = []
    notices: set[str] = set()
    ids: set[str] = set()
    opened = None
    try:
        if len(paragraphs) != len(values):
            raise refuse_range()
        for para, line in zip(paragraphs, values, strict=True):
            edits, alerts, opened = _paragraph_changes(para, line, ids, opened)
            changes.extend(edits)
            notices.update(alerts)
        if opened or (changes and shrink and kinds != {"highlight"}):
            raise refuse_range()
    except HwpxValueError as exc:
        if kinds == {"MEMO"} and exc.code == "ref-text-range-unsupported":
            raise refuse_range(memo=True) from exc
        raise
    _warn(notices)
    return changes


_NOTICE_TEXT = {
    "memo-range-empty": "The selected text was deleted. The memo remains at the deletion point.",
    "memo-range-replaced": "The memo now covers the replacement. Its original wording and context were removed.",
    "ref-form-range-replaced": "The form value and its surrounding text changed. Check the field boundary.",
    "ref-position-replaced": "The anchor now follows the replacement.",
}


def _warn(notices: set[str]) -> None:
    for notice in sorted(notices):
        warnings.warn(f"{notice} {_NOTICE_TEXT[notice]}", UserWarning, stacklevel=4)


def apply_changes(changes: list[Change], *, preserve_format: bool) -> None:
    for change in changes:
        node = change.node
        if change.side:
            node = change.run.makeelement(f"{_HP}t", {})
            index = list(change.run).index(change.node)
            change.run.insert(index + int(change.side > 0), node)
        if change.marks:
            for child in list(node):
                node.remove(child)
            node.text = change.value[:change.marks[0][0]]
            for i, (offset, mark) in enumerate(change.marks):
                end = change.marks[i + 1][0] if i + 1 < len(change.marks) else len(change.value)
                mark.tail = change.value[offset:end]
                node.append(mark)
            text_marks_as_elements(node)
        else:
            set_text_with_tabs(node, change.value)
        if not preserve_format and change.value:
            change.run.set("charPrIDRef", "0")
