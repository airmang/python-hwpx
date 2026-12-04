# SPDX-License-Identifier: Apache-2.0
"""The table map: every table of a document in document order, with its cells' text.

Finding a cell by the label next to it (``find_cell_by_label``, ``form_slots``,
``fill_by_path``) guesses what a form means and moved to python-hwpx-automation in
7.0 (``hwpx_automation.forms``). The map stays: it reports what the file holds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypedDict

from ..oxml import HwpxOxmlParagraph, HwpxOxmlTable
from ..oxml._document_primitives import _text_element_content

if TYPE_CHECKING:
    from ..document import HwpxDocument

__all__ = [
    "TableMapEntry",
    "TableMapParent",
    "TableMapResult",
    "get_table_map",
]

_HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
_HP = f"{{{_HP_NS}}}"
_WHITESPACE_RE = re.compile(r"\s+")


class TableMapParent(TypedDict):
    """The cell a nested table sits in: the parent table's map index, the cell's address, and the cell paragraph."""

    table_index: int
    row: int
    col: int
    cell_paragraph_index: int


class TableMapEntry(TypedDict):
    """Compact metadata describing a table in document order.

    ``paragraph_index`` and ``location`` name the body paragraph the table hangs from; a table inside a
    cell reports its outermost table's paragraph there, and the cell it sits in is ``parent`` (``None`` for a
    table placed in the body). ``caption`` is the table's own caption (``hp:caption``, ``table.caption``), or
    ``None``. ``caption_text`` is not the caption: it is the text before the table in the same paragraph.
    """

    table_index: int
    paragraph_index: int
    location: dict[str, object]
    parent: TableMapParent | None
    rows: int
    cols: int
    caption: str | None
    caption_text: str
    preceding_paragraph_text: str
    header_text: str
    first_row_preview: list[str]
    cells: list[dict[str, object]]
    is_empty: bool


class TableMapResult(TypedDict):
    """Collection of table metadata entries."""

    tables: list[TableMapEntry]


@dataclass(frozen=True, slots=True)
class _AnchoredTable:
    table: HwpxOxmlTable
    paragraph_index: int
    parent: TableMapParent | None
    caption_text: str
    preceding_paragraph_text: str
    header_text: str


@dataclass(frozen=True, slots=True)
class _IndexedTable:
    table_index: int
    table: HwpxOxmlTable
    paragraph_index: int
    parent: TableMapParent | None
    caption_text: str
    preceding_paragraph_text: str
    header_text: str


def _collapse_whitespace(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", value).strip()


def _direct_paragraph_text(paragraph: HwpxOxmlParagraph) -> str:
    parts: list[str] = []
    for run in paragraph.element.findall(f"{_HP}run"):
        for child in run:
            if child.tag == f"{_HP}t":
                parts.append(_text_element_content(child))
    return _collapse_whitespace("".join(parts))


def _collect_tables_from_table(
    table: HwpxOxmlTable,
    *,
    table_index: int,
    anchor_paragraph_index: int,
    inherited_header_text: str,
    sink: list[_AnchoredTable],
) -> str:
    last_header_text = inherited_header_text
    for row in table.rows:
        for cell in row.cells:
            cell_row, cell_col = cell.address
            for cell_paragraph_index, paragraph in enumerate(cell.paragraphs):
                last_header_text = _collect_tables_from_paragraph(
                    paragraph,
                    anchor_paragraph_index=anchor_paragraph_index,
                    inherited_header_text=last_header_text,
                    sink=sink,
                    parent={
                        "table_index": table_index,
                        "row": cell_row,
                        "col": cell_col,
                        "cell_paragraph_index": cell_paragraph_index,
                    },
                )
    return last_header_text


def _collect_tables_from_paragraph(
    paragraph: HwpxOxmlParagraph,
    *,
    anchor_paragraph_index: int,
    inherited_header_text: str,
    sink: list[_AnchoredTable],
    parent: TableMapParent | None = None,
) -> str:
    paragraph_text_parts: list[str] = []
    last_header_text = inherited_header_text

    for run in paragraph.element.findall(f"{_HP}run"):
        for child in run:
            if child.tag == f"{_HP}t":
                if child.text:
                    paragraph_text_parts.append(child.text)
                continue
            if child.tag != f"{_HP}tbl":
                continue

            paragraph_prefix_text = _collapse_whitespace("".join(paragraph_text_parts))
            header_text = paragraph_prefix_text or last_header_text
            table = HwpxOxmlTable(child, paragraph)
            table_index = len(sink)  # map order: a table comes before the tables in its cells
            sink.append(
                _AnchoredTable(
                    table=table,
                    paragraph_index=anchor_paragraph_index,
                    parent=parent,
                    caption_text=paragraph_prefix_text,
                    preceding_paragraph_text=last_header_text,
                    header_text=header_text,
                )
            )
            last_header_text = _collect_tables_from_table(
                table,
                table_index=table_index,
                anchor_paragraph_index=anchor_paragraph_index,
                inherited_header_text=header_text,
                sink=sink,
            )

    paragraph_text = _collapse_whitespace("".join(paragraph_text_parts))
    return paragraph_text or last_header_text


def _collect_document_tables(document: HwpxDocument) -> list[_IndexedTable]:
    anchored_tables: list[_AnchoredTable] = []
    last_top_level_text = ""

    for paragraph_index, paragraph in enumerate(document.paragraphs):
        _collect_tables_from_paragraph(
            paragraph,
            anchor_paragraph_index=paragraph_index,
            inherited_header_text=last_top_level_text,
            sink=anchored_tables,
        )
        paragraph_text = _direct_paragraph_text(paragraph)
        if paragraph_text:
            last_top_level_text = paragraph_text

    return [
        _IndexedTable(
            table_index=table_index,
            table=item.table,
            paragraph_index=item.paragraph_index,
            parent=item.parent,
            caption_text=item.caption_text,
            preceding_paragraph_text=item.preceding_paragraph_text,
            header_text=item.header_text,
        )
        for table_index, item in enumerate(anchored_tables)
    ]


def _text_of_cell(cell: object) -> str:
    paragraphs = list(getattr(cell, "paragraphs", []) or [])
    if paragraphs:
        return "\n".join(paragraph.text or "" for paragraph in paragraphs)
    return cell.text  # type: ignore[attr-defined]


def _cell_text(table: HwpxOxmlTable, row_index: int, col_index: int) -> str:
    return _text_of_cell(table.cell(row_index, col_index))


def _grid_cells(table: HwpxOxmlTable) -> list[tuple[int, int, object]]:
    """Every logical position with its cell, row by row, from one pass over the grid.

    A grid with a position no cell covers is read coordinate by coordinate instead, so the
    error names that position as ``table.cell`` does.
    """

    try:
        return [(position.row, position.column, position.cell) for position in table.iter_grid()]
    except IndexError:
        return [
            (row_index, col_index, table.cell(row_index, col_index))
            for row_index in range(table.row_count)
            for col_index in range(table.column_count)
        ]


def _table_is_empty(table: HwpxOxmlTable) -> bool:
    for _, _, cell in _grid_cells(table):
        if _text_of_cell(cell).strip():
            return False
    return True


def _first_row_preview(table: HwpxOxmlTable) -> list[str]:
    if table.row_count == 0:
        return []
    return [_cell_text(table, 0, col_index) for col_index in range(table.column_count)]


def _body_paragraph_location(paragraph_index: int) -> dict[str, object]:
    return {"kind": "body_paragraph", "paragraph_index": paragraph_index}


def _table_cell_paragraph_location(
    table_index: int,
    row_index: int,
    col_index: int,
    cell_paragraph_index: int,
) -> dict[str, object]:
    return {
        "kind": "table_cell_paragraph",
        "table_index": table_index,
        "row": row_index,
        "col": col_index,
        "cell_paragraph_index": cell_paragraph_index,
    }


def _merges(table: HwpxOxmlTable) -> dict[tuple[int, int], tuple[tuple[int, int], tuple[int, int]]]:
    """Each logical position's ``(anchor, span)``: the cell covering it starts at *anchor* and spans *span*."""

    try:
        return {(position.row, position.column): (position.anchor, position.span) for position in table.iter_grid()}
    except IndexError:
        return {}


