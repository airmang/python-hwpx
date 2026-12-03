# SPDX-License-Identifier: Apache-2.0
"""``section.remove_paragraphs``: several paragraphs out at once, the notes numbered again once (#807).

Removing paragraphs that hold notes one by one numbers every note of the document again after each; the
call removes them as that loop does and numbers them once, so the saved document is the loop's, byte for
byte. It checks every paragraph before any goes."""

from __future__ import annotations

import io

import pytest

from hwpx import HwpxDocument
from hwpx.errors import HwpxValueError
from hwpx.oxml import note_authoring
from hwpx.oxml.namespaces import HP


def _saved(doc: HwpxDocument) -> bytes:
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _with_notes(count: int = 24) -> bytes:
    doc = HwpxDocument.new()
    for index in range(count):
        paragraph = doc.add_paragraph(f"문단 {index}")
        doc.notes.add_footnote(f"각주 {index}", paragraph=paragraph)
        if index % 3 == 0:
            doc.notes.add_endnote(f"미주 {index}", paragraph=paragraph)
    table = doc.add_table(2, 2)
    for row in range(2):
        cell = table.cell(row, 0)
        cell.text = f"칸 {row}"
        doc.notes.add_footnote(f"칸 각주 {row}", paragraph=cell.paragraphs[0])
    doc.add_paragraph("끝")
    return _saved(doc)


def _body(doc: HwpxDocument) -> list:
    return [paragraph for paragraph in doc.sections[0].paragraphs if paragraph.text.startswith("문단")]


@pytest.mark.parametrize("pick", [slice(None, None, 2), slice(3, 17), slice(None, None, -3)])
def test_removing_at_once_saves_what_removing_one_by_one_saves(pick: slice) -> None:
    base = _with_notes()
    one_by_one = HwpxDocument.open(base)
    for paragraph in sorted(_body(one_by_one)[pick], key=lambda p: int(p.text.split()[1])):
        paragraph.remove()
    at_once = HwpxDocument.open(base)
    removed = at_once.sections[0].remove_paragraphs(_body(at_once)[pick])

    assert removed == len(_body(HwpxDocument.open(base))[pick])
    assert _saved(at_once) == _saved(one_by_one)
    numbers = [int(note.get("number")) for note in at_once.sections[0].element.iter(f"{HP}footNote")]
    assert numbers == list(range(1, len(numbers) + 1))


def test_removing_at_once_takes_numbers_and_paragraphs_of_cells_too() -> None:
    base = _with_notes(6)
    one_by_one = HwpxDocument.open(base)
    at_once = HwpxDocument.open(base)
    picked = {}
    for doc in (one_by_one, at_once):
        table = doc.tables[0]
        cell = table.cell(0, 0)
        extra = cell.paragraphs[0].insert_after("둘째 줄")
        picked[id(doc)] = [_body(doc)[1], extra, 0, _body(doc)[4]]
    for item in picked[id(one_by_one)]:
        (one_by_one.sections[0].paragraphs[item] if isinstance(item, int) else item).remove()
    at_once.sections[0].remove_paragraphs(picked[id(at_once)])

    assert _saved(at_once) == _saved(one_by_one)


def test_the_notes_are_numbered_once_per_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = HwpxDocument.open(_with_notes())
    calls: list[str] = []
    numbered = note_authoring.renumber_notes
    monkeypatch.setattr(note_authoring, "renumber_notes", lambda section, tag: (calls.append(tag), numbered(section, tag)))

    doc.sections[0].remove_paragraphs(_body(doc)[::2])

    assert sorted(calls) == ["endNote", "footNote"]


def test_a_paragraph_given_twice_or_already_removed_goes_once() -> None:
    doc = HwpxDocument.open(_with_notes(6))
    first, second = _body(doc)[:2]
    second.remove()

    assert doc.sections[0].remove_paragraphs([first, first, second]) == 1
    assert [p.text for p in _body(doc)] == [f"문단 {index}" for index in range(2, 6)]


def test_emptying_a_cell_is_refused_before_anything_goes() -> None:
    base = _with_notes(6)
    doc = HwpxDocument.open(base)
    cell = doc.tables[0].cell(1, 0)

    with pytest.raises(HwpxValueError) as caught:
        doc.sections[0].remove_paragraphs([_body(doc)[0], *cell.paragraphs])

    assert caught.value.code == "paragraph-remove-last"
    assert caught.value.context == {"container": "cell"}
    assert _saved(doc) == _saved(HwpxDocument.open(base))


def test_section_settings_left_with_no_paragraph_after_them_are_refused_before_anything_goes() -> None:
    doc = HwpxDocument.new()
    doc.paragraphs[0].text = "설정"
    for index in range(3):
        doc.add_paragraph(f"문단 {index}")
    section = doc.sections[0].element
    first = section.find(f"{HP}p")
    section.remove(first)
    section.append(first)  # the settings paragraph is now the last one
    before = [p.text for p in doc.sections[0].paragraphs]

    with pytest.raises(HwpxValueError) as caught:
        doc.sections[0].remove_paragraphs([0, 3])

    assert caught.value.code == "paragraph-remove-section-settings"
    assert [p.text for p in doc.sections[0].paragraphs] == before
    doc.sections[0].remove_paragraphs([1, 2])  # the first paragraph stays: nothing moves
    assert [p.text for p in doc.sections[0].paragraphs] == ["문단 0", "설정"]


def test_section_settings_move_down_past_every_paragraph_removed_with_them() -> None:
    doc = HwpxDocument.new()
    doc.paragraphs[0].text = "설정"
    for index in range(4):
        doc.add_paragraph(f"문단 {index}")
    base = _saved(doc)
    one_by_one = HwpxDocument.open(base)
    for paragraph in [one_by_one.sections[0].paragraphs[index] for index in (0, 1, 3)]:
        paragraph.remove()
    at_once = HwpxDocument.open(base)

    at_once.sections[0].remove_paragraphs([3, 0, 1])

    assert [p.text for p in at_once.sections[0].paragraphs] == ["문단 1", "문단 3"]
    assert at_once.sections[0].element.find(f"{HP}p/{HP}run/{HP}secPr") is not None
    assert _saved(at_once) == _saved(one_by_one)


def test_a_number_out_of_range_or_something_else_is_refused_before_anything_goes() -> None:
    doc = HwpxDocument.open(_with_notes(4))
    count = len(doc.sections[0].paragraphs)

    with pytest.raises(IndexError):
        doc.sections[0].remove_paragraphs([1, count])
    with pytest.raises(TypeError):
        doc.sections[0].remove_paragraphs([1, "2"])
    with pytest.raises(TypeError):
        doc.sections[0].remove_paragraphs(1)  # type: ignore[arg-type]

    assert len(doc.sections[0].paragraphs) == count
