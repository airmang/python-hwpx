"""``resolve_table_slot_metrics`` gives each cell what ``resolve_slot_metrics`` gives it (#695).

The table-wide call reads the column grid, the cells' settings and the rows' line ends once; the
values must not change by being read together.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.form_fit import resolve_slot_metrics, resolve_table_slot_metrics

FIXTURES = Path(__file__).parent / "fixtures"


def _synthetic() -> HwpxDocument:
    document = HwpxDocument.new()
    table = document.add_table(5, 4)
    for row in range(5):
        for column in range(4):
            table.cell(row, column).text = "칸 " + "긴 합성 글 " * (row + column)
    table.merge_cells(0, 0, 1, 1)  # a row span and a column span
    return HwpxDocument.open(document.to_bytes())


def _every_table(document: HwpxDocument):
    return list(document.tables)


def _documents():
    yield "synthetic", _synthetic()
    for name in ("m3_gongmun_gold/seoul_sihaengmun.hwpx", "exam/A_form.hwpx"):
        path = FIXTURES / name
        if path.exists():
            yield name, HwpxDocument.open(str(path))


@pytest.mark.parametrize("kwargs", [{}, {"max_lines": 3}, {"font_pt": 9.0}, {"safety": 1.0}])
def test_each_cell_equals_the_single_cell_call(kwargs: dict) -> None:
    checked = 0
    for _name, document in _documents():
        for table in _every_table(document):
            slots = resolve_table_slot_metrics(table, document, **kwargs)
            for row in table.rows:
                for cell in row.cells:
                    assert slots[tuple(cell.address)] == resolve_slot_metrics(cell, document, **kwargs)
                    checked += 1
    assert checked > 20


def test_width_only_keeps_width_font_and_style_and_has_no_height() -> None:
    document = _synthetic()
    table = document.tables[0]
    narrow = resolve_table_slot_metrics(table, document, height=False)
    full = resolve_table_slot_metrics(table, document)
    assert narrow.keys() == full.keys()
    for address, slot in narrow.items():
        assert slot.available_height is None
        assert (slot.available_width, slot.font_pt, slot.text_style) == (
            full[address].available_width, full[address].font_pt, full[address].text_style)


def test_an_edit_after_the_call_is_read_by_the_next_call() -> None:
    document = _synthetic()
    table = document.tables[0]
    before = resolve_table_slot_metrics(table, document)
    table.cell(4, 3).text = "바뀐 합성 글 " * 40
    after = resolve_table_slot_metrics(table, document)
    cell = table.cell(4, 3)
    assert after[tuple(cell.address)] == resolve_slot_metrics(cell, document)
    assert before is not after
