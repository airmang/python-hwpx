# SPDX-License-Identifier: Apache-2.0
"""Plan a cell fill around MEMO controls without moving or rewriting the controls."""

from __future__ import annotations

import warnings
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from ..errors import HwpxValueError
from ._document_primitives import _HP, _text_element_content
from ._paragraph_text_edit import set_text_with_tabs


def refuse_range() -> HwpxValueError:
    return HwpxValueError(
        "Cannot map the cell's memo ranges unambiguously",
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
    at = new.find(selected)
    if at >= 0 and left <= a and b <= right:
        if (new.find(selected, at + 1) >= 0 or old.find(selected) != a
                or old.find(selected, a + 1) >= 0):
            raise refuse_range()
        return at, at + len(selected), ""
    start, end = min(a, left), max(stop, b + delta)
    if start == end:
        return start, end, "memo-range-empty"
    # If the edit also consumed surrounding context, the replacement is a
    # fallback target. It is not proof that the old words survived.
    return start, end, "memo-range-replaced" if left < a or right > b else ""


def _paragraph_changes(para: ET.Element, new: str) -> tuple[list[Change], set[str]]:
    slots: list[list[tuple[ET.Element, ET.Element]]] = [[]]
    controls: list[tuple[ET.Element, ET.Element]] = []
    bounds = []
    opened = None
    ids: set[str] = set()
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
            if node.tag != f"{_HP}ctrl" or len(node) != 1:
                raise refuse_range()
            field = node[0]
            if field.tag == f"{_HP}fieldBegin" and field.get("type") == "MEMO":
                key = field.get("id")
                if not key or opened is not None or key in ids:
                    raise refuse_range()
                opened = key
                ids.add(key)
            elif field.tag == f"{_HP}fieldEnd" and opened and field.get("beginIDRef") == opened:
                opened = None
            else:
                raise refuse_range()
            controls.append((run, node))
            bounds.append(size)
            slots.append([])
    if opened or not controls:
        raise refuse_range()
    old = "".join(pieces)
    edit = _replacement(old, new)
    positions = [0]
    notices = set()
    for i in range(0, len(bounds), 2):
        start, end, notice = _project(old, new, bounds[i], bounds[i + 1], edit)
        if start < positions[-1] or end > len(new):
            raise refuse_range()
        positions.extend((start, end))
        if notice:
            notices.add(notice)
    positions.append(len(new))
    changes = []
    for i, nodes in enumerate(slots):
        value = new[positions[i]:positions[i + 1]]
        if not nodes and value:
            run, ctrl = controls[i - 1] if i else controls[0]
            changes.append(Change(run, ctrl, value, 1 if i else -1))
        # Preserve runs and inline marks byte-for-byte in unchanged slots.
        if nodes and "".join(_text_element_content(n) for _, n in nodes) != value:
            for j, (run, node) in enumerate(nodes):
                changes.append(Change(run, node, value if not j else ""))
    return changes, notices


def plan_memo_edit(
    sublist: ET.Element, value: str, *, split: bool = False, shrink: bool = False,
) -> list[Change] | None:
    """Only direct cell paragraphs participate. Validate before any mutation."""
    if sublist.find(f"{_HP}p/{_HP}run/{_HP}ctrl/{_HP}fieldBegin[@type='MEMO']") is None:
        return None
    paragraphs = sublist.findall(f"{_HP}p")
    if len(paragraphs) != 1 or (split and "\n" in value):
        raise refuse_range()
    changes, notices = _paragraph_changes(paragraphs[0], value)
    if changes and shrink:
        # Remapping every run in a byte splice would also shrink the memo body.
        raise refuse_range()
    _warn(notices)
    return changes


def plan_paragraph_edit(para: ET.Element, value: str) -> list[Change] | None:
    if para.find(f"{_HP}run/{_HP}ctrl/{_HP}fieldBegin[@type='MEMO']") is None:
        return None
    changes, notices = _paragraph_changes(para, value)
    _warn(notices)
    return changes


def _warn(notices: set[str]) -> None:
    for notice in sorted(notices):
        detail = ("The selected text was deleted. The memo remains at the deletion point."
                  if notice == "memo-range-empty" else
                  "The memo now covers the replacement. Its original wording and context were removed.")
        warnings.warn(f"{notice} {detail}", UserWarning, stacklevel=4)


def apply_memo_edit(changes: list[Change], *, preserve_format: bool) -> None:
    for change in changes:
        node = change.node
        if change.side:
            node = change.run.makeelement(f"{_HP}t", {})
            index = list(change.run).index(change.node)
            change.run.insert(index + int(change.side > 0), node)
        set_text_with_tabs(node, change.value)
        if not preserve_format and change.value:
            change.run.set("charPrIDRef", "0")
