"""A paragraph object taken from a memo before it is attached keeps writing into the document (#807).

Attaching folds a memo-group memo into its MEMO field. The field took copies of the memo's paragraphs,
so an edit through a paragraph object taken before was neither shown nor saved, and nothing said so.
"""

from __future__ import annotations

from hwpx import HwpxDocument


def _saved_memo_texts(document: HwpxDocument) -> list[str]:
    return [memo.text for memo in HwpxDocument.open(document.to_bytes()).notes.memos]


def test_an_edit_through_a_paragraph_taken_before_attach_is_saved() -> None:
    document = HwpxDocument.new()
    host = document.add_paragraph("메모를 걸 합성 문단")
    memo = document.notes.add_memo("처음 합성 메모")
    paragraph = memo.paragraphs[0]
    document.notes.attach(host, memo)

    paragraph.text = "걸기 전에 얻은 객체로 고친 글"

    assert [item.text for item in document.notes.memos] == ["걸기 전에 얻은 객체로 고친 글"]
    assert _saved_memo_texts(document) == ["걸기 전에 얻은 객체로 고친 글"]


def test_the_memo_object_itself_still_writes_after_attach() -> None:
    document = HwpxDocument.new()
    host = document.add_paragraph("메모를 걸 합성 문단")
    memo = document.notes.add_memo("처음 합성 메모")
    document.notes.attach(host, memo)
    memo.text = "메모 객체로 고친 글"
    assert _saved_memo_texts(document) == ["메모 객체로 고친 글"]


def test_attaching_one_memo_does_not_take_another_memos_text() -> None:
    document = HwpxDocument.new()
    first = document.notes.add_memo("첫째 합성 메모")
    second = document.notes.add_memo("둘째 합성 메모")
    document.notes.attach(document.add_paragraph("가"), first)
    document.notes.attach(document.add_paragraph("나"), second)
    assert sorted(_saved_memo_texts(document)) == ["둘째 합성 메모", "첫째 합성 메모"]
