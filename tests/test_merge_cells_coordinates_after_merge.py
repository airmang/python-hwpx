# SPDX-License-Identifier: Apache-2.0
"""A merge can drop rows and columns, so later coordinates are those of the table as it is now (#950)."""

from __future__ import annotations

import io

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxIndexError


def _reopen(document: HwpxDocument):
    buffer = io.BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return HwpxDocument.open(buffer).tables[0]


def _cells(table) -> list[tuple[tuple[int, int], tuple[int, int], str]]:
    return [(cell.address, cell.span, cell.text) for row in table.rows for cell in row.cells]


def test_merging_two_of_three_columns_moves_the_third_to_the_second() -> None:
    document = HwpxDocument.new()
    table = document.add_table(rows=1, cols=3)
    last = table.cell(0, 2)

    merged = table.merge_cells(0, 0, 0, 1)
    merged.text = "구분"
    table.cell(0, 1).text = "비고"

    assert (table.row_count, table.column_count) == (1, 2)
    assert last.address == (0, 1)
    with pytest.raises(HwpxIndexError):
        table.cell(0, 2)
    assert _cells(_reopen(document)) == [((0, 0), (1, 1), "구분"), ((0, 1), (1, 1), "비고")]


def test_a_merge_over_whole_rows_moves_the_rows_below_up() -> None:
    document = HwpxDocument.new()
    table = document.add_table(rows=3, cols=2)
    below = table.cell(2, 0)

    table.merge_cells(0, 0, 1, 1).text = "제목"
    below.text = "아래"

    assert (table.row_count, table.column_count) == (2, 2)
    assert below.address == (1, 0)
    assert _cells(_reopen(document)) == [
        ((0, 0), (1, 2), "제목"), ((1, 0), (1, 1), "아래"), ((1, 1), (1, 1), ""),
    ]


def test_a_merge_over_part_of_the_rows_keeps_the_row_count() -> None:
    table = HwpxDocument.new().add_table(rows=3, cols=2)

    table.merge_cells(0, 0, 1, 0)

    assert (table.row_count, table.column_count) == (3, 2)
    assert table.cell(2, 0).address == (2, 0)


def test_a_merge_list_fixed_in_original_coordinates_goes_out_of_bounds() -> None:
    table = HwpxDocument.new().add_table(rows=1, cols=4)

    table.merge_cells(0, 0, 0, 1)

    with pytest.raises(HwpxIndexError):
        table.merge_cells(0, 2, 0, 3)


def test_cells_taken_before_merging_give_the_current_coordinates() -> None:
    document = HwpxDocument.new()
    table = document.add_table(rows=3, cols=4)
    origin = {(row, col): table.cell(row, col) for row in range(3) for col in range(4)}

    def merge(top: int, left: int, bottom: int, right: int):
        return table.merge_cells(*origin[top, left].address, *origin[bottom, right].address)

    merge(0, 0, 1, 3).text = "제목"
    merge(2, 0, 2, 1).text = "항목"
    origin[2, 2].text = "수량"
    origin[2, 3].text = "금액"

    assert _cells(_reopen(document)) == [
        ((0, 0), (1, 3), "제목"),
        ((1, 0), (1, 1), "항목"), ((1, 1), (1, 1), "수량"), ((1, 2), (1, 1), "금액"),
    ]
