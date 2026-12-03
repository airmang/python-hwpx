"""A block of rows joined by cells merged over rows, split cell by cell at a page end: a row only merged cells
cover keeps no least height in the part that goes on (#628, #627's "left as it is").

``pages_merged_block_split_row_of_merged_cells_alone.hwpx``: five times from a page's top, 39 or 40 paragraphs and
then a 5 x 2 table flowing with the text, split between cell lines: rows 1-3 are joined by a cell merged over rows
1-2 (1 or 2 lines) and one merged over rows 2-3 (10 to 30 lines), so only merged cells cover row 2. The page end
falls in row 1 (or, once, in row 3). Laid out and saved by Hangul 2024 (13.0.0.653) from python-hwpx's file
without layout caches.

Where the whole table stands on one page, Hancom draws such a row at least 100 tall (#627). In the part going on
to the next page it does not: the row is as tall as the rest of the merged cells ending in it gives it, 0 here,
and the text after the table starts 100 higher than with the least height.
"""

from __future__ import annotations

from hwpx.layout import _page_measure as page_measure
from hwpx.layout.pages import estimate_pages
from tests.test_layout_page_estimate import FIXTURES, _assert_like_hancom, _without_caches

NAME = "pages_merged_block_split_row_of_merged_cells_alone"
PAGES = 14


def _merged_alone_going_on(monkeypatch, data: bytes) -> list[int]:
    """The height given, in a part going on to the next page, to each row only merged cells cover."""

    found: list[int] = []
    measured = page_measure._block_rest

    def watched(table, first, last, top, body):
        cut, heights, cells = measured(table, first, last, top, body)
        found.extend(height for row, height in heights.items() if row > cut and not any(
            start == row and span == 1 for start, span, _ in table.cells))
        return cut, heights, cells

    monkeypatch.setattr(page_measure, "_block_rest", watched)
    estimate_pages(data)
    return found


def test_a_row_only_merged_cells_cover_goes_on_as_hancom_draws_it() -> None:
    data = (FIXTURES / f"{NAME}.hwpx").read_bytes()

    _assert_like_hancom(estimate_pages(data), data, PAGES)
    _assert_like_hancom(estimate_pages(_without_caches(data)), data, PAGES)


def test_the_file_has_such_a_row_going_on(monkeypatch) -> None:
    data = _without_caches((FIXTURES / f"{NAME}.hwpx").read_bytes())

    assert _merged_alone_going_on(monkeypatch, data).count(0) == 3  # 40 before: merged cells of 1 line over rows 1-2