def _table_cells(table_ref: _IndexedTable) -> list[dict[str, object]]:
    cells: list[dict[str, object]] = []
    merges = _merges(table_ref.table)
    for row_index, col_index, cell in _grid_cells(table_ref.table):
        paragraphs = list(getattr(cell, "paragraphs", []) or [])
        paragraph_payloads: list[dict[str, object]] = []
        for cell_paragraph_index, paragraph in enumerate(paragraphs):
            paragraph_payloads.append(
                {
                    "cell_paragraph_index": cell_paragraph_index,
                    "text": paragraph.text or "",
                    "location": _table_cell_paragraph_location(
                        table_ref.table_index,
                        row_index,
                        col_index,
                        cell_paragraph_index,
                    ),
                }
            )
        cells.append(
            {
                "row": row_index,
                "col": col_index,
                "text": "\n".join(paragraph.text or "" for paragraph in paragraphs) if paragraphs else cell.text,  # type: ignore[attr-defined]
                "paragraphs": paragraph_payloads,
                "location": {
                    "kind": "table_cell",
                    "table_index": table_ref.table_index,
                    "row": row_index,
                    "col": col_index,
                },
                # which cell covers this position (#830): a merged cell's text is repeated at every position
                # it covers, and only the one at its anchor (is_anchor) is the cell itself
                **_merge_keys(merges, row_index, col_index, cell),
            }
        )
    return cells


