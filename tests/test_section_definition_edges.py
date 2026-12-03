# SPDX-License-Identifier: Apache-2.0
"""Section settings and note numbers at the edges of ``hp:secPr`` (#807).

- a footnote restart in a section that runs on from one numbered per page (``ON_PAGE``) makes the count
  known again: the notes after it are written with the numbers they read;
- a section without ``hp:secPr`` given a note numbering saves a ``hp:secPr`` Hancom opens;
- ``section.properties`` taken before ``apply_model`` replaced the first paragraph writes to the section;
- a section with two ``hp:secPr`` reads and writes the first, and warns.
"""

from __future__ import annotations

import copy
import io
import warnings
import zipfile

import pytest
from lxml import etree

from hwpx import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _section(data: bytes, index: int = 0) -> etree._Element:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return etree.fromstring(archive.read(f"Contents/section{index}.xml"))


def _footnote_numbers(data: bytes, index: int = 0) -> list[tuple[str | None, str | None]]:
    return [
        (note.get("number"), next((auto.get("num") for auto in note.iter(f"{HP}autoNum")), None))
        for note in _section(data, index).iter(f"{HP}footNote")
    ]


def _footnote_numbering(data: bytes, index: int = 0) -> list[dict[str, str]]:
    return [dict(node.attrib) for node in _section(data, index).iter(f"{HP}secPr")
            for node in node.iterfind(f"{HP}footNotePr/{HP}numbering")]


# -- a restart in a section running on from one numbered per page -------------------------------------


def _after_a_per_page_section() -> tuple[HwpxDocument, list]:
    doc = HwpxDocument.new()
    doc.page.set_footnote_shape(numbering="ON_PAGE", section=0)
    for text in ("하나", "둘"):
        doc.notes.add_footnote(text, paragraph=doc.add_paragraph(f"{text} 본문"))
    second = doc.add_section()
    doc.page.set_footnote_shape(numbering="CONTINUOUS", section=1)
    paragraphs = [doc.add_paragraph(f"{text} 본문", section=second) for text in ("셋", "넷", "다섯")]
    for text, paragraph in zip(("셋", "넷", "다섯"), paragraphs):
        doc.notes.add_footnote(text, paragraph=paragraph)
    return doc, paragraphs


def test_a_restart_after_a_per_page_section_writes_the_numbers_after_it() -> None:
    doc, paragraphs = _after_a_per_page_section()
    assert _footnote_numbers(doc.to_bytes(), 1) == [("3", "3"), ("4", "4"), ("5", "5")]

    # at the end of the first paragraph: after its note, before the others
    doc.page.add_number_restart(paragraphs[0], number=7, kind="FOOTNOTE")

    assert [note.number for note in doc.notes.footnotes] == [1, 2, 3, 7, 8]
    data = doc.to_bytes()
    assert _footnote_numbers(data, 1) == [("3", "3"), ("7", "7"), ("8", "8")]
    assert _footnote_numbers(data, 0) == [("1", "1"), ("2", "2")]  # per page: as written
    reopened = HwpxDocument.open(data)
    assert [note.number for note in reopened.notes.footnotes] == [1, 2, 3, 7, 8]


def test_a_restart_after_a_per_page_section_numbers_the_sections_after_it() -> None:
    doc, paragraphs = _after_a_per_page_section()
    third = doc.add_section()
    doc.notes.add_footnote("여섯", paragraph=doc.add_paragraph("여섯 본문", section=third))
    doc.page.add_number_restart(paragraphs[1], number=20, kind="FOOTNOTE")

    data = doc.to_bytes()
    assert _footnote_numbers(data, 1) == [("3", "3"), ("4", "4"), ("20", "20")]
    assert _footnote_numbers(data, 2) == [("21", "21")]


def test_a_restart_of_another_kind_leaves_a_section_after_a_per_page_one_as_written() -> None:
    doc, paragraphs = _after_a_per_page_section()
    doc.page.add_number_restart(paragraphs[0], number=7, kind="ENDNOTE")
    assert _footnote_numbers(doc.to_bytes(), 1) == [("3", "3"), ("4", "4"), ("5", "5")]


# -- a section without hp:secPr ----------------------------------------------------------------------


def _without_section_definition() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("첫 문단")
    section = doc.sections[0]
    sec_pr = section.element.find(f".//{HP}secPr")
    sec_pr.getparent().remove(sec_pr)
    section.mark_dirty()
    data = doc.to_bytes()
    assert next(_section(data).iter(f"{HP}secPr"), None) is None
    return data


