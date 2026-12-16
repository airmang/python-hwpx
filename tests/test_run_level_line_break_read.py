# SPDX-License-Identifier: Apache-2.0
"""A line break written beside ``hp:t`` reads as one on every path (#1000).

``<hp:run><hp:t>가</hp:t><hp:lineBreak/><hp:t>나</hp:t></hp:run>`` is valid (DEV-017) and is what
some writers other than Hancom put. ``paragraph.text`` dropped the break, so ``cell.text``, the
table map, the text blocks and the search read "가나" while ``export_text`` and ``TextExtractor``
read "가\\n나".
"""

from __future__ import annotations

import io
import zipfile

import pytest

from hwpx import HwpxDocument
from hwpx.tools.exporter import export_text, table_grid_text
from hwpx.tools.table_navigation import get_table_map
from hwpx.tools.text_extractor import TextExtractor


def _source() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("본문첫줄ZZ둘째줄")
    doc.add_table(1, 1).cell(0, 0).text = "가QQ나"
    made = zipfile.ZipFile(io.BytesIO(doc.to_bytes()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for info in made.infolist():
            data = made.read(info.filename)
            if info.filename == "Contents/section0.xml":
                xml = data.decode()
                assert "<hp:t>가QQ나</hp:t>" in xml and "<hp:t>본문첫줄ZZ둘째줄</hp:t>" in xml
                xml = xml.replace("<hp:t>가QQ나</hp:t>", "<hp:t>가</hp:t><hp:lineBreak/><hp:t>나</hp:t>")
                xml = xml.replace("<hp:t>본문첫줄ZZ둘째줄</hp:t>", "<hp:t>본문첫줄</hp:t><hp:lineBreak/><hp:t>둘째줄</hp:t>")
                data = xml.encode()
            target.writestr(info, data)
    return out.getvalue()


@pytest.fixture()
def doc() -> HwpxDocument:
    return HwpxDocument.open(io.BytesIO(_source()))


def _section_xml(document: HwpxDocument) -> str:
    return zipfile.ZipFile(io.BytesIO(document.to_bytes())).read("Contents/section0.xml").decode()


def _body(document: HwpxDocument):
    return next(p for p in document.paragraphs if "본문첫줄" in p.text)


def test_every_reading_gives_the_line_break(doc: HwpxDocument, tmp_path) -> None:
    cell = doc.tables[0].cell(0, 0)
    assert cell.text == "가\n나"
    assert cell.paragraphs[0].text == "가\n나"
    assert _body(doc).text == "본문첫줄\n둘째줄"
    assert "".join(run.text for run in _body(doc).runs) == "본문첫줄\n둘째줄"
    assert get_table_map(doc)["tables"][0]["cells"][0]["text"] == "가\n나"
    assert table_grid_text(doc.tables[0])[0][0] == "가\n나"
    assert export_text(doc) == "본문첫줄\n둘째줄\n가\n나"
    path = tmp_path / "run_level_break.hwpx"
    path.write_bytes(_source())
    with TextExtractor(str(path)) as extractor:
        assert extractor.extract_text() == "본문첫줄\n둘째줄\n가\n나"


def test_reading_changes_nothing_in_the_file(doc: HwpxDocument) -> None:
    before = zipfile.ZipFile(io.BytesIO(_source())).read("Contents/section0.xml").decode()
    assert doc.tables[0].cell(0, 0).text and _body(doc).text
    assert _section_xml(doc).count("<hp:lineBreak/>") == before.count("<hp:lineBreak/>") == 2


def test_writing_back_the_text_that_was_read_keeps_the_break(doc: HwpxDocument) -> None:
    cell = doc.tables[0].cell(0, 0)
    cell.text = cell.text
    _body(doc).text = _body(doc).text
    reopened = HwpxDocument.open(io.BytesIO(doc.to_bytes()))
    assert reopened.tables[0].cell(0, 0).text == "가\n나"
    assert _body(reopened).text == "본문첫줄\n둘째줄"


@pytest.mark.parametrize("options", [{}, {"split_paragraphs": True}, {"preserve_format": False}])
def test_a_cell_reads_back_the_text_it_is_given(doc: HwpxDocument, options: dict) -> None:
    cell = doc.tables[0].cell(0, 0)
    cell.set_text("가\n다", **options)
    assert cell.text == "가\n다"
    assert HwpxDocument.open(io.BytesIO(doc.to_bytes())).tables[0].cell(0, 0).text == "가\n다"


def test_a_paragraph_reads_back_the_text_it_is_given(doc: HwpxDocument) -> None:
    paragraph = _body(doc)
    paragraph.text = "본문첫줄\n둘째줄!"
    assert paragraph.text == "본문첫줄\n둘째줄!"
    paragraph.text = "전혀 다른 글"
    assert paragraph.text == "전혀 다른 글"
    assert "본문첫줄" not in _section_xml(doc)


def test_replace_and_find_count_the_break_as_one_character(doc: HwpxDocument) -> None:
    assert doc.text.replace("둘째줄", "셋째") == 1
    assert _body(doc).text == "본문첫줄\n셋째"
    assert len(list(doc.text.find("셋째"))) == 1


def test_an_edit_inside_one_text_node_leaves_the_break(doc: HwpxDocument) -> None:
    paragraph = _body(doc)
    paragraph.set_text_preserving_runs("본문첫줄\n둘째날")
    assert paragraph.text == "본문첫줄\n둘째날"
    assert "<hp:t>본문첫줄</hp:t><hp:lineBreak/><hp:t>둘째날</hp:t>" in _section_xml(doc)


def test_a_range_counts_the_break_as_one_character(doc: HwpxDocument) -> None:
    paragraph = _body(doc)
    paragraph.delete_range(4, 5)
    assert paragraph.text == "본문첫줄둘째줄"
    assert "<hp:lineBreak/>" not in _section_xml(doc).split("<hp:tbl", 1)[0]


def test_the_form_hancom_writes_reads_as_before() -> None:
    made = HwpxDocument.new()
    made.add_paragraph("첫줄\n둘째줄")
    made.add_table(1, 1).cell(0, 0).text = "가\n나"
    doc = HwpxDocument.open(io.BytesIO(made.to_bytes()))
    assert "<hp:t>가<hp:lineBreak/>나</hp:t>" in _section_xml(doc)
    assert doc.tables[0].cell(0, 0).text == "가\n나"
    assert next(p for p in doc.paragraphs if "첫줄" in p.text).text == "첫줄\n둘째줄"
