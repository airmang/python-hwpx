# SPDX-License-Identifier: Apache-2.0
"""``paragraph_patch`` on the index of a paragraph that only holds a table (#903).

Its chunk in :func:`hwpx.patch.paragraph_chunks` stops at the first cell paragraph's end, so it shows
that cell's text; writing to the index used to put the text above the table instead of into the cell.
"""

from __future__ import annotations

from hwpx import HwpxDocument
from hwpx.patch import paragraph_chunks, paragraph_patch
from hwpx.table_patch import section_parts, table_text


def _document() -> bytes:
    document = HwpxDocument.new()
    document.add_paragraph("앞 합성 문단")
    table = document.add_table(1, 2)
    table.cell(0, 0).text = "첫 칸"
    table.cell(0, 1).text = "둘째 칸"
    document.add_paragraph("뒤 합성 문단")
    return document.to_bytes()


def test_the_chunks_keep_their_order_and_numbering() -> None:
    _path, section = next(iter(section_parts(_document()).items()))
    assert [table_text(chunk).strip() for chunk in paragraph_chunks(section)] == [
        "앞 합성 문단", "첫 칸", "둘째 칸", "뒤 합성 문단",
    ]


def test_the_index_of_a_paragraph_that_only_holds_a_table_is_skipped() -> None:
    source = _document()
    path, _section = next(iter(section_parts(source).items()))
    result = paragraph_patch(source, [{"section_path": path, "paragraph_index": 1, "text": "새 글"}])
    assert result.applied == ()
    assert [item.reason for item in result.skipped] == [
        "paragraph holds a table or text box and has no text of its own; patch its cells with hwpx.table_patch"
    ]
    assert result.data == source


def test_the_other_indexes_still_patch() -> None:
    source = _document()
    path, _section = next(iter(section_parts(source).items()))
    result = paragraph_patch(
        source,
        [
            {"section_path": path, "paragraph_index": 0, "text": "바뀐 앞"},
            {"section_path": path, "paragraph_index": 2, "text": "바뀐 칸"},
            {"section_path": path, "paragraph_index": 3, "text": "바뀐 뒤"},
        ],
    )
    assert [item.original_text for item in result.applied] == ["앞 합성 문단", "둘째 칸", "뒤 합성 문단"]
    text = HwpxDocument.open(result.data).text.plain()
    assert "바뀐 앞" in text and "바뀐 칸" in text and "바뀐 뒤" in text and "첫 칸" in text