@pytest.mark.parametrize("set_numbering", [
    lambda doc: doc.page.set_footnote_shape(numbering="ON_SECTION", start=3, section=0),
    lambda doc: doc.sections[0].properties.set_footnote_numbering(type="ON_SECTION", new_num=3),
])
def test_numbering_set_in_a_section_without_definition_saves_and_reopens(set_numbering) -> None:
    doc = HwpxDocument.open(_without_section_definition())
    for text in ("하나", "둘"):
        doc.notes.add_footnote(text, paragraph=doc.add_paragraph(f"{text} 본문"))
    assert doc.page.footnote_shape(section=0).numbering == "CONTINUOUS"

    set_numbering(doc)

    data = doc.to_bytes()  # Hancom opens it: hp:startNum and hp:visibility are there
    section = _section(data)
    sec_pr = next(section.iter(f"{HP}secPr"))
    assert [etree.QName(child).localname for child in sec_pr][:2] == ["startNum", "visibility"]
    first_run = section.find(f"{HP}p/{HP}run")
    assert first_run[0] is sec_pr  # first in the section's first run, where Hancom writes it
    assert section.find(f"{HP}p/{HP}linesegarray") is None  # its text positions were without it
    assert _footnote_numbering(data) == [{"type": "ON_SECTION", "newNum": "3"}]
    assert _footnote_numbers(data) == [("3", "3"), ("4", "4")]
    reopened = HwpxDocument.open(data)
    assert reopened.page.footnote_shape(section=0).numbering == "ON_SECTION"
    assert [note.number for note in reopened.notes.footnotes] == [3, 4]


# -- properties taken before apply_model ---------------------------------------------------------------


def test_properties_taken_before_the_first_paragraph_is_replaced_write_to_the_section() -> None:
    doc = HwpxDocument.new()
    doc.notes.add_footnote("하나", paragraph=doc.add_paragraph("본문"))
    section = doc.sections[0]
    properties = section.properties
    first = section.paragraphs[0]
    assert first.element.find(f".//{HP}secPr") is not None

    first.apply_model(first.to_model())
    properties.set_footnote_numbering(type="ON_SECTION", new_num=4)

    data = doc.to_bytes()
    assert _footnote_numbering(data) == [{"type": "ON_SECTION", "newNum": "4"}]
    assert _footnote_numbers(data) == [("4", "4")]
    assert section.properties is properties
    assert properties.element is section.element.find(f".//{HP}secPr")


def test_properties_taken_before_the_first_run_is_replaced_write_to_the_section() -> None:
    doc = HwpxDocument.new()
    section = doc.sections[0]
    properties = section.properties
    run = section.paragraphs[0].runs[0]
    assert run.element.find(f"{HP}secPr") is not None

    run.apply_model(run.to_model())
    properties.set_footnote_numbering(type="ON_SECTION", new_num=6)

    assert _footnote_numbering(doc.to_bytes()) == [{"type": "ON_SECTION", "newNum": "6"}]


def test_properties_taken_before_a_model_without_the_definition_put_one_in_when_written() -> None:
    doc = HwpxDocument.new()
    section = doc.sections[0]
    properties = section.properties
    first = section.paragraphs[0]
    model = first.to_model()
    run = model.runs[0]
    definition = run.section_properties[0]
    run.section_properties = []
    run.content = [child for child in run.content if child is not definition]
    first.apply_model(model)
    assert section.element.find(f".//{HP}secPr") is None

    assert properties.footnote_shape is None  # read as a section without one
    properties.set_footnote_numbering(type="ON_SECTION", new_num=2)

    data = doc.to_bytes()
    assert _footnote_numbering(data) == [{"type": "ON_SECTION", "newNum": "2"}]


# -- two hp:secPr in a section -------------------------------------------------------------------------


def _with_two_definitions() -> bytes:
    doc = HwpxDocument.new()
    doc.add_paragraph("둘째 문단")
    section = doc.sections[0]
    first = section.element.find(f".//{HP}secPr")
    second = copy.deepcopy(first)
    numbering = second.find(f"{HP}footNotePr/{HP}numbering")
    numbering.set("type", "ON_SECTION")
    numbering.set("newNum", "9")
    section.element.findall(f"{HP}p")[-1].find(f"{HP}run").append(second)
    section.mark_dirty()
    return doc.to_bytes()


def test_a_section_with_two_definitions_reads_and_writes_the_first_and_warns() -> None:
    doc = HwpxDocument.open(_with_two_definitions())
    with pytest.warns(UserWarning, match="holds 2 hp:secPr; the first is read and written"):
        shape = doc.page.footnote_shape(section=0)
    assert (shape.numbering, shape.start) == ("CONTINUOUS", 1)

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # once per section
        doc.notes.add_footnote("하나", paragraph=doc.paragraphs[-1])
        assert [note.number for note in doc.notes.footnotes] == [1]  # the first's numbering
        doc.page.set_footnote_shape(numbering="ON_SECTION", start=5, section=0)

    data = doc.to_bytes()
    assert _footnote_numbering(data) == [
        {"type": "ON_SECTION", "newNum": "5"},  # the first, written
        {"type": "ON_SECTION", "newNum": "9"},  # the second, as it was
    ]
    assert _footnote_numbers(data) == [("5", "5")]
