"""``doc.notes.attach`` refuses a removed memo (#807): it came back as a field naming nothing.

A memo of another document that is not anchored is moved in, as before
(``test_a_memo_anchored_through_another_document_does_not_reach_a_memo_of_its_own_document``).
"""

from __future__ import annotations

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxError


def test_a_removed_memo_is_not_attached_again() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("합성 문단")
    memo = document.notes.add_memo("합성 메모", paragraph=paragraph)
    other = document.add_paragraph("다른 합성 문단")
    memo.remove()
    before = document.to_bytes()
    with pytest.raises(HwpxError) as excinfo:
        document.notes.attach(other, memo)
    assert excinfo.value.code == "note-memo-removed" and excinfo.value.suggestion
    assert document.to_bytes() == before


def test_a_memo_of_this_document_is_attached() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("합성 문단")
    memo = document.notes.add_memo("합성 메모")
    document.notes.attach(paragraph, memo)
    assert [m.text for m in HwpxDocument.open(document.to_bytes()).notes.memos] == ["합성 메모"]


def test_a_memo_anchored_in_another_document_is_refused() -> None:
    source, target = HwpxDocument.new(), HwpxDocument.new()
    memo = source.notes.add_memo("합성 메모", paragraph=source.paragraphs[0])
    before_source, before_target = source.to_bytes(), target.to_bytes()
    with pytest.raises(HwpxError) as excinfo:
        target.notes.attach(target.paragraphs[0], memo)
    assert excinfo.value.code == "note-memo-other-document" and excinfo.value.suggestion
    assert (source.to_bytes(), target.to_bytes()) == (before_source, before_target)


def test_a_memo_anchored_in_this_document_is_not_refused_as_another_documents() -> None:
    document = HwpxDocument.new()
    memo = document.notes.add_memo("합성 메모", paragraph=document.paragraphs[0])
    other = document.add_paragraph("다른 합성 문단")
    document.notes.attach(other, memo)
