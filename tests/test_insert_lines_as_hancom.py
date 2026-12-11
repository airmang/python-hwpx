"""A row or column insertion draws the line next to the new cells as Hangul does (#980).

``tests/fixtures/hancom_saved/table_insert_lines.txt`` holds the cell lines Hangul 2024 stored after
its own row and column insertion into the tables built here. Hangul's rule:

- Inside the table a new cell takes the border fill of the cell it was inserted next to, with the line
  on the side facing that cell drawn as the line of its opposite side: a row below a row whose top line
  is the double line under the heading gets that row's thin bottom line as its top line.
- Past the table's edge the outermost new cell keeps the border fill as it is, and the cells that were at
  the edge (and the new ones between) get the line at the old edge drawn as the line of their opposite
  side.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.table_patch import apply_table_ops

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
MEASURED = Path(__file__).parent / "fixtures" / "hancom_saved" / "table_insert_lines.txt"

# name, base table, the cell the caret was in (row, col), side, count
SCENARIOS = [
    line.split()
    for line in """
    A1 A 1 1 below 1
    A2 A 1 1 above 1
    A3 A 1 1 right 1
    A4 A 1 1 left 1
    A5 A 1 1 below 2
    A6 A 1 1 right 2
    A7 A 2 1 below 1
    A8 A 0 1 above 1
    A9 A 1 0 left 1
    A10 A 1 2 right 1
    A11 A 1 1 above 2
    A12 A 1 1 left 2
    A13 A 2 1 below 2
    A14 A 0 1 above 2
    A15 A 1 2 right 2
    A16 A 1 0 left 2
    B1 B 1 1 below 1
    B2 B 1 1 below 3
    B3 B 1 1 above 1
    B4 B 0 1 below 1
    B5 B 0 1 above 1
    B6 B 3 1 below 1
    B7 B 3 1 above 1
    B8 B 1 0 left 1
    B9 B 1 0 right 1
    B10 B 1 2 right 1
    B11 B 1 2 left 1
    B12 B 2 1 below 1
    C1 C 1 1 below 1
    C2 C 2 1 below 1
    C3 C 1 1 above 1
    C4 C 2 1 above 1
    C5 C 2 0 below 1
    C6 C 1 0 above 1
    D1 D 3 1 below 1
    D2 D 2 1 below 1
    D3 D 3 0 below 1
    D4 D 3 1 below 2
    E1 E 0 1 above 1
    E2 E 1 1 above 1
    """.strip().splitlines()
]
_WIDTHS = [0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6]


def _set_sides(document: HwpxDocument, cell, sides: dict) -> None:
    cell.border_fill_id_ref = document.styles.ensure_border_fill(
        base_border_fill_id_ref=cell.border_fill_id_ref, sides=sides
    )


def _coded() -> HwpxDocument:
    """3x3, every side of every cell different: the line type names the side, the width the cell."""
    document = HwpxDocument.new()
    table = document.add_table(3, 3)
    for row in range(3):
        for col in range(3):
            table.cell(row, col).text = f"r{row}c{col}"
            width = _WIDTHS[row * 3 + col]
            _set_sides(document, table.cell(row, col), {
                "top": {"type": "DOUBLE_SLIM", "width_mm": width}, "bottom": {"type": "SOLID", "width_mm": width},
                "left": {"type": "DASH", "width_mm": width}, "right": {"type": "DOT", "width_mm": width},
            })
    return document


def _form(merge: str | None = None) -> HwpxDocument:
    """4x3 form: a thick outline, a double line under the heading row, thin lines inside."""
    document = HwpxDocument.new()
    table = document.add_table(4, 3)
    thin = {"type": "SOLID", "width_mm": 0.12}
    thick = {"type": "SOLID", "width_mm": 0.4}
    double = {"type": "DOUBLE_SLIM", "width_mm": 0.5}
    for row in range(4):
        for col in range(3):
            table.cell(row, col).text = f"r{row}c{col}"
            _set_sides(document, table.cell(row, col), {
                "top": thick if row == 0 else double if row == 1 else thin,
                "bottom": thick if row == 3 else double if row == 0 else thin,
                "left": thick if col == 0 else thin,
                "right": thick if col == 2 else thin,
            })
    if merge:
        table.merge_cells(merge)
    return document


_BASES = {
    "A": _coded,
    "B": _form,
    "C": lambda: _form("A2:A3"),
    "D": lambda: _form("A3:A4"),
    "E": lambda: _form("A1:A2"),
}


def _lines(data: bytes) -> list[str]:
    """The table's rows as ``table_insert_lines.txt`` writes them."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        header = etree.fromstring(archive.read("Contents/header.xml"))
        section = etree.fromstring(archive.read("Contents/section0.xml"))
    fills = {}
    for fill in header.iter(HH + "borderFill"):
        sides = {}
        for side in ("left", "right", "top", "bottom"):
            line = fill.find(HH + side + "Border")
            sides[side[0]] = "-" if line is None else line.get("type")[:6] + line.get("width").replace(" mm", "")
        fills[fill.get("id")] = sides
    rows = []
    for tr in next(section.iter(HP + "tbl")).findall(HP + "tr"):
        cells = []
        for tc in tr.findall(HP + "tc"):
            address, span, sides = tc.find(HP + "cellAddr"), tc.find(HP + "cellSpan"), fills[tc.get("borderFillIDRef")]
            text = "".join(t.text or "" for t in tc.iter(HP + "t"))
            cells.append(
                f"[{address.get('rowAddr')},{address.get('colAddr')} s{span.get('rowSpan')}x{span.get('colSpan')} "
                f"'{text}' T:{sides['t']} B:{sides['b']} L:{sides['l']} R:{sides['r']}]"
            )
        rows.append(" ".join(cells))
    return rows


