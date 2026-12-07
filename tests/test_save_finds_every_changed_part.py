# SPDX-License-Identifier: Apache-2.0
"""A save writes every part whose tree changed, whoever changed it.

The API marks the part it edits; an edit made straight on ``.element`` (or on any ``lxml`` element of a
part) marks nothing. The save compares each part's tree with what the package holds for it and writes
the ones that differ (#862), before its own normalizations, so a part nobody touched keeps its bytes."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from hwpx import HwpxDocument

FIXTURES = Path(__file__).parent / "fixtures" / "hancom_saved"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"


def _reopen(doc: HwpxDocument) -> HwpxDocument:
    return HwpxDocument.open(io.BytesIO(doc.to_bytes()))


def _new(text: str = "before") -> HwpxDocument:
    doc = HwpxDocument.new()
    doc.add_paragraph(text)
    return _reopen(doc)


def test_an_edit_on_a_paragraph_element_is_saved() -> None:
    doc = _new()
    node = next(doc.paragraphs[-1].element.iter("{*}t"))
    node.text = "after"
    assert not doc.sections[0].dirty
    assert _reopen(doc).paragraphs[-1].text == "after"


def test_an_edit_on_the_header_element_is_saved() -> None:
    doc = _new()
    header = doc._root.headers[0]
    char_pr = next(header.element.iter(f"{HH}charPr"))
    char_pr.set("height", "2345")
    again = _reopen(doc)
    assert next(again._root.headers[0].element.iter(f"{HH}charPr")).get("height") == "2345"


def test_an_edit_after_a_save_is_saved_by_the_next_one() -> None:
    doc = _new()
    paragraph = doc.paragraphs[-1]
    doc.to_bytes()
    next(paragraph.element.iter("{*}t")).text = "second"
    assert _reopen(doc).paragraphs[-1].text == "second"


@pytest.mark.parametrize("name", ["hancom2024_memo_fields.hwpx", "pages_empty_paragraph_picture_down_1600.hwpx"])
def test_an_untouched_document_marks_no_part(name: str) -> None:
    from hwpx._checkpoint import _parts
    from hwpx._document.persistence import _mark_changed_parts

    doc = HwpxDocument.open(FIXTURES / name)
    for _ in range(2):  # right after opening, and after a save
        _mark_changed_parts(doc._root, doc._package)
        assert [part.part_name for part in _parts(doc._root) if part.dirty] == []
        doc.to_bytes()


def test_only_the_changed_section_is_written() -> None:
    doc = HwpxDocument.new()
    doc.add_paragraph("one")
    doc.add_section().paragraphs[0].text = "two"
    doc = _reopen(doc)
    before = zipfile.ZipFile(io.BytesIO(doc.to_bytes()))
    next(doc.sections[1].paragraphs[0].element.iter("{*}t")).text = "changed"
    after = zipfile.ZipFile(io.BytesIO(doc.to_bytes()))
    changed = {name for name in after.namelist() if after.read(name) != before.read(name)}
    assert changed == {doc.sections[1].part_name}
