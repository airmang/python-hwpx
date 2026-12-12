# SPDX-License-Identifier: Apache-2.0
"""Change paragraph boundaries without copying, renumbering or flattening runs."""
from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING, Any

from ..errors import HwpxValueError
from ._document_primitives import _HP, _TEXT_INLINE_ATOMS, _clear_paragraph_layout_cache
from ._paragraph_text_edit import is_section_setting, paragraph_container
from ._reference_text import _references, field_pairs, refuse_range
from .formatting import _check_offset, _split_text_element, _unit_length

if TYPE_CHECKING:
    from .paragraph import HwpxOxmlParagraph
    from .table import HwpxOxmlTableCell


_ATOMS = {f"{_HP}{name}" for name in _TEXT_INLINE_ATOMS}


def _check_paragraph(para: Any, *, joining: bool = False) -> None:
    if joining and any(para.get(flag) in ("1", "true") for flag in ("pageBreak", "columnBreak")):
        raise HwpxValueError("The next paragraph starts a new page or column.",
                             code="paragraph-merge-break", suggestion="Remove the explicit break first.")
    for run in para:
        if run.tag in (f"{_HP}linesegarray", f"{_HP}lineSegArray"):
            continue
        if run.tag != f"{_HP}run":
            raise refuse_range()
        for node in run:
            if is_section_setting(node):
                if joining:
                    raise refuse_range()
            elif node.tag == f"{_HP}t":
                if any(child.tag not in _ATOMS for child in node):
                    raise refuse_range()  # change marks and highlights require their own paired edit
            elif node.tag == f"{_HP}ctrl" and len(node) == 1 and node[0].tag in (
                f"{_HP}fieldBegin", f"{_HP}fieldEnd", f"{_HP}bookmark", f"{_HP}footNote", f"{_HP}endNote",
            ):
                continue
            elif not _unit_length(node):
                raise refuse_range()


def _cut(element: Any, offset: int, kinds: dict[str, str]) -> tuple[Any, Any, int] | None:
    """First node of the suffix and the cut inside it. Ends close on the left,
    beginnings and point marks travel with the following character. An empty
    pair stays together, even if the two controls belong to different runs."""
    position = 0
    starts: dict[str, int] = {}
    first = None
    for run in element.iterfind(f"{_HP}run"):
        for node in run:
            length = _unit_length(node)
            if node.tag == f"{_HP}t" and not length:
                continue  # an empty text slot cannot decide the side of a closing control
            left = position + length <= offset if length else position < offset
            if is_section_setting(node):
                left = True
            elif node.tag == f"{_HP}ctrl" and len(node) == 1:
                field = node[0]
                if field.tag == f"{_HP}fieldBegin":
                    starts[field.attrib["id"]] = position
                elif field.tag == f"{_HP}fieldEnd":
                    key = field.attrib["beginIDRef"]
                    start = starts.get(key, -1)
                    if start < offset < position and kinds[key] != "MEMO":
                        from .text_ranges import _splits_field

                        raise _splits_field(key, 0, offset)
                    left = position <= offset and start < offset
            if not left and first is None:
                first = run, node, max(0, offset - position)
            elif left and first is not None:
                raise refuse_range()  # cannot change control order to resolve a tie
            position += length
    return first


def _move_suffix(element: Any, right: Any, cut: tuple[Any, Any, int]) -> None:
    run, node, inner = cut
    runs = element.findall(f"{_HP}run")
    children = list(run)
    index = children.index(node)
    start = runs.index(run)
    if inner or index:
        new_run = run.makeelement(run.tag, dict(run.attrib))
        if inner:
            new_run.append(_split_text_element(node, inner))
            index += 1
        for child in children[index:]:
            run.remove(child)
            new_run.append(child)
        right.append(new_run)
        start += 1
    for moved in runs[start:]:
        element.remove(moved)
        right.append(moved)


def split_at(paragraph: HwpxOxmlParagraph, offset: int) -> HwpxOxmlParagraph:
    element = paragraph.element
    _check_offset("offset", offset, 0, len(paragraph.text))
    _check_paragraph(element)
    parent = paragraph_container(element, paragraph.section.element)
    cut = _cut(element, offset, field_pairs(parent, [element]))
    right = paragraph.insert_after("")
    if cut is not None:
        blank = right.element.find(f"{_HP}run")
        right.element.remove(blank)
        _move_suffix(element, right.element, cut)
        if element.find(f"{_HP}run") is None:
            element.append(blank)
    _clear_paragraph_layout_cache(element)
    return right


def merge_with_next(paragraph: HwpxOxmlParagraph) -> HwpxOxmlParagraph:
    element = paragraph.element
    parent = paragraph_container(element, paragraph.section.element)
    index = list(parent).index(element) + 1
    if index >= len(parent) or parent[index].tag != f"{_HP}p":
        raise HwpxValueError("There is no next paragraph in this container.",
                             code="paragraph-merge-last", suggestion="Choose a paragraph with a following sibling.")
    following = parent[index]
    _check_paragraph(element)
    _check_paragraph(following, joining=True)
    field_pairs(parent, [element, following])
    _clear_paragraph_layout_cache(element)
    for run in following.findall(f"{_HP}run"):
        following.remove(run)
        element.append(run)
    parent.remove(following)
    paragraph.section.mark_dirty()
    return paragraph


def change_cell_breaks(cell: HwpxOxmlTableCell, value: str) -> bool:
    """Only reflow unchanged characters. Keep paragraph boundaries common to
    both versions so their paragraph formats and ids remain in place."""
    lines = value.split("\n")
    paragraphs = cell.paragraphs
    if not any(_references(p.element) for p in paragraphs):
        return False
    old = [p.text for p in paragraphs]
    if old == lines or "".join(lines) != "".join(old):
        return False
    current = paragraphs[0]
    remaining = deque(paragraphs[1:])
    for line in lines[:-1]:
        while len(current.text) < len(line):
            current.merge_with_next()
            remaining.popleft()
        if len(current.text) == len(line) and remaining:
            current = remaining.popleft()
        else:
            current = current.split_at(len(line))
    for _ in remaining:
        current.merge_with_next()
    return True
