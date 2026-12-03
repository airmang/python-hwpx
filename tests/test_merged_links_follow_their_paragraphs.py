"""Links inside merged content still name their paragraphs (#807).

A cross reference and the entries of a table of contents name a heading by its paragraph id
(``?#<id>;``). Merging gives the copied paragraphs fresh ids -- twice: once when they are made and once
when the section takes them in -- and the links kept naming ids the document no longer had.
"""

from __future__ import annotations

import re

import pytest

from hwpx import HwpxDocument
from hwpx.tools.document_merge import append_document, insert_document

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
LINK = re.compile(r"\?#(\d+)")


def _source() -> HwpxDocument:
    document = HwpxDocument.new()
    document.add_heading("합성 1장", level=1)
    document.add_paragraph("합성 본문", style="본문")
    second = document.add_heading("합성 2장", level=1)
    holder = document.add_paragraph("참조: ")
    document.refs.add_cross_reference(second, paragraph=holder)
    document.refs.add_table_of_contents()
    return HwpxDocument.open(document.to_bytes())


def _links(document: HwpxDocument) -> list[str]:
    return [found for section in document.oxml.sections for param in section.element.iter(f"{HP}stringParam")
            for found in LINK.findall(param.text or "")]


def _texts_by_id(document: HwpxDocument) -> dict[str, str]:
    texts = {}
    for section in document.oxml.sections:
        for paragraph in section.element.iter(f"{HP}p"):
            texts[paragraph.get("id")] = "".join(node.text or "" for node in paragraph.iter(f"{HP}t"))
    return texts


def _linked_texts(document: HwpxDocument) -> list[str]:
    texts = _texts_by_id(document)
    return [texts[found] for found in _links(document)]


@pytest.mark.parametrize("target_kind", ["new", "same source"])
@pytest.mark.parametrize("how", ["insert", "append"])
def test_every_link_names_the_heading_it_named(target_kind: str, how: str) -> None:
    source = _source()
    expected = sorted(_linked_texts(source))
    target = HwpxDocument.new() if target_kind == "new" else _source()
    before = sorted(_linked_texts(target)) if target_kind != "new" else []
    if how == "insert":
        insert_document(target, source, after_paragraph_index=len(target.sections[0].paragraphs) - 1)
    else:
        append_document(target, source)
    merged = HwpxDocument.open(target.to_bytes())
    texts = _texts_by_id(merged)
    assert all(found in texts for found in _links(merged))
    assert sorted(_linked_texts(merged)) == sorted(before + expected)
