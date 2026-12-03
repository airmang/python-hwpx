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
