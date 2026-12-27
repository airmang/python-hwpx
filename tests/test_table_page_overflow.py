"""Tables Hancom cuts at a page end: ``doc.tables.fix_page_overflow()`` lets them run across pages
(``scope="edited"``: only those this session's edits made too tall), and ``doc.save()`` and ``doc.to_bytes()`` warn about
them in an edited section and changes nothing (Mac Hancom, 2026-11-30: a table set
as a character never splits; ``NONE`` moves whole; ``TABLE`` splits only between rows; ``CELL`` also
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


def test_save_warns_about_a_table_that_grew_past_the_page_and_leaves_it(tmp_path: Path) -> None:
    doc = _filled(treat_as_char=True, page_split="NONE")
    with pytest.warns(UserWarning, match=r'fix_page_overflow\(scope="edited"\).*table-taller-than-page'):
        report = doc.save(tmp_path / "grown.hwpx")
    table = doc.tables.all[0]
    assert (table.treat_as_char, table.page_split) == (True, "NONE")
    assert not any("table-page-overflow" in notice for notice in report.notices)
    assert len(_taller((tmp_path / "grown.hwpx").read_bytes())) == 1


def test_scope_edited_fixes_a_small_table_once_rows_are_put_in(tmp_path: Path) -> None:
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
        [fixed] = opened.tables.fix_page_overflow(scope="edited")
        assert fixed.element is table.element
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # nothing left to warn about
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
        with pytest.warns(UserWarning, match=r"read with it so.*fix_page_overflow\(\) changes it.*table-taller-than-page"):
            report = doc.save(tmp_path / "left.hwpx")
        table = doc.tables.all[0]
        assert (table.treat_as_char, table.page_split) == (True, "NONE")
        assert not any("table-page-overflow" in notice for notice in report.notices)
        table.cell(0, 0).text = "0행 고침"  # same height as it was read with
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            doc.save(tmp_path / "left-again.hwpx")
        assert table.treat_as_char is True
    assert len(_taller((tmp_path / "left-again.hwpx").read_bytes())) == 1


def test_scope_edited_leaves_a_table_that_was_read_cut_even_when_it_grew(tmp_path: Path) -> None:
    with HwpxDocument.open(_read_with_a_cut_table(tmp_path)) as doc:
        table = doc.tables.all[0]
        table.insert_rows(3, 5)
        for row in range(4, 9):
            table.cell(row, 0).text = f"{row}행"
        assert doc.tables.fix_page_overflow(scope="edited") == ()
        assert (table.treat_as_char, table.page_split) == (True, "NONE")
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            doc.save(tmp_path / "grown.hwpx")
        assert (table.treat_as_char, table.page_split) == (True, "NONE")
        [fixed] = doc.tables.fix_page_overflow()  # the whole document, asked for
        assert (fixed.treat_as_char, fixed.page_split) == (False, "CELL")


def test_scope_edited_fixes_only_the_table_this_session_made_too_tall(tmp_path: Path) -> None:
    source = tmp_path / "two.hwpx"
    doc = HwpxDocument.new()
    doc.add_paragraph("앞 표")
    cut = doc.add_table(4, 2, page_split="NONE")
    for row in range(4):
        cut.cell(row, 1).text = "\n".join(["칸"] * 18)
    doc.add_paragraph("뒤 표")
    small = doc.add_table(2, 2)
    small.cell(0, 0).text = "이름"
    source.write_bytes(doc.to_bytes())

    with HwpxDocument.open(source) as opened:
        first, second = opened.tables.all
        second.insert_rows(1, 80)
        for row in range(1, 81):
            second.cell(row, 0).text = f"{row}번"
        [fixed] = opened.tables.fix_page_overflow(scope="edited")
        assert fixed.element is second.element
        assert (first.treat_as_char, first.page_split) == (True, "NONE")
        assert (second.treat_as_char, second.page_split) == (False, "CELL")


def test_scope_edited_without_edits_changes_nothing(tmp_path: Path) -> None:
    with HwpxDocument.open(_read_with_a_cut_table(tmp_path)) as doc:
        assert doc.tables.fix_page_overflow(scope="edited") == ()
        assert doc.tables.all[0].treat_as_char is True


def test_scope_must_be_all_or_edited() -> None:
    from hwpx.errors import HwpxValueError

    doc = HwpxDocument.new()
    with pytest.raises(HwpxValueError) as caught:
        doc.tables.fix_page_overflow(scope="everything")
    assert caught.value.code == "table-fix-page-overflow-scope"


@pytest.mark.parametrize("previews", [0, 1, 2])
def test_a_preview_before_saving_does_not_hide_a_grown_table(tmp_path: Path, previews: int) -> None:
    """``to_bytes()`` clears the pending-edit marks but not the baseline the next save is measured
    against, so the save after a preview warns as the save without one does, and ``scope="edited"``
    still sees the table (2026-12-12 review: through 7.3.1 the warning went missing)."""

    source = tmp_path / "small.hwpx"
    doc = HwpxDocument.new()
    doc.add_table(2, 2).cell(0, 0).text = "이름"
    source.write_bytes(doc.to_bytes())
    with HwpxDocument.open(source) as opened:
        table = opened.tables.all[0]
        table.insert_rows(1, 80)
        for row in range(1, 81):
            table.cell(row, 0).text = f"{row}번"
        for _ in range(previews):
            opened.to_bytes()
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            opened.save(tmp_path / f"after-{previews}.hwpx")
    with HwpxDocument.open(source) as opened:
        table = opened.tables.all[0]
        table.insert_rows(1, 80)
        for row in range(1, 81):
            table.cell(row, 0).text = f"{row}번"
        for _ in range(previews):
            opened.to_bytes()
        assert [t.element for t in opened.tables.fix_page_overflow(scope="edited")] == [table.element]


def test_a_refused_save_leaves_the_tables_as_they_were(tmp_path: Path) -> None:
    """A save that fails while writing changes nothing in the document (2026-12-12 review: with the
    save-time fix, a refused save had already set the table to run across pages)."""

    class Broken(io.BytesIO):
        def write(self, data):  # type: ignore[override]
            raise OSError("disk full")

    doc = _filled(treat_as_char=True, page_split="NONE")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(Exception):
            doc.save(Broken())
    table = doc.tables.all[0]
    assert (table.treat_as_char, table.page_split) == (True, "NONE")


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


_HANCOM_SAVED = Path(__file__).parent / "fixtures" / "hancom_saved" / "cell_border_2x3_base.hwpx"


def _eighty_lines(doc: HwpxDocument) -> None:
    doc.tables.all[0].cell(0, 0).text = "\n".join(f"{line}줄" for line in range(80))


def test_scope_edited_after_a_save_still_fixes_what_this_session_made_too_tall(tmp_path: Path) -> None:
    """The save warns and points at ``fix_page_overflow(scope="edited")``; called after that save, it
    must still find the table (the baseline is the file as received, not the file just saved)."""

    with HwpxDocument.open(_HANCOM_SAVED) as doc:
        _eighty_lines(doc)
        with pytest.warns(UserWarning, match=r'fix_page_overflow\(scope="edited"\).*table-taller-than-page'):
            doc.save(tmp_path / "first.hwpx")
        [fixed] = doc.tables.fix_page_overflow(scope="edited")
        assert (fixed.treat_as_char, fixed.page_split) == (False, "CELL")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            doc.save(tmp_path / "second.hwpx")
    assert _taller((tmp_path / "second.hwpx").read_bytes()) == []


@pytest.mark.parametrize("previews", [0, 1, 2])
def test_a_document_hancom_saved_warns_and_fixes_the_same_after_previews(tmp_path: Path, previews: int) -> None:
    with HwpxDocument.open(_HANCOM_SAVED) as doc:
        before = [(t.treat_as_char, t.page_split) for t in doc.tables.all]
        _eighty_lines(doc)
        for _ in range(previews):
            doc.to_bytes()
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            doc.save(tmp_path / f"saved-{previews}.hwpx")
        assert [(t.treat_as_char, t.page_split) for t in doc.tables.all] == before  # the save changed nothing
    with HwpxDocument.open(_HANCOM_SAVED) as doc:
        _eighty_lines(doc)
        for _ in range(previews):
            doc.to_bytes()
        assert len(doc.tables.fix_page_overflow(scope="edited")) == 1


def test_scope_edited_on_a_document_hancom_saved_edited_three_ways(tmp_path: Path) -> None:
    """Eighty lines typed into a cell, a row set taller than the page, eighty rows put in: each is a
    table this session made too tall."""

    from hwpx.layout import lint_layout as _lint

    def rows(doc: HwpxDocument) -> None:
        table = doc.tables.all[0]
        table.insert_rows(1, 80)
        for row in range(1, 81):
            table.cell(row, 0).text = f"{row}번"

    def height(doc: HwpxDocument) -> None:
        table = doc.tables.all[0]
        table.set_row_heights([300_000] + [1_000] * (table.row_count - 1))  # the first row past an A4 page

    for change in (_eighty_lines, rows, height):
        with HwpxDocument.open(_HANCOM_SAVED) as doc:
            change(doc)
            assert [f for f in _lint(doc.to_bytes(), check_overflow=False).findings if f.code == "TABLE_TALLER_THAN_PAGE"]
            assert len(doc.tables.fix_page_overflow(scope="edited")) == 1, change.__name__


def test_a_copied_table_this_session_made_too_tall_is_fixed() -> None:
    with HwpxDocument.open(_HANCOM_SAVED) as doc:
        original = doc.tables.all[0]
        twin = original.copy_after()
        twin.cell(0, 0).text = "\n".join(f"{line}줄" for line in range(80))
        assert twin.element.get("id") != original.element.get("id")
        [fixed] = doc.tables.fix_page_overflow(scope="edited")
        assert fixed.element is twin.element


def test_changed_xml_reverted_edit_and_warning_promoted_to_error(tmp_path: Path) -> None:
    source = tmp_path / "form.hwpx"
    with HwpxDocument.new() as doc:
        doc.add_table(1, 1, treat_as_char=True).cell(0, 0).text = "short"
        doc.save(source)
    with HwpxDocument.open(source) as doc:
        table = doc.tables[0]
        cell = table.cell(0, 0)
        cell.text = _LINES
        doc.to_bytes()
        cell.text = "short"
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            doc.save(io.BytesIO())
        cell.element.find("./{*}cellSz").set("height", "140000")
        output = tmp_path / "output.hwpx"
        output.write_bytes(b"untouched")
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            with pytest.raises(UserWarning, match="table-taller-than-page"):
                doc.save(output)
        assert output.read_bytes() == b"untouched" and table.treat_as_char
        with pytest.warns(UserWarning, match="table-taller-than-page"):
            receipt = doc.save(output)
        assert any("table-taller-than-page" in item for item in receipt.notices)
        assert table.treat_as_char
        assert [t.element for t in doc.tables.fix_page_overflow(scope="edited")] == [table.element]


def test_ambiguous_table_sharing_an_old_cut_id_is_preserved() -> None:
    with HwpxDocument.new() as doc:
        old = doc.add_table(1, 1, treat_as_char=True)
        old.cell(0, 0).text = _LINES
        new = doc.add_table(1, 1, treat_as_char=True)
        new.element.set("id", old.element.get("id"))
        source = doc.to_bytes()
    with HwpxDocument.open(source) as doc:
        doc.tables[1].cell(0, 0).text = _LINES
        assert doc.tables.fix_page_overflow(scope="edited") == ()
        assert all(table.treat_as_char for table in doc.tables.all)


def test_to_bytes_warns_about_a_table_that_grew_past_the_page_and_leaves_it() -> None:
    """A server that hands bytes back never calls ``save()`` (#1062): it hears of the table all the
    same, at its own line, each time, and the save after it still warns."""

    doc = _filled(treat_as_char=True, page_split="NONE")
    table = doc.tables.all[0]
    for _ in range(2):
        with pytest.warns(UserWarning, match="table-taller-than-page") as caught:
            data = doc.to_bytes()
        assert [warning.filename for warning in caught] == [__file__]
    assert (table.treat_as_char, table.page_split) == (True, "NONE")
    assert len(_taller(data)) == 1
    with pytest.warns(UserWarning, match="table-taller-than-page"):
        doc.save(io.BytesIO())


def test_to_bytes_is_quiet_about_fixed_tables_and_sections_it_did_not_change(tmp_path: Path) -> None:
    source = _read_with_a_cut_table(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with HwpxDocument.open(source) as opened:
            opened.to_bytes()  # read cut, nothing edited
        doc = _filled(treat_as_char=True, page_split="NONE")
        assert len(doc.tables.fix_page_overflow(scope="edited")) == 1
        data = doc.to_bytes()
    assert _taller(data) == []
    reopened = HwpxDocument.open(io.BytesIO(data)).tables.all[0]
    assert (reopened.treat_as_char, reopened.page_split) == (False, "CELL")


def test_a_to_bytes_warning_promoted_to_an_error_leaves_the_document_ready_to_save() -> None:
    doc = _filled(treat_as_char=True, page_split="NONE")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(UserWarning, match="table-taller-than-page"):
            doc.to_bytes()
        doc.tables.fix_page_overflow(scope="edited")
        assert _taller(doc.to_bytes()) == []
