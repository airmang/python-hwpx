"""A memo anchor copied with ``section.insert_paragraphs`` gets a memo of its own (#807).

``paragraph.insert_after()`` and ``note.copy_to()`` already gave a copied memo its own number, z-order
and id; ``insert_paragraphs`` kept the original's, and Hancom takes two memos of one number for one.
"""

from __future__ import annotations

from collections import Counter

from hwpx import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _memo_keys(document: HwpxDocument) -> list[tuple[str, str, str]]:
    keys = []
    for section in document.oxml.sections:
        for begin in section.element.iter(f"{HP}fieldBegin"):
            if begin.get("type") != "MEMO":
                continue
            params = {param.get("name"): param.text or "" for param in begin.iter() if param.get("name")}
            keys.append((params.get("ID", ""), params.get("Number", ""), begin.get("zorder", "")))
    return keys


def _copied(times: int) -> HwpxDocument:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("메모가 붙은 합성 문단")
    document.notes.add_memo("합성 메모", paragraph=paragraph)
    section = document.oxml.sections[0]
    for _ in range(times):
        section.insert_paragraphs(len(section.paragraphs), [paragraph.element])
    return HwpxDocument.open(document.to_bytes())


def test_each_copied_memo_has_its_own_id_number_and_zorder() -> None:
    document = _copied(3)
    keys = _memo_keys(document)
    assert len(keys) == 4
    for position in range(3):
        values = [key[position] for key in keys]
        assert len(set(values)) == len(values), Counter(values)
    assert sorted(int(key[1]) for key in keys) == [1, 2, 3, 4]
    assert not document.validate().issues


def test_copied_memos_keep_their_text() -> None:
    document = _copied(1)
    texts = [memo.text for memo in document.notes.memos]
    assert texts == ["합성 메모", "합성 메모"]


def test_paragraphs_without_memos_are_copied_as_before() -> None:
    document = HwpxDocument.new()
    paragraph = document.add_paragraph("메모 없는 합성 문단")
    section = document.oxml.sections[0]
    section.insert_paragraphs(len(section.paragraphs), [paragraph.element])
    assert [p.text for p in document.paragraphs][-2:] == ["메모 없는 합성 문단", "메모 없는 합성 문단"]
    assert _memo_keys(document) == []
