"""Tables Hancom cuts at a page end: ``doc.tables.fix_page_overflow()`` lets them run across pages,
and ``doc.save()`` warns about one in an edited section (Mac Hancom, 2026-11-30: a table set as a
character never splits; ``NONE`` moves whole; ``TABLE`` splits only between rows; ``CELL`` also
inside a row)."""

from __future__ import annotations

import io
import warnings
from pathlib import Path

import pytest

from hwpx import HwpxDocument
from hwpx.layout import lint_layout

_LINES = "\n".join(f"{line}줄" for line in range(60))  # one cell's lines: taller than the A4 body


def _filled(*, treat_as_char: bool, page_split: str, tall_row: bool = False) -> HwpxDocument:
    doc = HwpxDocument.new()
    doc.add_paragraph("신청서")
    table = doc.add_table(4, 2, treat_as_char=treat_as_char, page_split=page_split)
    for row in range(4):
        table.cell(row, 0).text = f"{row}행"
        table.cell(row, 1).text = _LINES if tall_row and row == 1 else ("\n".join(["칸"] * 18))
    return doc


def _cut(doc: HwpxDocument) -> list:
    return [f for f in lint_layout(doc.to_bytes(), check_overflow=False).findings if f.code == "TABLE_TALLER_THAN_PAGE"]


@pytest.mark.parametrize(
    ("treat_as_char", "page_split", "tall_row"),
    [(True, "NONE", False), (True, "CELL", False), (False, "NONE", False), (False, "TABLE", True)],
)
def test_fix_page_overflow_makes_a_cut_table_flow(treat_as_char: bool, page_split: str, tall_row: bool) -> None:
    doc = _filled(treat_as_char=treat_as_char, page_split=page_split, tall_row=tall_row)
    assert len(_cut(doc)) == 1
    [table] = doc.tables.fix_page_overflow()
    assert (table.treat_as_char, table.page_split) == (False, "CELL")
    assert _cut(doc) == []
    reopened = HwpxDocument.open(io.BytesIO(doc.to_bytes())).tables.all[0]
    assert (reopened.treat_as_char, reopened.page_split) == (False, "CELL")


def test_a_table_that_fits_or_already_flows_is_left_as_it_is() -> None:
    doc = HwpxDocument.new()
    small = doc.add_table(2, 2, page_split="NONE")  # set as a character and set not to split, but short
    flowing = doc.add_table(4, 1, treat_as_char=False)  # CELL: Hancom splits it anyway
    for row in range(4):
        flowing.cell(row, 0).text = _LINES
    before = doc.to_bytes()
    assert doc.tables.fix_page_overflow() == ()
    assert (small.treat_as_char, small.page_split) == (True, "NONE")
    assert doc.to_bytes() == before


def test_save_warns_about_a_cut_table_in_an_edited_section(tmp_path: Path) -> None:
    doc = _filled(treat_as_char=True, page_split="NONE")
    with pytest.warns(UserWarning, match=r"fix_page_overflow\(\).*table-taller-than-page"):
        doc.save(tmp_path / "cut.hwpx")
    doc.tables.fix_page_overflow()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.save(tmp_path / "flowing.hwpx")


def test_save_does_not_measure_sections_it_did_not_change(tmp_path: Path) -> None:
    source = tmp_path / "cut.hwpx"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _filled(treat_as_char=True, page_split="NONE").save(source)
    with HwpxDocument.open(source) as doc, warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.save(tmp_path / "again.hwpx")  # nothing edited: the save reports nothing about the table


def test_live_check_places_a_table_as_the_lint_of_the_saved_file_does() -> None:
    from hwpx._document import layout as _layout

    doc = HwpxDocument.new()
    for index in range(5):
        doc.add_paragraph(f"앞 {index}")
    doc.add_table(4, 2, page_split="NONE")
    for row in range(4):
        doc.tables.all[0].cell(row, 1).text = "\n".join(["칸"] * 18)
    live = [(f.part, f.paragraph, (f.detail or {}).get("table_id")) for _, f in _layout.tables_cut_at_page_end(doc)]
    saved = [(f.part, f.paragraph, (f.detail or {}).get("table_id")) for f in _cut(doc)]
    assert live == saved and len(live) == 1


def test_a_cell_margin_written_as_unsigned_minus_one_adds_no_height() -> None:
    """Two documents agencies posted hold ``4294967295`` in a cell margin; the table's least height
    came out in the tens of billions and a table 6 cm tall was reported taller than the page."""

    import re
    import zipfile

    doc = HwpxDocument.new()
    table = doc.add_table(3, 2)
    table.cell(0, 0).text = "a"
    data = doc.to_bytes()
    assert not [f for f in lint_layout(data).findings if f.code == "TABLE_TALLER_THAN_PAGE"]

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename == "Contents/section0.xml":
                text, count = re.subn(
                    r'<hp:cellMargin left="\d+" right="\d+" top="\d+" bottom="\d+"/>',
                    '<hp:cellMargin left="4294967295" right="4294967295" top="4294967295" bottom="4294967295"/>',
                    payload.decode("utf-8"),
                )
                assert count
                text = text.replace('hasMargin="0"', 'hasMargin="1"')
                payload = text.encode("utf-8")
            target.writestr(info, payload, compress_type=info.compress_type)

    assert not [f for f in lint_layout(out.getvalue()).findings if f.code == "TABLE_TALLER_THAN_PAGE"]
