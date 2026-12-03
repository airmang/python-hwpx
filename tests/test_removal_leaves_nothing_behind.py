"""Removing a paragraph or table rows leaves nothing of what they held behind, and cells taken before a
structure edit stay the table's cells (#811, "편집 결과").

* A paragraph or row holding a picture took the picture out but left its image (``BinData/``) in the
  package with nothing pointing at it; Hancom drops such an image when it saves. The removal now drops it,
  as ``table.remove()`` and ``obj.remove()`` do -- an image something else still shows stays.
* A paragraph a field began in took the field's start but left its end (``hp:fieldEnd``) in the paragraph
  after it; the end goes too, as a range deleted over a field's start takes the field.
* A cell taken before ``insert_rows`` (or another structure edit) was rebuilt out from under the cell
  object: text written into it read back but was not saved. It is saved now.
"""

from __future__ import annotations

import io
import struct
import zipfile
import zlib

from hwpx import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00\x10\x20\x30")) \
        + chunk(b"IEND", b"")


def _saved(document: HwpxDocument) -> bytes:
    return document.to_bytes()


def _bin_data(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [name for name in archive.namelist() if name.startswith("BinData/")]


def _section_xml(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("Contents/section0.xml").decode("utf-8")


# -- images ----------------------------------------------------------------------------------------


def test_removing_a_paragraph_holding_a_picture_drops_its_image() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("앞")
    picture = document.add_picture(_png(), "png")

    picture.paragraph.remove()

    assert _bin_data(_saved(document)) == []
    assert document.media.images == ()


def test_an_image_another_picture_still_shows_stays() -> None:
    document = HwpxDocument.new()
    item = document.media.add_image(_png(), "png")
    document.add_paragraph("머리")  # a new document's first line takes the first paragraph added
    first = document.add_paragraph("하나")
    first.add_picture(item)
    document.add_paragraph("둘").add_picture(item)

    first.remove()

    assert _bin_data(_saved(document)) == ["BinData/BIN0001.png"]


def test_an_unused_image_the_paragraph_did_not_show_stays() -> None:
    document = HwpxDocument.new()
    document.media.add_image(_png(), "png")  # nothing shows it; remove_unused_images() is the way to drop it
    document.add_paragraph("머리")
    paragraph = document.add_paragraph("글만")

    paragraph.remove()

    assert _bin_data(_saved(document)) == ["BinData/BIN0001.png"]


def test_deleting_a_row_holding_a_picture_drops_its_image() -> None:
    document = HwpxDocument.new()
    table = document.add_table(2, 1)
    table.cell(1, 0).paragraphs[0].add_picture(document.media.add_image(_png(), "png"))
    assert _bin_data(_saved(document)) == ["BinData/BIN0001.png"]

    table.delete_rows(1)

    assert _bin_data(_saved(document)) == []


def test_deleting_a_column_drops_its_image_but_not_one_a_kept_cell_shows() -> None:
    document = HwpxDocument.new()
    table = document.add_table(1, 3)
    item = document.media.add_image(_png(), "png")
    table.cell(0, 0).paragraphs[0].add_picture(item)
    table.cell(0, 2).paragraphs[0].add_picture(item)

    document.tables.delete_columns(table, 0)

    assert _bin_data(_saved(document)) == ["BinData/BIN0001.png"]
    document.tables.delete_columns(document.tables[0], 1)  # the column that held the other picture
    assert _bin_data(_saved(document)) == []


# -- fields ----------------------------------------------------------------------------------------


def _field_over_two_paragraphs() -> tuple[HwpxDocument, object, object]:
    document = HwpxDocument.new()
    start = document.add_paragraph("시작")
    after = document.add_paragraph("끝")
    document.fields.add("이름", paragraph=start)
    end = next(start.element.iter(f"{HP}fieldEnd"))
    control = end.getparent()
    control.getparent().remove(control)  # the field now ends in the next paragraph, as a field over two does
    after.element.find(f"{HP}run").insert(0, control)
    return document, start, after


def test_removing_the_paragraph_a_field_began_in_drops_its_end() -> None:
    document, start, after = _field_over_two_paragraphs()

    start.remove()

    xml = _section_xml(_saved(document))
    assert "<hp:fieldBegin" not in xml
    assert "<hp:fieldEnd" not in xml
    assert after.text == "끝"
    assert document.fields.all == ()


def test_removing_a_paragraph_keeps_the_fields_it_did_not_begin() -> None:
    document, start, after = _field_over_two_paragraphs()
    other = document.add_paragraph("다른")
    document.fields.add("남는", paragraph=other)
    document.add_paragraph("뒤").remove()

    xml = _section_xml(_saved(document))
    assert xml.count("<hp:fieldBegin") == xml.count("<hp:fieldEnd") == 2
    assert [field.name for field in document.fields.all] == ["이름", "남는"]


# -- cells taken before a structure edit -----------------------------------------------------------


def _grid(table) -> list[list[str]]:
    return [[table.cell(row, col).text for col in range(table.column_count)] for row in range(table.row_count)]


def _reopened_grid(document: HwpxDocument) -> list[list[str]]:
    return _grid(HwpxDocument.open(io.BytesIO(_saved(document))).tables[0])


def test_text_written_into_a_cell_taken_before_insert_rows_is_saved() -> None:
    document = HwpxDocument.new()
    table = document.add_table(2, 2)
    cell = table.cell(1, 1)

    table.insert_rows(0, 1)
    cell.text = "새 글"

    assert _grid(table) == _reopened_grid(document) == [["", ""], ["", ""], ["", "새 글"]]


def test_a_paragraph_taken_before_the_edit_stays_in_the_document() -> None:
    document = HwpxDocument.new()
    table = document.add_table(2, 2)
    paragraph = table.cell(0, 1).paragraphs[0]

    table.insert_columns(0, 1)
    paragraph.text = "문단"

    assert _reopened_grid(document) == [["", "", "문단"], ["", "", ""]]


def test_a_copied_row_leaves_the_cell_taken_before_on_the_original() -> None:
    document = HwpxDocument.new()
    table = document.add_table(2, 1)
    table.cell(1, 0).text = "원래"
    cell = table.cell(1, 0)

    table.insert_rows(1, 1, copy_content=True)
    cell.text = "고침"

    assert _reopened_grid(document) == [[""], ["고침"], ["원래"]]


def test_cells_taken_before_a_split_or_delete_keep_writing_where_they_stand() -> None:
    document = HwpxDocument.new()
    table = document.add_table(2, 2)
    kept, split = table.cell(1, 1), table.cell(0, 0)

    table.delete_rows(0)  # the row of *split* goes: writing into it changes nothing saved
    kept.text = "남음"
    split.text = "지운 행"
    table.split_cell(0, 1, cols=2)
    kept.text = "나눔"

    assert _reopened_grid(document) == [["", "나눔", ""]]