def _measured() -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    name = ""
    for line in MEASURED.read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            name = line[3:].removesuffix(".hwpx")
            sections[name] = []
        elif line.strip():
            sections[name].append(line.strip())
    return sections


@pytest.mark.parametrize("base", sorted(_BASES))
def test_the_tables_are_the_ones_hangul_was_given(base: str) -> None:
    assert _lines(_BASES[base]().to_bytes()) == _measured()[f"{base}_base"]


@pytest.mark.parametrize("name,base,row,col,side,count", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_table_method_draws_the_lines_hangul_draws(name, base, row, col, side, count) -> None:
    document = _BASES[base]()
    table = document.tables[0]
    if side in ("above", "below"):
        table.insert_rows(int(row), int(count), side=side)
    else:
        table.insert_columns(int(col), int(count), side=side)
    assert _lines(document.to_bytes()) == _measured()[name]


@pytest.mark.parametrize("name,base,row,col,side,count", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_apply_table_ops_draws_the_lines_hangul_draws(name, base, row, col, side, count) -> None:
    op = (
        {"op": "insert_row_by_clone", "ref_row": int(row)}
        if side in ("above", "below")
        else {"op": "insert_column_by_clone", "ref_col": int(col)}
    )
    source = _BASES[base]().to_bytes()
    result = apply_table_ops(source, [{**op, "table_index": 0, "count": int(count), "side": side, "blank": True}])
    assert result.ok, result.skipped
    assert _lines(result.data) == _measured()[name]


def _tops(table, row: int) -> list[str]:
    return [cell.border_fill.top.type for cell in table.rows[row].cells]


def _double_topped_row() -> tuple[HwpxDocument, object]:
    """The table of #980: 3 rows, the middle one with a double top line."""
    document = HwpxDocument.new()
    table = document.add_table(3, 2)
    for col in range(2):
        _set_sides(document, table.cell(1, col), {"top": {"type": "DOUBLE_SLIM", "width_mm": 0.5}})
    return document, table


@pytest.mark.parametrize("copy_content", [False, True])
def test_rows_below_a_double_topped_row_do_not_repeat_the_double_line(copy_content: bool) -> None:
    document, table = _double_topped_row()
    table.cell(1, 0).text = "가"
    table.insert_rows(1, 3, copy_content=copy_content)
    assert _tops(table, 1) == ["DOUBLE_SLIM", "DOUBLE_SLIM"]
    for row in (2, 3, 4):
        assert _tops(table, row) == ["SOLID", "SOLID"]
    reopened = HwpxDocument.open(document.to_bytes())
    assert [_tops(reopened.tables[0], row) for row in range(6)] == [
        ["SOLID"] * 2, ["DOUBLE_SLIM"] * 2, ["SOLID"] * 2, ["SOLID"] * 2, ["SOLID"] * 2, ["SOLID"] * 2,
    ]


def _border_fill_count(document: HwpxDocument) -> int:
    with zipfile.ZipFile(io.BytesIO(document.to_bytes())) as archive:
        header = archive.read("Contents/header.xml").decode("utf-8")
    listed = re.search(r'<hh:borderFills\b[^>]*\bitemCnt="(\d+)"', header)
    assert listed is not None and int(listed.group(1)) == len(re.findall(r"<hh:borderFill\b", header))
    return int(listed.group(1))


def test_the_joining_border_fill_is_made_once() -> None:
    document, table = _double_topped_row()
    before = _border_fill_count(document)
    table.insert_rows(1, 2)
    after = _border_fill_count(document)
    assert after == before  # the double-topped fill with a thin top line is the table's plain fill
    table.insert_rows(1, 2)
    table.insert_rows(1, 1, side="above")  # a double bottom line: one new border fill
    assert _border_fill_count(document) == after + 1
    table.insert_rows(1, 1, side="above")
    assert _border_fill_count(document) == after + 1


def test_cells_with_the_same_line_on_both_sides_keep_their_border_fill() -> None:
    document = HwpxDocument.new()
    table = document.add_table(3, 3)
    before = _border_fill_count(document)
    fill = table.cell(1, 1).border_fill_id_ref
    table.insert_rows(1, 2)
    table.insert_columns(1, 2)
    table.insert_rows(0, 1, side="above")
    table.insert_columns(4, 1)
    assert {cell.border_fill_id_ref for row in table.rows for cell in row.cells} == {fill}
    assert _border_fill_count(document) == before


def test_apply_table_ops_reports_the_header_only_when_it_adds_a_border_fill() -> None:
    source = _coded().to_bytes()
    op = {"op": "insert_row_by_clone", "table_index": 0, "ref_row": 1, "blank": True}
    joined = apply_table_ops(source, [op])
    assert joined.ok and set(joined.changed_parts) == {"Contents/section0.xml", "Contents/header.xml"}
    with zipfile.ZipFile(io.BytesIO(joined.data)) as archive:
        header = archive.read("Contents/header.xml").decode("utf-8")
    listed = re.search(r'<hh:borderFills\b[^>]*\bitemCnt="(\d+)"', header)
    assert listed is not None and int(listed.group(1)) == len(re.findall(r"<hh:borderFill\b", header))

    plain = HwpxDocument.new()
    plain.add_table(3, 3)
    same = apply_table_ops(plain.to_bytes(), [op])
    assert same.ok and set(same.changed_parts) == {"Contents/section0.xml"}


def test_a_refused_op_leaves_the_header_as_it_was() -> None:
    source = _coded().to_bytes()
    ops = [{"op": "insert_row_by_clone", "table_index": 0, "ref_row": 9, "blank": True}]
    result = apply_table_ops(source, ops, partial=True)
    assert result.skipped and result.data == source
