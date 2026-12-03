"""Calls from #807 that failed half-way or with an untyped error now refuse first, with a code.

Each refusal leaves the document byte-for-byte as it was.
"""

from __future__ import annotations

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.tools.document_merge import insert_document


def _refused(call, document: HwpxDocument, code: str) -> HwpxError:
    before = document.to_bytes()
    with pytest.raises(HwpxError) as excinfo:
        call()
    assert excinfo.value.code == code
    assert excinfo.value.suggestion
    assert document.to_bytes() == before
    return excinfo.value


@pytest.mark.parametrize("text", ["x\ud800", "\udfff", "앞\ud83d뒤"])
def test_an_unpaired_surrogate_keeps_the_old_text(text: str) -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("옛 글")

    def assign() -> None:
        paragraph.text = text

    error = _refused(assign, document, "text-invalid-xml-character")
    assert error.context["character"].startswith("U+D")
    assert paragraph.text == "옛 글"
    assert HwpxDocument.open(document.to_bytes()).paragraphs[-1].text == "옛 글"


def test_a_new_paragraph_with_an_unpaired_surrogate_is_not_made() -> None:
    document = HwpxDocument.new()
    _refused(lambda: document.add_paragraph("x\ud800"), document, "text-invalid-xml-character")


def test_a_paired_character_outside_the_bmp_is_written() -> None:
    document = HwpxDocument.new()
    document.add_paragraph("웃음 \U0001F600")
    assert HwpxDocument.open(document.to_bytes()).paragraphs[-1].text == "웃음 \U0001F600"


def test_control_characters_are_still_removed_not_refused() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("a\x01b")
    assert paragraph.text == "ab"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"para_pr_id_ref": 9999}, "style-para-pr-missing"),
        ({"para_pr_id_ref": "없음"}, "style-para-pr-missing"),
        ({"para_pr_id_ref": 1.5}, "style-para-pr-missing"),
    ],
)
def test_a_shape_id_the_header_lacks_is_refused(kwargs: dict, code: str) -> None:
    document = HwpxDocument.new()
    _refused(lambda: document.add_paragraph("x", **kwargs), document, code)


def test_a_shape_id_the_header_has_is_used() -> None:
    document = HwpxDocument.new()
    para_pr = next(iter(document.styles.paragraph_properties))
    char_pr = next(iter(document.styles.char_properties))
    paragraph = document.add_paragraph("x", para_pr_id_ref=para_pr, char_pr_id_ref=int(char_pr))
    assert paragraph.element.get("paraPrIDRef") == para_pr


@pytest.mark.parametrize("face", ["bad\x01name", "x\ud800"])
def test_a_header_font_name_xml_cannot_hold_is_refused(face: str) -> None:
    document = HwpxDocument.new()
    document.page.set_header(text="머리")
    content = [{"align": "LEFT", "children": [{"type": "run", "text": "a", "font": face}]}]
    _refused(lambda: document.page.set_header(content=content), document, "style-font-face-invalid")


@pytest.mark.parametrize("index", [1.5, "0", True, None])
def test_a_merge_place_that_is_not_an_int_is_refused(index: object) -> None:
    target = HwpxDocument.new()
    target.add_paragraph("a1")
    source = HwpxDocument.new()
    source.add_paragraph("b1")
    _refused(lambda: insert_document(target, source, after_paragraph_index=index), target,
             "document-merge-index-type")
