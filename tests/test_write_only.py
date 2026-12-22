# SPDX-License-Identifier: Apache-2.0
"""``hwpx.write_only``: a report written as text is the one an ordinary document writes (#1049)."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any, Iterator

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.write_only import WriteOnlyCell, WriteOnlyDocument

TEXTS = ["", "a & b <c> \"d\"", "탭\t두\n줄", " 앞뒤 ", "\x01제어 문자", "]]>"]


def _part(data: bytes, name: str) -> str:
    return zipfile.ZipFile(io.BytesIO(data)).read(name).decode("utf-8")


def _body(data: bytes) -> str:
    """The section without the random ids of its paragraphs and tables."""

    return re.sub(r'(<hp:(?:p|tbl)) id="\d+"', r"\1", _part(data, "Contents/section0.xml"))


def _same(ordinary: HwpxDocument, written: WriteOnlyDocument) -> None:
    left, right = ordinary.to_bytes(), written.to_bytes()
    assert _body(left) == _body(right)
    assert _part(left, "Contents/header.xml") == _part(right, "Contents/header.xml")


def _tables(document: HwpxDocument) -> list[Any]:
    return [table for paragraph in document.paragraphs for table in paragraph.tables]


def test_paragraphs_are_those_of_an_ordinary_document() -> None:
    ordinary, written = HwpxDocument.new(), WriteOnlyDocument()
    bold = ordinary.styles.ensure_run(bold=True)
    assert written.base.styles.ensure_run(bold=True) == bold

    ordinary.add_heading("제목 & 1", 1)
    written.add_heading("제목 & 1", 1)
    for text in TEXTS:
        ordinary.add_paragraph(text, inherit_style=False)
        written.add_paragraph(text)
    ordinary.add_paragraph("개요", style="개요 2", inherit_style=False)
    written.add_paragraph("개요", style="개요 2")
    ordinary.add_paragraph("굵게", char_pr_id_ref=bold, inherit_style=False)
    written.add_paragraph("굵게", char_pr_id_ref=bold)
    ordinary.add_heading("둘째", 3)
    written.add_heading("둘째", 3)
    ordinary.add_paragraph("새 쪽", inherit_style=False).page_break = True
    written.add_paragraph("새 쪽", page_break=True)
    _same(ordinary, written)


@pytest.mark.parametrize("header_rows", [0, 2])
@pytest.mark.parametrize("treat_as_char", [False, True])
def test_a_table_is_that_of_an_ordinary_document(header_rows: int, treat_as_char: bool) -> None:
    rows = [[TEXTS[(row + column) % len(TEXTS)] for column in range(3)] for row in range(5)]
    ordinary, written = HwpxDocument.new(), WriteOnlyDocument()
    for _ in range(2):  # the second is numbered after the first
        table = ordinary.add_table(5, 3, treat_as_char=treat_as_char, header_rows=header_rows, page_split="TABLE")
        for row, values in zip(table.rows, rows):
            for cell, value in zip(row.cells, values):
                cell.text = value
        written.add_table((row for row in rows), treat_as_char=treat_as_char, header_rows=header_rows, page_split="TABLE")
    _same(ordinary, written)


def test_merged_cells_are_those_of_an_ordinary_document() -> None:
    ordinary, written = HwpxDocument.new(), WriteOnlyDocument()
    table = ordinary.add_table(3, 3, treat_as_char=False)
    for row, column, text in ((0, 0, "가로"), (1, 0, "세로"), (2, 2, "끝")):
        table.cell(row, column).text = text
    table.merge_cells("A1:B1")
    table.merge_cells("A2:A3")
    written.add_table([
        [WriteOnlyCell("가로", col_span=2), ""],
        [WriteOnlyCell("세로", row_span=2), "", ""],
        ["", "끝"],
    ])
    _same(ordinary, written)


def test_cell_formats_and_column_widths_read_back() -> None:
    written = WriteOnlyDocument()
    styles = written.base.styles
    bold = styles.ensure_run(bold=True)
    right = styles.ensure_paragraph_format(alignment="RIGHT")
    shaded = styles.ensure_border_fill(fill_color="#DDDDDD")
    written.add_table(
        [[WriteOnlyCell("값", char_pr_id_ref=bold, para_pr_id_ref=right, border_fill_id_ref=shaded,
                        vertical_alignment="TOP"), "b"]],
        column_widths=[9000, 21000],
    )
    document = HwpxDocument.open(written.to_bytes())
    table = _tables(document)[0]
    cell = table.cell(0, 0)
    assert (cell.width, table.cell(0, 1).width) == (9000, 21000)
    assert cell.vertical_alignment == "TOP"
    assert cell.element.get("borderFillIDRef") == str(shaded)
    assert cell.paragraphs[0].runs[0].bold
    assert cell.paragraphs[0].alignment == "RIGHT"


def test_a_line_break_typed_as_cr_is_a_line_break() -> None:
    written = WriteOnlyDocument()
    written.add_table([["한\r두\r\n세"]])
    assert _tables(HwpxDocument.open(written.to_bytes()))[0].cell(0, 0).text == "한\n두\n세"


def test_the_report_goes_after_what_the_base_holds() -> None:
    base = HwpxDocument.new()
    base.add_paragraph("표지")
    base.add_table(1, 1).cell(0, 0).text = "앞 표"
    base.page.set_header(text="머리말")
    written = WriteOnlyDocument(HwpxDocument.open(base.to_bytes()))
    written.add_paragraph("본문")
    written.add_table([["뒤 표"]])
    document = HwpxDocument.open(written.to_bytes())
    assert [paragraph.text for paragraph in document.paragraphs if paragraph.text] == ["표지", "본문"]
    tables = _tables(document)
    assert [table.cell(0, 0).text for table in tables] == ["앞 표", "뒤 표"]
    assert [table.element.get("zOrder") for table in tables] == ["0", "1"]
    assert "머리말" in _part(written.to_bytes(), "Contents/section0.xml")


def test_a_base_that_names_the_namespace_otherwise() -> None:
    data = HwpxDocument.new().to_bytes()
    source, target = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(target, "w") as out:
        for info in source.infolist():
            payload = source.read(info)
            if info.filename == "Contents/section0.xml":
                payload = payload.replace(b"<hp:", b"<q:").replace(b"</hp:", b"</q:").replace(b"xmlns:hp=", b"xmlns:q=")
            out.writestr(info, payload)
    written = WriteOnlyDocument(HwpxDocument.open(target.getvalue()))
    written.add_paragraph("첫 줄")
    written.add_table([["칸"]])
    document = HwpxDocument.open(written.to_bytes())
    assert document.paragraphs[1].text == "첫 줄"
    assert _tables(document)[0].cell(0, 0).text == "칸"


def test_the_same_seed_writes_the_same_bytes() -> None:
    from datetime import datetime, timezone

    def make() -> bytes:
        written = WriteOnlyDocument(HwpxDocument.new(seed=7, now=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        written.add_heading("제목")
        written.add_table([["a", "b"]])
        return written.to_bytes()

    assert make() == make()


def _broken() -> "Iterator[list[str]]":
    yield ["a", "b"]
    raise RuntimeError("the data source failed")


@pytest.mark.parametrize(("rows", "options", "code"), [
    ([], {}, "table-size-invalid"),
    ([[]], {}, "write-only-row-size"),
    ([["a", "b"], ["c"]], {}, "write-only-row-size"),
    ([["a"], ["b", "c"]], {}, "write-only-row-size"),
    ([["a", WriteOnlyCell("b", row_span=2)], ["c", "d"]], {}, "write-only-row-size"),
    ([[WriteOnlyCell("a", row_span=2), "b"]], {}, "write-only-row-size"),
    ([[WriteOnlyCell("a", col_span=2)]], {}, "write-only-row-size"),
    ([[WriteOnlyCell("a", col_span=0)]], {}, "write-only-row-size"),
    ([["a", 1]], {}, "write-only-cell-type"),
    (["ab"], {}, "write-only-row-type"),
    ([[WriteOnlyCell(3)]], {}, "paragraph-text-invalid-type"),  # type: ignore[arg-type]
    ([["a\ud800"]], {}, "text-invalid-xml-character"),
    ([[WriteOnlyCell("a", char_pr_id_ref=999)]], {}, "write-only-definition-missing"),
    ([[WriteOnlyCell("a", vertical_alignment="MIDDLE")]], {}, "write-only-cell-alignment"),
    ([["a"]], {"header_rows": 2}, "table-header-rows-value"),
    ([[WriteOnlyCell("a", row_span=2), "b"], ["c"]], {"header_rows": 1}, "table-header-rows-value"),
    ([["a"]], {"page_split": "ROW"}, "table-page-split-value"),
    ([["a"]], {"treat_as_char": 1}, "table-treat-as-char-value"),
    ([["a"]], {"width": 100, "column_widths": [100]}, "table-width-value"),
    ([["a"]], {"column_widths": [-1]}, "table-width-value"),
    ([["a"]], {"border_fill_id_ref": 999}, "write-only-definition-missing"),
])
def test_a_refused_table_adds_nothing(rows: Any, options: dict[str, Any], code: str) -> None:
    written = WriteOnlyDocument()
    written.add_paragraph("앞")
    written.add_table([["표"]])
    before = _body(written.to_bytes())
    with pytest.raises(HwpxError) as refused:
        written.add_table(rows, **options)
    assert refused.value.code == code
    assert _body(written.to_bytes()) == before


def test_rows_that_fail_half_way_add_nothing() -> None:
    written = WriteOnlyDocument()
    before = _body(written.to_bytes())
    with pytest.raises(RuntimeError):
        written.add_table(_broken())
    assert "<hp:tbl" not in _body(written.to_bytes())
    assert _body(written.to_bytes()) == before


def test_a_definition_removed_from_the_base_refuses_the_save(tmp_path: Path) -> None:
    written = WriteOnlyDocument()
    written.add_paragraph("앞")
    bold = written.base.styles.ensure_run(bold=True, size=31)
    written.add_paragraph("굵게", char_pr_id_ref=bold)
    written.base.styles.remove_unused_definitions()
    target = tmp_path / "report.hwpx"
    target.write_bytes(b"kept")
    with pytest.raises(HwpxError) as refused:
        written.save(target)
    assert refused.value.code == "write-only-definition-missing"
    assert target.read_bytes() == b"kept"


def test_save_writes_a_path_or_a_stream_and_can_go_on(tmp_path: Path) -> None:
    written = WriteOnlyDocument()
    written.add_paragraph("하나")
    written.save(tmp_path / "report.hwpx")
    written.add_paragraph("둘")
    stream = io.BytesIO()
    written.save(stream)
    assert [p.text for p in HwpxDocument.open(tmp_path / "report.hwpx").paragraphs] == ["하나"]
    assert [p.text for p in HwpxDocument.open(stream.getvalue()).paragraphs] == ["하나", "둘"]


def test_the_base_must_be_a_document() -> None:
    with pytest.raises(HwpxError) as refused:
        WriteOnlyDocument("report.hwpx")  # type: ignore[arg-type]
    assert refused.value.code == "write-only-base-type"
