"""#1021: ``plain(tracked_deletions="drop")``, ``tracking.accept()`` and the HWP save pair delete marks
the way Hangul 2024 does. Each case below was opened in Hangul 2024 (13.0.0.653) on 2026-12-17 and all
changes were applied there; ``hangul`` is the text it showed afterwards."""

from __future__ import annotations

import pytest

from hwpx import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
B, E = "deleteBegin", "deleteEnd"

#: name -> (paragraphs: (text, (mark, attributes, text after it)...), text in Hangul after applying all)
CASES: dict[str, tuple[tuple[tuple[str, tuple[tuple[str, dict[str, str], str], ...]], ...], list[str]]] = {
    "begin with no end, then a pair of the same change in a later paragraph": (
        (
            ("a", ((B, {"Id": "1", "TcId": "1"}, "b"),)),
            ("mid", ()),
            ("c", ((B, {"Id": "2", "TcId": "1"}, "d"), (E, {"Id": "2", "TcId": "1"}, "e"))),
        ),
        ["ab", "mid", "ce"],
    ),
    "begin and end in different paragraphs": (
        (("a", ((B, {"Id": "1", "TcId": "1"}, "b"),)), ("mid", ()), ("c", ((E, {"Id": "1", "TcId": "1"}, "d"),))),
        ["ab", "mid", "cd"],
    ),
    "end with neither Id nor TcId": (
        (("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (E, {}, "d"))), ("next", ())),
        ["abd", "next"],
    ),
    "end before its begin": (
        (("a", ((E, {"Id": "1", "TcId": "1"}, "b"), (B, {"Id": "1", "TcId": "1"}, "c"))), ("next", ())),
        ["abc", "next"],
    ),
    "begin with no end at all": (
        (
            ("head", ((B, {"Id": "1", "TcId": "1"}, "tail"),)),
            ("next paragraph", ()),
            ("left", ((B, {"Id": "2", "TcId": "2"}, "[deleted]"), (E, {"Id": "2", "TcId": "2"}, "right"))),
        ),
        ["headtail", "next paragraph", "leftright"],
    ),
    "end with the Id alone": ((("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (E, {"Id": "1"}, "d"))),), ["ad"]),
    "end with the TcId alone": ((("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (E, {"TcId": "1"}, "d"))),), ["abd"]),
    "same Id, another TcId": (
        (("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (E, {"Id": "1", "TcId": "2"}, "d"))),),
        ["ad"],
    ),
    "same TcId, another Id": (
        (("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (E, {"Id": "2", "TcId": "1"}, "d"))),),
        ["abd"],
    ),
    "a begin inside an unended one": (
        (("a", ((B, {"Id": "1", "TcId": "1"}, "b"), (B, {"Id": "2", "TcId": "1"}, "c"), (E, {"Id": "2", "TcId": "1"}, "d"))),),
        ["abd"],
    ),
    # as Hangul itself writes a deletion from after "a" to before "d" over three paragraphs
    "a deletion over paragraph breaks, a pair in each paragraph": (
        (
            ("a", ((B, {"Id": "3", "TcId": "1"}, "b"), (E, {"Id": "3", "TcId": "1", "paraend": "1"}, ""))),
            ("", ((B, {"Id": "1", "TcId": "1"}, "mid"), (E, {"Id": "1", "TcId": "1", "paraend": "1"}, ""))),
            ("", ((B, {"Id": "2", "TcId": "1"}, "c"), (E, {"Id": "2", "TcId": "1", "paraend": "0"}, "d"))),
        ),
        ["ad"],
    ),
}


def _document(paragraphs) -> HwpxDocument:
    document = HwpxDocument.new()
    for _ in range(2):
        document.tracking.add_change("Delete", author="tester")
    for text, marks in paragraphs:
        paragraph = document.add_paragraph(text or "x")
        holder = paragraph.element.find(f".//{HP}t")
        if not text:
            holder.text = None
        for name, attributes, tail in marks:
            mark = holder.makeelement(f"{HP}{name}", attributes)
            mark.tail = tail
            holder.append(mark)
    return document


def _lines(text: str) -> list[str]:
    return [line for line in text.split("\n") if line]


@pytest.mark.parametrize("name", list(CASES))
def test_drop_and_accept_read_delete_marks_as_hangul_does(name: str) -> None:
    paragraphs, hangul = CASES[name]
    data = _document(paragraphs).to_bytes()

    assert _lines(HwpxDocument.open(data).text.plain(tracked_deletions="drop")) == hangul
    from hwpx.tools.exporter import export_text

    assert _lines(export_text(data, tracked_deletions="drop")) == hangul  # the stdlib tree of a bytes source

    accepted = HwpxDocument.open(data)
    accepted.tracking.accept()
    assert _lines(accepted.text.plain()) == hangul
    assert not list(accepted.oxml.sections[0].element.iter(f"{HP}{B}", f"{HP}{E}"))
    assert _lines(HwpxDocument.open(accepted.to_bytes()).text.plain()) == hangul


@pytest.mark.parametrize("name", list(CASES))
def test_hwp_save_keeps_what_the_delete_marks_mean(name: str) -> None:
    paragraphs, hangul = CASES[name]
    reread = HwpxDocument.open(_document(paragraphs).to_bytes(format="hwp"))
    assert _lines(reread.text.plain(tracked_deletions="drop")) == hangul
    reread.tracking.accept()
    assert _lines(reread.text.plain()) == hangul


def test_drop_leaves_the_document_as_it_was() -> None:
    paragraphs, _ = CASES["a deletion over paragraph breaks, a pair in each paragraph"]
    document = _document(paragraphs)
    before = document.to_bytes()
    document.text.plain(tracked_deletions="drop")
    assert document.to_bytes() == before
