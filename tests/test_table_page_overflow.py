"""Tables Hancom cuts at a page end: ``doc.tables.fix_page_overflow()`` lets them run across pages,
and ``doc.save()`` does so for one this session's edits made too tall, in an edited section (Mac Hancom, 2026-11-30: a table set as a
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


def test_save_lets_a_table_that_grew_past_the_page_run_across_pages(tmp_path: Path) -> None:
    doc = _filled(treat_as_char=True, page_split="NONE")
    with pytest.warns(UserWarning, match=r"set it to run across pages.*table-page-overflow-fixed"):
        report = doc.save(tmp_path / "grown.hwpx")
    table = doc.tables.all[0]
    assert (table.treat_as_char, table.page_split) == (False, "CELL")
    assert any("table-page-overflow-fixed" in notice for notice in report.notices)
    assert _taller((tmp_path / "grown.hwpx").read_bytes()) == []
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.save(tmp_path / "again.hwpx")  # nothing left to fix


def test_save_fixes_a_small_table_once_rows_are_put_in(tmp_path: Path) -> None:
    source = tmp_path / "form.hwpx"
    doc = HwpxDocument.new()
    doc.add_paragraph("명단")
    table = doc.add_table(2, 2)
    table.cell(0, 0).text = "이름"
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # it fits: saved as it is, set as a character
        doc.save(source)
    assert table.treat_as_char is True

    with HwpxDocument.open(source) as opened:
        table = opened.tables.all[0]
        table.insert_rows(1, 80)
        for row in range(1, 81):
            table.cell(row, 0).text = f"{row}번"
        with pytest.warns(UserWarning, match="table-page-overflow-fixed"):
            opened.save(tmp_path / "long.hwpx")
    with HwpxDocument.open(tmp_path / "long.hwpx") as saved:
        table = saved.tables.all[0]
        assert (table.treat_as_char, table.page_split, table.row_count) == (False, "CELL", 82)


def test_save_leaves_a_small_table_set_as_a_character(tmp_path: Path) -> None:
    doc = HwpxDocument.new()
    table = doc.add_table(3, 2, page_split="NONE")
    table.cell(0, 0).text = "칸"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        report = doc.save(tmp_path / "small.hwpx")
    assert (table.treat_as_char, table.page_split) == (True, "NONE")
    assert not any("table-page-overflow" in notice for notice in report.notices)


def test_to_bytes_does_not_change_a_cut_table() -> None:
    doc = _filled(treat_as_char=True, page_split="NONE")
    assert len(_cut(doc)) == 1
    table = doc.tables.all[0]
    assert (table.treat_as_char, table.page_split) == (True, "NONE")


def _read_with_a_cut_table(tmp_path: Path) -> Path:
    source = tmp_path / "cut.hwpx"
    source.write_bytes(_filled(treat_as_char=True, page_split="NONE").to_bytes())
    return source


def test_save_leaves_a_table_that_was_read_cut_and_did_not_grow(tmp_path: Path) -> None:
    with HwpxDocument.open(_read_with_a_cut_table(tmp_path)) as doc:
        doc.add_paragraph("덧붙임")  # the section is edited, the table is not
        with pytest.warns(UserWarning, match=r"leaves it as it is.*fix_page_overflow\(\).*table-taller-than-page"):
            report = doc.save(tmp_path / "left.hwpx")
        table = doc.tables.all[0]
        assert (table.treat_as_char, table.page_split) == (True, "NONE")
        assert not any("table-page-overflow" in notice for notice in report.notices)
        table.cell(0, 0).text = "0행 고침"  # same height as it was read with
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            doc.save(tmp_path / "left-again.hwpx")
        assert table.treat_as_char is True
    assert len(_taller((tmp_path / "left-again.hwpx").read_bytes())) == 1


def test_save_fixes_a_table_that_was_read_cut_and_grew(tmp_path: Path) -> None:
    with HwpxDocument.open(_read_with_a_cut_table(tmp_path)) as doc:
        table = doc.tables.all[0]
        table.insert_rows(3, 5)
        for row in range(4, 9):
            table.cell(row, 0).text = f"{row}행"
        with pytest.warns(UserWarning, match="table-page-overflow-fixed"):
            doc.save(tmp_path / "grown.hwpx")
        assert (table.treat_as_char, table.page_split) == (False, "CELL")


def test_save_does_not_measure_sections_it_did_not_change(tmp_path: Path) -> None:
    with HwpxDocument.open(_read_with_a_cut_table(tmp_path)) as doc, warnings.catch_warnings():
        warnings.simplefilter("error")
        doc.save(tmp_path / "again.hwpx")  # nothing edited: the save reports nothing about the table
    assert len(_taller((tmp_path / "again.hwpx").read_bytes())) == 1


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


def _long_text_table(change) -> bytes:
    """An inline one-cell table whose text wraps into more lines than the page holds, its section and
    header XML passed through *change* (part name, text)."""

    import zipfile

    doc = HwpxDocument.new()
    doc.add_paragraph("신청서")
    table = doc.add_table(1, 1, treat_as_char=True)
    table.cell(0, 0).text = "가나다라마바사아자차카타파하 " * 400
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(doc.to_bytes())) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename in ("Contents/section0.xml", "Contents/header.xml"):
                payload = change(info.filename, payload.decode("utf-8")).encode("utf-8")
            target.writestr(info, payload, compress_type=info.compress_type)
    return out.getvalue()


def _taller(data: bytes) -> list:
    return [f for f in lint_layout(data, check_overflow=False).findings if f.code == "TABLE_TALLER_THAN_PAGE"]


def test_text_that_wraps_past_the_page_is_counted() -> None:
    assert len(_taller(_long_text_table(lambda name, text: text))) == 1


@pytest.mark.parametrize(
    ("part", "old", "new"),
    [
        # 한 줄로 입력 on the cell, and on the paragraph shapes
        ("Contents/section0.xml", 'lineWrap="BREAK"', 'lineWrap="SQUEEZE"'),
        ("Contents/header.xml", 'lineWrap="BREAK"', 'lineWrap="SQUEEZE"'),
        ("Contents/header.xml", 'condense="0"', 'condense="25"'),
        ("Contents/header.xml", '<hh:ratio hangul="100"', '<hh:ratio hangul="90"'),
        ("Contents/header.xml", '<hh:spacing hangul="0"', '<hh:spacing hangul="-5"'),
    ],
)
def test_wrapped_lines_are_not_counted_where_hancom_fits_text_onto_fewer(part: str, old: str, new: str) -> None:
    """Measured on documents Hancom 2024 saved: under 한 줄로 입력, condense, 장평 below 100 or 자간 below 0
    the wrapped line count came out above the lines Hancom laid out, so the least height was not least."""

    def change(name: str, text: str) -> str:
        if name != part:
            return text
        assert old in text, f"{old} not in {name}"
        return text.replace(old, new)

    assert _taller(_long_text_table(change)) == []