def _merge_keys(
    merges: dict[tuple[int, int], tuple[tuple[int, int], tuple[int, int]]], row: int, col: int, cell: object
) -> dict[str, object]:
    anchor, span = merges.get((row, col)) or (
        getattr(cell, "address", (row, col)), getattr(cell, "span", (1, 1))
    )
    return {
        "row_span": span[0],
        "col_span": span[1],
        "anchor_row": anchor[0],
        "anchor_col": anchor[1],
        "is_anchor": (row, col) == tuple(anchor),
    }


def _caption_of(table: HwpxOxmlTable) -> str | None:
    caption = table.caption
    return caption.text if caption is not None else None


def get_table_map(document: HwpxDocument) -> TableMapResult:
    """Return compact metadata for every table in document order."""

    tables: list[TableMapEntry] = []
    for table_ref in _collect_document_tables(document):
        tables.append(
            {
                "table_index": table_ref.table_index,
                "paragraph_index": table_ref.paragraph_index,
                "location": _body_paragraph_location(table_ref.paragraph_index),
                "parent": dict(table_ref.parent) if table_ref.parent is not None else None,  # type: ignore[typeddict-item]
                "rows": table_ref.table.row_count,
                "cols": table_ref.table.column_count,
                "caption": _caption_of(table_ref.table),
                "caption_text": table_ref.caption_text,
                "preceding_paragraph_text": table_ref.preceding_paragraph_text,
                "header_text": table_ref.header_text,
                "first_row_preview": _first_row_preview(table_ref.table),
                "cells": _table_cells(table_ref),
                "is_empty": _table_is_empty(table_ref.table),
            }
        )
    return {"tables": tables}


def __getattr__(name: str) -> object:
    """이름표로 칸 찾기(7.0에서 ``hwpx_automation.forms``로 옮김)의 이름이면 새 자리를 알려 준다."""

    from .._moved_modules import moved_name_error

    moved = moved_name_error(__name__, name)
    if moved is not None:
        raise moved
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
