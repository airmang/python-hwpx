# SPDX-License-Identifier: Apache-2.0
"""What a table's structure edit spends measuring rows and judging line caches, and that it saves what it
saved before (#811).

``insert_rows`` and the like measure the table's rows before and after the rebuild to move its saved
height, and judge the section's line caches before and after it. The cells the edit leaves alone are
measured once; a table saved shorter than its cells declare is not measured at all (its height stays
whatever they measure); and the judgement after the rebuild takes again only the block the edit changed.
None of it changes what is saved: these tests turn each saving off and compare the bytes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

from hwpx import HwpxDocument
from hwpx.layout import _page_measure as page_measure
from hwpx.oxml import _line_caches as line_caches
from hwpx.oxml import table_structure

FIXTURES = Path(__file__).parent / "fixtures" / "hancom_saved"
DOCUMENTS = (
    "formfit_glyph_cells.hwpx",  # cached body paragraphs between one-cell tables
    "pages_joined_rows_over_pages_label150.hwpx",  # rows merged over others
    "pages_nested_table_rows_with_room_to_spare_at_the_page_foot.hwpx",  # tables in cells
    "pages_tables_offset_down_past_the_page_foot.hwpx",
    "table_insert_column_merge_r0c12_base.hwpx",
)


def _edits(table: Any) -> None:
    rows = table.row_count
    table.insert_rows(0)
    table.insert_rows(rows - 1, 2, copy_content=True)
    table.cell(0, 0).text = "가나다 abc"
    table.insert_rows(rows // 2, side="above")
    table.insert_columns(0)
    table.delete_rows(rows // 2)


def _saved(name: str, edit: Callable[[Any], None]) -> bytes:
    doc = HwpxDocument.open(FIXTURES / name)
    for table in list(doc.tables)[:3]:
        edit(table)
    return doc.to_bytes()


def _measured_every_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(page_measure, "_kept_cell_row", lambda measure, table, cell, width=None:
                        page_measure._cell_row(measure, table, cell, width))
    monkeypatch.setattr(table_structure, "_kept_short", lambda table, rebuilt: False)
    monkeypatch.setattr(table_structure.TableStructureEdits, "_rows_pass", lambda self, rebuilt, measured: False)
    monkeypatch.setattr(line_caches.TrackedCaches, "_kept_as_it_was", lambda self, *args: False)


@pytest.mark.filterwarnings("ignore::UserWarning")
@pytest.mark.parametrize("name", DOCUMENTS)
def test_the_edits_save_what_measuring_and_judging_everything_every_time_saves(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = _saved(name, _edits)
    with monkeypatch.context() as patch:
        _measured_every_time(patch)
        everything = _saved(name, _edits)

    assert kept == everything


def _counted_cells(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    measured = [0]
    cell_row = page_measure._cell_row

    def counted(*args: Any, **kwargs: Any) -> Any:
        measured[0] += 1
        return cell_row(*args, **kwargs)

    monkeypatch.setattr(page_measure, "_cell_row", counted)
    return measured


def _numbered_table(rows: int = 6) -> HwpxDocument:
    doc = HwpxDocument.new()
    table = doc.add_table(rows, 3)
    for row in range(rows):
        for col in range(3):
            table.cell(row, col).set_text(f"{row}행 {col}열\n둘째 줄", split_paragraphs=True)
    return HwpxDocument.open(doc.to_bytes())


def test_the_cells_an_insertion_leaves_alone_are_measured_once(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _numbered_table()
    table = doc.tables[0]
    table.element.find("{*}sz").set("height", "1000000")  # taller than its rows: they are measured again
    measured = _counted_cells(monkeypatch)

    table.insert_rows(2)

    assert measured[0] == 6 * 3 + 3  # each cell before, and the new row's after (7.0.0: 6 * 3 + 7 * 3)


def test_a_table_saved_shorter_than_its_cells_declare_is_not_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _numbered_table()
    table = doc.tables[0]
    table.element.find("{*}sz").set("height", "100")  # less than any of its rows
    measured = _counted_cells(monkeypatch)

    table.insert_rows(2)

    assert measured[0] == 0
    assert table.element.find("{*}sz").get("height") == "100"  # kept, as when its rows are measured


def test_the_judgement_after_the_rebuild_takes_again_only_the_tables_block(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = HwpxDocument.open(FIXTURES / "formfit_hft_faces_cells.hwpx")
    root = doc.sections[0].element
    blocks = sum(1 for block in root if line_caches.cache_elements(block))
    doc.tables[0].insert_rows(0)
    states: list[Any] = []
    state = line_caches._block_state
    monkeypatch.setattr(line_caches, "_block_state", lambda *args: states.append(args[0]) or state(*args))

    doc.tables[0].insert_rows(0)

    assert blocks > 200
    assert len(states) == blocks + 1  # every block before the rebuild, the table's after it (7.0.0: 2 * blocks)


def test_a_table_saved_shorter_than_its_rows_measure_is_measured_until_they_pass_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = _numbered_table(rows=12)
    table = doc.tables[0]
    rows = [int(cell.find("{*}cellSz").get("height")) for cell in table.element.findall("{*}tr/{*}tc[1]")]
    table.element.find("{*}sz").set("height", str(sum(rows)))  # what the cells declare: two lines need more
    measured = _counted_cells(monkeypatch)

    table.insert_rows(2)

    assert 0 < measured[0] < 12 * 3 // 2  # the first rows pass it (7.0.0: every cell)
    assert table.element.find("{*}sz").get("height") == str(sum(rows))
