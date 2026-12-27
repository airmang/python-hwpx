"""New tables and ``set_column_widths`` write a column narrower than Hancom draws it at its floor.

Hancom draws a table column at least its cells' left and right margins and 283 wide, keeps the narrower width
written in the cells, and saves the table as wide as it draws the columns.
``tests/fixtures/hancom_saved/table_column_floor_*.hwpx`` are its saves of two-column tables whose first column
is written just below or above the floor (cell margins 510 + 510, 0 + 0 and 1000 + 1000) and the second 20000
wide; ``table_width_zero.hwpx`` of a 2x2 table written 0 wide, ``table_column_weights_zero_one.hwpx`` of a table
42520 wide given column weights 0 and 1.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from lxml import etree

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.objects import CellMargins

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
FIXTURES = Path(__file__).parent / "fixtures" / "hancom_saved"


def _saved_table(name: str) -> etree._Element:
    with zipfile.ZipFile(FIXTURES / name) as archive:
        return next(etree.fromstring(archive.read("Contents/section0.xml")).iter(f"{HP}tbl"))


def _table_width(table: etree._Element) -> int:
    return int(table.find(f"{HP}sz").get("width"))


def _sections(document: HwpxDocument) -> list[bytes]:
    return [etree.tostring(section.element) for section in document.sections]


@pytest.mark.parametrize(
    ("fixture", "written", "drawn"),
    [
        ("table_column_floor_1302.hwpx", 1302, 1303),  # the table's margins, 510 + 510
        ("table_column_floor_1304.hwpx", 1304, 1304),
        ("table_column_floor_m0_282.hwpx", 282, 283),  # the cells' own margins, 0 + 0
        ("table_column_floor_m1000_2282.hwpx", 2282, 2283),  # 1000 + 1000
    ],
)
def test_hancom_draws_a_column_at_least_its_cell_margins_and_283_wide(fixture: str, written: int, drawn: int) -> None:
    table = _saved_table(fixture)

    assert [int(size.get("width")) for size in table.iter(f"{HP}cellSz")] == [written, 20000]  # kept
    assert _table_width(table) == drawn + 20000


def test_hancom_saves_a_table_as_wide_as_it_draws_its_columns() -> None:
    assert _table_width(_saved_table("table_width_zero.hwpx")) == 2 * 1303  # written 0 wide
    assert _table_width(_saved_table("table_column_weights_zero_one.hwpx")) == 1303 + 42520  # weights 0 and 1


@pytest.mark.parametrize(("width", "written"), [(1, 2606), (2605, 2606), (2606, 2606), (2609, 2609)])
def test_a_new_table_is_written_as_wide_as_hancom_draws_its_columns(width: int, written: int) -> None:
    document = HwpxDocument.new()

    table = document.add_table(2, 2, width=width)

    assert _table_width(table.element) == written
    assert sum(table.cell(0, column).width for column in range(2)) == written
    assert min(table.cell(row, column).width for row in range(2) for column in range(2)) >= 1303


def test_a_nested_table_in_a_narrow_cell_is_written_as_wide_as_hancom_draws_its_columns() -> None:
    document = HwpxDocument.new()
    outer = document.add_table(1, 2, width=2606)  # 1303-wide cells: 283 inside their margins

    nested = outer.cell(0, 0).add_table(1, 2)

    assert _table_width(nested.element) == 2606


@pytest.mark.parametrize("width", [0, -1, 2**31, 2606.0, True])
def test_a_table_width_that_is_no_positive_int_is_refused_before_anything_is_added(width: object) -> None:
    document = HwpxDocument.new()
    outer = document.add_table(1, 1)
    paragraph = document.add_paragraph("표 앞 글")
    before = (len(document.paragraphs), _sections(document))

    for add in (
        lambda: document.add_table(2, 2, width=width),
        lambda: outer.cell(0, 0).add_table(2, 2, width=width),
        lambda: paragraph.add_table(2, 2, width=width),
    ):
        with pytest.raises(HwpxValueError) as caught:
            add()  # type: ignore[no-untyped-call]
        assert caught.value.code == "table-width-value"

    assert (len(document.paragraphs), _sections(document)) == before


def test_set_column_widths_writes_a_column_below_its_floor_at_the_floor_and_the_table_wider() -> None:
    # As Hancom saved the same table and weights: 1303 and 42520 wide, 43823 in all.
    document = HwpxDocument.new()
    table = document.add_table(2, 2)

    table.set_column_widths([0, 1])

    assert [[table.cell(row, column).width for column in range(2)] for row in range(2)] == [[1303, 42520]] * 2
    assert _table_width(table.element) == _table_width(_saved_table("table_column_weights_zero_one.hwpx"))


def test_a_column_takes_the_floor_of_its_own_cell_margins() -> None:
    # As Hancom saved the table: cell margins 0 + 0, the column 282 written and 283 drawn, 20283 in all.
    document = HwpxDocument.new()
    table = document.add_table(1, 2, width=20282)
    table.cell(0, 0).set_margins(left=0, right=0)

    table.set_column_widths([282, 20000])

    assert [table.cell(0, column).width for column in range(2)] == [283, 20000]
    assert _table_width(table.element) == _table_width(_saved_table("table_column_floor_m0_282.hwpx"))


def test_width_check_before_creation_uses_only_the_public_document() -> None:
    document = HwpxDocument.new()
    before = document.to_bytes()
    check = document.tables.check_column_widths(3, width=9000)

    assert check.minimum_widths == (1303,) * 3
    assert check.span_minimums == ()
    assert check.fits
    assert not document.tables
    assert document.to_bytes() == before


def test_width_check_reports_each_span_once_in_the_public_result() -> None:
    from hwpx.objects import TableWidthCheck

    document = HwpxDocument.new()
    check = document.tables.check_column_widths(3, width=9001, col_spans=((2, 1), (2, 1), (1, 1, 1)))
    assert isinstance(check, TableWidthCheck)
    assert check.to_dict() == {
        "creationWidth": 9001,
        "minimumWidths": [1303, 1303, 1303],
        "spanMinimums": [[0, 2, 1303]],
        "widthsPreserved": True,
        "spansFit": True,
        "fits": True,
    }


@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize(("margins", "minimum"), [
    (None, 1303),
    (CellMargins(0, 0, 0, 0), 283),
    (CellMargins(1000, 100, 10, 20), 1383),
    (CellMargins(1000, 700, 10, 20), 1983),
])
def test_width_check_matches_a_fixed_width_round_trip(margins: CellMargins | None, minimum: int, delta: int) -> None:
    document = HwpxDocument.new()
    check = document.tables.check_column_widths
    first = check(3, width=9000, in_margins=margins).minimum_widths[0] + delta
    widths = (first, 3000, 6000 - first)
    result = check(3, width=9000, in_margins=margins, column_widths=widths)
    assert result.minimum_widths == (minimum,) * 3
    assert result.fits is (delta >= 0)

    table = document.add_table(2, 3, width=9000, in_margins=margins)
    table.set_column_widths(widths)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert saved.column_widths == (max(first, minimum), *widths[1:])
    assert saved.width == sum(saved.column_widths)
    assert result.widths_preserved == (saved.width == 9000 and saved.column_widths == widths)
    if margins is not None:
        assert saved.in_margins == margins


@pytest.mark.parametrize("margins", [None, CellMargins(0, 0, 0, 0)])
def test_width_check_includes_the_creation_floor_before_custom_margins(margins: CellMargins | None) -> None:
    document = HwpxDocument.new()
    check = document.tables.check_column_widths(3, width=3908, in_margins=margins)
    table = document.add_table(1, 3, width=3908, in_margins=margins)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert check.creation_width == table.width == saved.width == 3909
    assert not check.widths_preserved and not check.fits


def test_width_check_distinguishes_creation_from_applying_widths_with_large_margins() -> None:
    document = HwpxDocument.new()
    margins = CellMargins(1000, 1000, 0, 0)
    check = document.tables.check_column_widths(3, width=5000, in_margins=margins)
    assert check.minimum_widths == (2283,) * 3
    assert not check.widths_preserved and not check.fits

    table = document.add_table(1, 3, width=5000, in_margins=margins)
    assert check.creation_width == table.width == 5000
    assert table.column_widths == (1667, 1667, 1666)
    table.set_column_widths(table.column_widths)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert saved.column_widths == check.minimum_widths
    assert saved.width == 6849


@pytest.mark.parametrize("unmerged_row", [False, True])
def test_width_check_only_single_cells_constrain_individual_columns(unmerged_row: bool) -> None:
    document = HwpxDocument.new()
    spans = [(2, 1), (1, 2)]
    if unmerged_row:
        spans.append((1, 1, 1))
    widths = (2000, 100, 3000)
    check = document.tables.check_column_widths(3, width=5100, column_widths=widths, col_spans=spans)
    assert check.minimum_widths == (1303, 1303 if unmerged_row else 100, 1303)
    assert check.span_minimums == ((0, 2, 1303), (1, 2, 1303))
    assert check.spans_fit
    assert check.fits is not unmerged_row

    table = document.add_table(len(spans), 3, width=5100)
    table.merge_cells("A1:B1")
    table.merge_cells("B2:C2")
    table.set_column_widths(widths)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert saved.cell(0, 0).width == sum(saved.column_widths[:2])
    assert saved.cell(1, 1).width == sum(saved.column_widths[1:])
    assert check.widths_preserved == (saved.width == 5100 and saved.column_widths == widths)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_width_check_separates_a_short_span_from_what_the_writer_preserves(delta: int) -> None:
    # Neither middle column has a cell of its own. Only their sum has to fit B1:C1.
    document = HwpxDocument.new()
    margins = CellMargins(500, 600, 0, 0)
    widths = (3000, 600, 783 + delta, 3617 - delta)
    check = document.tables.check_column_widths(
        4, width=8000, column_widths=widths, in_margins=margins, col_spans=((1, 2, 1), (2, 2))
    )
    assert check.minimum_widths == (1383, 100, 100, 1383)
    assert (1, 2, 1383) in check.span_minimums
    assert check.widths_preserved
    assert check.fits is check.spans_fit is (delta >= 0)

    table = document.add_table(2, 4, width=8000, in_margins=margins)
    for region in ("B1:C1", "A2:B2", "C2:D2"):
        table.merge_cells(region)
    table.set_column_widths(widths)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert saved.column_widths == widths and saved.width == 8000
    assert saved.cell(0, 1).width == 1383 + delta


def test_width_check_cannot_preserve_a_boundary_removed_by_every_row() -> None:
    document = HwpxDocument.new()
    check = document.tables.check_column_widths(3, width=9000, col_spans=((2, 1),))
    assert not check.widths_preserved and not check.fits
    table = document.add_table(1, 3, width=9000)
    table.merge_cells("A1:B1")
    assert HwpxDocument.open(document.to_bytes()).tables[0].column_widths == (6000, 3000)


def test_width_check_does_not_rescale_widths_or_treat_them_as_weights() -> None:
    check = HwpxDocument.new().tables.check_column_widths(3, width=9000, column_widths=[2000] * 3)
    assert not check.fits
    assert not check.widths_preserved


@pytest.mark.parametrize(("options", "code"), [
    ({"cols": 0}, "table-size-invalid"),
    ({"cols": True}, "table-size-invalid"),
    ({"cols": 65536}, "table-grid-too-large"),
    ({"width": False}, "table-width-value"),
    ({"width": None}, "table-width-value"),
    ({"width": 2**31}, "table-width-value"),
    ({"column_widths": [3000, 6000]}, "table-column-width-value"),
    ({"column_widths": [True, 3000, 5999]}, "table-column-width-value"),
    ({"in_margins": CellMargins(0, -1, 0, 0)}, "table-margin-value"),
    ({"col_spans": []}, "table-merge-range-invalid"),
    ({"col_spans": [3]}, "table-merge-range-invalid"),
    ({"col_spans": [(2,)]}, "table-merge-range-invalid"),
    ({"col_spans": [(2, 2)]}, "table-merge-range-invalid"),
    ({"col_spans": [(0, 3)]}, "table-merge-range-invalid"),
    ({"col_spans": [(True, 2)]}, "table-merge-range-invalid"),
])
def test_width_check_rejects_malformed_grids(options: dict, code: str) -> None:
    from hwpx import HwpxError

    document = HwpxDocument.new()
    with pytest.raises(HwpxError) as caught:
        document.tables.check_column_widths(**{"cols": 3, "width": 9000, **options})
    assert caught.value.code == code
    assert not document.tables


# Columns only merged cells cross, as Hancom 2024 saved the table: (margins left and right, each row's
# spans, widths written, table width saved). The cells kept the widths written.
_TWO = ((2, 1), (1, 2))
_THREE = ((3, 1), (2, 2), (1, 3))
_MIDDLE = ((1, 2, 1), (2, 2))


@pytest.mark.parametrize(("margin", "spans", "widths", "drawn"), [
    (510, _TWO, (4000, 1, 5000), 9100),
    (510, _TWO, (4000, 50, 5000), 9100),
    (510, _TWO, (4000, 99, 5000), 9100),
    (510, _TWO, (4000, 100, 5000), 9100),
    (510, _TWO, (4000, 101, 5000), 9101),
    (0, _TWO, (4000, 1, 5000), 9100),
    (0, _TWO, (4000, 100, 5000), 9100),
    (1000, _TWO, (4000, 99, 5000), 9100),
    (1000, _TWO, (4000, 100, 5000), 9100),
    (510, _THREE, (4000, 1, 1, 5000), 9200),
    (510, _THREE, (4000, 1, 500, 5000), 9600),
    (510, _THREE, (4000, 100, 100, 5000), 9200),
    (0, _MIDDLE, (4000, 50, 283, 5000), 9383),
    (0, _MIDDLE, (4000, 1, 282, 5000), 9382),
    (0, _MIDDLE, (4000, 100, 183, 5000), 9283),
])
def test_a_column_only_merged_cells_cross_is_written_as_wide_as_hancom_draws_it(
    margin: int, spans: tuple, widths: tuple, drawn: int
) -> None:
    document = HwpxDocument.new()
    margins = CellMargins(margin, margin, 141, 141)
    total = sum(widths)
    check = document.tables.check_column_widths(
        len(widths), width=total, column_widths=widths, in_margins=margins, col_spans=spans)
    assert check.fits is check.widths_preserved is (drawn == total)

    table = document.add_table(len(spans), len(widths), width=total, in_margins=margins)
    for row, row_spans in enumerate(spans):
        column = 0
        for span in row_spans:
            if span > 1:
                table.merge_cells(row, column, row, column + span - 1)
            column += span
    table.set_column_widths(widths)
    saved = HwpxDocument.open(document.to_bytes()).tables[0]
    assert saved.width == sum(saved.column_widths) == drawn


def test_a_short_merged_cell_is_reported_at_the_floor_hancom_draws_it() -> None:
    # Hancom saved the 10651-wide table 11303 wide, and the 11303-wide one as it was.
    check = HwpxDocument.new().tables.check_column_widths
    for middle, fits in (((325, 326), False), ((651, 651), False), ((651, 652), True)):
        widths = (4000, *middle, 6000)
        assert check(4, width=sum(widths), column_widths=widths, col_spans=_MIDDLE).fits is fits


def test_one_column_only_merged_cells_cross_cannot_be_set_below_its_floor() -> None:
    table = HwpxDocument.new().add_table(2, 3, width=9000)
    table.merge_cells("A1:B1")
    table.merge_cells("B2:C2")

    with pytest.raises(HwpxValueError) as caught:
        table.set_column_width(1, 99)
    assert caught.value.code == "table-column-width-value"
    table.set_column_width(1, 100)
    assert table.column_widths == (3000, 100, 3000)
